#!/usr/bin/env python3
# 为什么有这个文件：ISSUE-083 PR-1 存量知识库四维标签回填闭环。
# 它解决什么问题：存量文档缺 document_type/project_type/industry/product_family/quality_tier 标签，
# 检索路由加权失效；本脚本先 --dry-run 输出建议标签 CSV 供人工审定，
# 再由人工显式 --apply --csv 经公开 API PATCH 回写，绝不自动连接或直写内网服务。
"""KB tag backfill（边界修正第 5 条）：
  --dry-run （默认）只读输出建议标签 CSV，不写库；
  --apply --csv <file> 按人工审定 CSV 批量调 PATCH /api/v1/kb-admin/datasets/{kind}/documents/{document_id}。

环境变量：
  ICG_API_BASE  应用服务地址（如 http://app:8000）
  ICG_API_TOKEN 访问令牌
  ICG_BACKFILL_CONFIRM=YES  --apply 必需的人工显式确认
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import urllib.request
from typing import Any

_KINDS = ("history", "materials", "manuals", "fault_cases", "products")
_TAG_KEYS = ("document_type", "project_type", "industry", "product_family", "quality_tier")


def _load_product_terms() -> dict[str, str]:
    """taxonomy/product_family.json → {词（小写）: 产品族}。仓库内直接读文件，不走网络。"""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "..", "backend", "bid-core", "icg", "taxonomy", "product_family.json")
    try:
        data = json.loads(open(path, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError):
        return {}
    index: dict[str, str] = {}
    for family, entry in (data.get("families") or {}).items():
        for term in (entry or {}).get("terms") or []:
            index[str(term).lower()] = str(family)
    for term, family in ((data.get("scrub") or {}).get("dedicated_tool_terms") or {}).items():
        index.setdefault(str(term).lower(), str(family))
    return index


def suggest_product_family(doc: dict[str, Any]) -> str:
    """按文档名与已有元数据词推断产品族建议值；无法判断返回 ""。"""
    meta = doc.get("meta_fields") if isinstance(doc.get("meta_fields"), dict) else {}
    existing = str(meta.get("product_family") or "").strip()
    if existing:
        return existing
    blob = " ".join([str(doc.get("name") or "")] + [str(meta.get(k) or "") for k in
                    ("product_line", "product_name", "model", "product_model", "brand")]).lower()
    for term, family in sorted(_load_product_terms().items(), key=lambda kv: len(kv[0]), reverse=True):
        if term and term in blob:
            return family
    return ""


_KIND_DEFAULT_DOC_TYPE = {"manuals": "product_manual", "fault_cases": "fault_case", "products": "product_manual"}


def suggest_tags(kind: str, doc: dict[str, Any]) -> dict[str, str]:
    """只读建议标签：不覆盖已有值；document_type 按库默认映射，product_family 按词表推断。"""
    meta = doc.get("meta_fields") if isinstance(doc.get("meta_fields"), dict) else {}
    out: dict[str, str] = {}
    if not str(meta.get("document_type") or meta.get("doc_type") or "").strip() and kind in _KIND_DEFAULT_DOC_TYPE:
        out["document_type"] = _KIND_DEFAULT_DOC_TYPE[kind]
    family = suggest_product_family(doc)
    if family:
        out["product_family"] = family
    for key in ("project_type", "industry", "quality_tier"):
        if str(meta.get(key) or "").strip():
            out[key] = str(meta[key]).strip()
    return out


def _request(api_base: str, token: str, method: str, path: str, body: dict | None = None) -> dict[str, Any]:
    url = api_base.rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 内网私有部署 API
        return json.loads(resp.read().decode("utf-8") or "{}")


def list_documents(api_base: str, token: str, kind: str, *, pages: int = 10) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for page in range(1, max(1, pages) + 1):
        resp = _request(api_base, token, "GET", f"/api/v1/kb-admin/datasets/{kind}/documents?page={page}&page_size=100")
        items = resp.get("items") or resp.get("data", {}).get("items") or []
        docs.extend(items)
        if len(items) < 100:
            break
    return docs


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> str:
    """CSV 公式注入防护（CWE-1236）：去前导空白后以公式起始符开头的单元格前置单引号转义。"""
    text = str(value or "")
    if text.lstrip()[:1] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def write_dry_run_csv(kind_docs: dict[str, list[dict[str, Any]]], out: Any) -> int:
    """输出建议标签 CSV；返回行数。所有字符串单元格过公式注入防护。"""
    writer = csv.writer(out)
    writer.writerow(["kind", "document_id", "name", *_TAG_KEYS])
    rows = 0
    for kind, docs in kind_docs.items():
        for doc in docs:
            tags = suggest_tags(kind, doc)
            if not tags:
                continue
            writer.writerow([_csv_safe(kind), _csv_safe(doc.get("document_id") or doc.get("id") or ""),
                             _csv_safe(str(doc.get("name") or "")[:120]),
                             *[_csv_safe(tags.get(k, "")) for k in _TAG_KEYS]])
            rows += 1
    return rows


def read_apply_csv(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in csv.DictReader(io.StringIO(text)):
        kind = str(row.get("kind") or "").strip()
        document_id = str(row.get("document_id") or "").strip()
        if kind not in _KINDS or not document_id:
            continue
        metadata = {k: str(row.get(k) or "").strip() for k in _TAG_KEYS if str(row.get(k) or "").strip()}
        if metadata:
            rows.append({"kind": kind, "document_id": document_id, "metadata": metadata})
    return rows


def apply_rows(api_base: str, token: str, rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """按人工审定 CSV 逐条 PATCH 回写；返回每条结果（含失败原因），不吞错。"""
    results: list[dict[str, Any]] = []
    for row in rows:
        path = f"/api/v1/kb-admin/datasets/{row['kind']}/documents/{row['document_id']}"
        try:
            _request(api_base, token, "PATCH", path, {"metadata": row["metadata"]})
            results.append({**row, "status": "ok"})
        except Exception as exc:  # noqa: BLE001 逐条记录，人工复查
            results.append({**row, "status": "error", "error": f"{type(exc).__name__}: {str(exc)[:160]}"})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KB 四维标签回填（先 dry-run 出建议 CSV，人工审定后 --apply 回写）")
    parser.add_argument("--dry-run", action="store_true", help="只读预演（默认）")
    parser.add_argument("--apply", action="store_true", help="按 --csv 人工审定结果回写（需 ICG_BACKFILL_CONFIRM=YES）")
    parser.add_argument("--csv", dest="csv_path", default="", help="--apply 用的人工审定 CSV")
    parser.add_argument("--out", dest="out_path", default="", help="--dry-run 输出 CSV 路径（缺省 stdout）")
    parser.add_argument("--kinds", default=",".join(_KINDS), help="逗号分隔库类别")
    parser.add_argument("--input-json", default="", help="离线输入：{kind: [doc,...]} JSON 文件（不连 API）")
    parser.add_argument("--pages", type=int, default=10)
    args = parser.parse_args(argv)

    kinds = [k.strip() for k in str(args.kinds).split(",") if k.strip() in _KINDS]

    if args.apply:
        if os.environ.get("ICG_BACKFILL_CONFIRM") != "YES":
            print("--apply 需要人工显式确认：设置环境变量 ICG_BACKFILL_CONFIRM=YES", file=sys.stderr)
            return 2
        if not args.csv_path:
            print("--apply 必须提供 --csv <人工审定文件>", file=sys.stderr)
            return 2
        api_base = os.environ.get("ICG_API_BASE", "")
        token = os.environ.get("ICG_API_TOKEN", "")
        if not api_base or not token:
            print("--apply 需要 ICG_API_BASE 与 ICG_API_TOKEN（经公开 API 回写，不直连 RAGFlow）", file=sys.stderr)
            return 2
        try:
            text = open(args.csv_path, encoding="utf-8-sig").read()
        except OSError as exc:
            print(f"读取 CSV 失败：{exc}", file=sys.stderr)
            return 2
        rows = read_apply_csv(text)
        results = apply_rows(api_base, token, rows)
        failed = [r for r in results if r.get("status") != "ok"]
        print(json.dumps({"applied": len(results) - len(failed), "failed": failed}, ensure_ascii=False, indent=2))
        return 1 if failed else 0

    # --dry-run（默认）
    if args.input_json:
        try:
            kind_docs = {k: v for k, v in json.loads(open(args.input_json, encoding="utf-8").read()).items() if k in kinds}
        except (OSError, json.JSONDecodeError) as exc:
            print(f"读取 --input-json 失败：{exc}", file=sys.stderr)
            return 2
    else:
        api_base = os.environ.get("ICG_API_BASE", "")
        token = os.environ.get("ICG_API_TOKEN", "")
        if not api_base or not token:
            print("--dry-run 需要 --input-json 离线输入，或 ICG_API_BASE + ICG_API_TOKEN 经公开 API 只读列举", file=sys.stderr)
            return 2
        kind_docs = {kind: list_documents(api_base, token, kind, pages=args.pages) for kind in kinds}
    if args.out_path:
        with open(args.out_path, "w", encoding="utf-8-sig", newline="") as fh:
            count = write_dry_run_csv(kind_docs, fh)
    else:
        count = write_dry_run_csv(kind_docs, sys.stdout)
    print(f"建议标签行数：{count}（请人工审定后用 --apply --csv 回写）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
