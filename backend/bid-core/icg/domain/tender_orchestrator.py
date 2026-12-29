# 为什么有这个文件：由 workflow_orchestrator 解耦抽取的招标文件解析与响应矩阵子编排服务（BE-TECH-DEBT-03）。
# 它解决什么问题：
# 1. 招标文件上传（upload）、下载/预览（file）与安全删除（delete_file）；
# 2. 文本解析提取（parse）、事实冲突识别与消解（resolve_conflict）；
# 3. 响应矩阵条款维护（patch_requirement）与已确认条款状态固化（confirm_parse）。

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
from pathlib import PurePosixPath
from typing import Any

from icg.domain.domain import DomainError, Principal, iso_time, new_id
from icg.infra.blob_store import file_bytes

# 补遗、澄清文件的标题行（“补遗文件（第1号）”“澄清通知”），不是投标人要响应的条款
TITLE_LINE = re.compile(r"^\s*(招标文件)?(补遗|澄清|答疑|更正)(文件|通知|公告|函|说明)?\s*[（(]?\s*第?\s*[0-9一二三四五六七八九十]*\s*号?\s*[)）]?\s*$")


def parse_stage_message(stage: str, *, recognized: bool = False, index: int = 0, total: int = 0) -> str:
    """任务进度文案。DeepDoc 结束后必须离开「RAGFlow 正在识别」。"""
    if stage == "tree":
        return "正在编排目录。"
    prefix = "DeepDoc 已完成，" if recognized else ""
    if total:
        return f"{prefix}正在抽取条款（第 {index}/{total} 块）。"
    return f"{prefix}正在抽取条款。"


def out_of_scope_fields(state, project_id, volume):
    """只写技术标：商务/资格条款由他人负责，标为不在本项目范围（忽略并写明理由），仍保留原文可查。"""
    from icg.domain.project_access import project_volumes
    if volume in project_volumes(state, project_id):
        return {}
    return {"status": "rejected", "out_of_scope": True,
            "reason": "本项目只写技术标：商务/资格条款不在本项目编写范围，由商务标负责人另行响应。"}
from icg.domain.generation_context import evidence_expired
from icg.domain.project_access import lead, writable
from icg.domain.export_service import DOCX_MEDIA_TYPE


class TenderOrchestratorMixin:
    """招标文件解析与响应矩阵编排 Mixin。"""

    def upload(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None):
        filename = payload["filename"]
        if filename != PurePosixPath(filename.replace("\\", "/")).name or any(c in filename for c in '\r\n\x00'):
            raise DomainError(422, "INVALID_FILENAME", "请提供文件名，不包含目录或控制字符。")
        suffix = PurePosixPath(filename).suffix.lower()
        from icg.domain.tender_remote import MEDIA_TYPES, REMOTE_SUFFIXES
        if suffix not in {".txt", ".md", *REMOTE_SUFFIXES}:
            raise DomainError(422, "FILE_TYPE_UNSUPPORTED", "可上传文本、Word（.docx/.doc）、PDF（含扫描件）、Excel 与图片。")
        from icg.domain.upload_limits import max_upload_bytes, too_large_message
        content = payload.get("content_bytes")
        if content is None:
            try:
                content = base64.b64decode(payload["content_base64"], validate=True)
            except (binascii.Error, ValueError) as error:
                raise DomainError(422, "INVALID_FILE_ENCODING", "文件编码不正确，请重新选择文件。") from error
        if not content or len(content) > max_upload_bytes():
            raise DomainError(413, "FILE_SIZE_LIMIT", too_large_message())
        from icg.domain.tender_files import FILE_ROLES
        role = payload.get("file_role") or "tender"
        if role not in FILE_ROLES:
            raise DomainError(422, "VALIDATION_ERROR", "文件类型无效。", {"fields": {"file_role": "invalid"}})
        from icg.domain.technical_sources import guard_technical_upload
        guard_technical_upload(self.repository.read(), project_id, suffix, role)
        from icg.infra.blob_store import put_blob
        blob = put_blob(content)  # 原件写入文件存储，状态里只记摘要
        payload = {"filename": filename, "sha256": blob, "size": len(content), "file_role": role}

        def operation(state, project, workflow):
            identity = new_id("file")
            media_type = DOCX_MEDIA_TYPE if suffix == ".docx" else MEDIA_TYPES.get(suffix, "text/plain; charset=utf-8")
            same = next((f for f in workflow["files"].values() if f.get("sha256") == blob), None)
            record = {
                "id": identity,
                "filename": filename,
                "size": len(content),
                "sha256": blob,
                "blob": blob,
                "media_type": media_type,
                "status": "uploaded",
                "page_count": 0,
                "pagination": "not_parsed",
                "warnings": [f"与本项目已上传的「{same['filename']}」内容完全相同（同一文件指纹）。"] if same else [],
                "download_url": f"/api/v1/projects/{project_id}/files/{identity}",
                "pages": [],
                # 文件类型与版本链（APP-M2-T101 / PRD §5.2.3 tender_file）
                "file_role": role, "version_no": 1, "supersedes_id": None, "superseded_by": None,
                "uploaded_by": principal.user.id, "uploaded_by_name": principal.user.name,
                "uploaded_at": iso_time(self.demo._now()),
            }
            workflow["files"][identity] = record
            workflow["parse_confirmed"] = False
            workflow["plan_confirmed"] = False
            from icg.domain.technical_sources import invalidate_after_file_change
            invalidate_after_file_change(state, project_id, workflow)
            job = self._job(state, project_id, "upload", "原件已保存，尚未解析。")
            return {"file": self._public_file(record), "job": job}

        return self._write(principal, project_id, "file.upload", payload, expected, key, operation)

    def file(self, principal: Principal, project_id: str, file_id: str, *, preview: bool = False):
        state = self.repository.read()
        self.demo._project(state, principal, project_id)
        record = self._workflow(state, project_id)["files"].get(file_id)
        if record is None:
            raise DomainError(404, "NOT_FOUND", "未找到有权访问的文件。")
        if preview:
            if record["status"] != "parsed":
                raise DomainError(409, "FILE_NOT_PARSED", "文件尚未成功解析，暂时没有原文预览。")
            regions = record.get("regions") or []
            return {
                "file_id": record["id"],
                "filename": record["filename"],
                "pagination": record["pagination"],
                "warnings": record["warnings"],
                "pages": [{"page": i + 1, "text": t, "regions": regions[i] if i < len(regions) else []}
                          for i, t in enumerate(record["pages"])],
            }
        return record

    def delete_file(self, principal: Principal, project_id: str, file_id: str, payload: dict, expected: str | None, key: str | None):
        reason = payload["reason"].strip()
        if not reason:
            raise DomainError(422, "REASON_REQUIRED", "移除无法解析或误传文件必须填写理由。")

        def operation(state, project, workflow):
            record = workflow["files"].get(file_id)
            if record is None:
                raise DomainError(404, "NOT_FOUND", "未找到本项目文件。")
            referenced = any(
                item["source"]["file_id"] == file_id
                for collection in (workflow["requirements"], workflow["facts"])
                for item in collection.values()
            )
            if record["status"] not in ("uploaded", "failed", "parsing_remote") or referenced:
                raise DomainError(409, "FILE_IN_USE", "已有解析结果或条款来源的文件不能移除。")
            if record.get("supersedes_id") or record.get("superseded_by"):
                raise DomainError(409, "FILE_IN_USE", "已在版本链中的文件不能移除，避免替代关系断开。")
            del workflow["files"][file_id]
            from icg.domain.technical_clause_extract import refresh_scoring_extract_gate
            refresh_scoring_extract_gate(workflow)
            workflow["parse_confirmed"] = False
            workflow["plan_confirmed"] = False
            from icg.domain.technical_sources import invalidate_after_file_change
            invalidate_after_file_change(state, project_id, workflow)
            return {"deleted_file_id": file_id}

        return self._write(principal, project_id, "file.delete:" + file_id, payload, expected, key,
                           operation, {"file_id": file_id, "reason": reason})

    def parse(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None, on_stage=None, on_outline_ready=None):
        initial, previous = self._preflight(principal, project_id, "parse.run", payload, expected, key)
        if previous:
            return previous
        workflow = self._workflow(initial, project_id)
        from icg.domain.technical_sources import assert_can_extract
        assert_can_extract(initial, project_id, workflow)
        from icg.domain import tender_files
        selected = payload.get("file_ids")
        explicit = selected is not None
        selected = [i for i, f in workflow["files"].items() if not tender_files.superseded(f)] if selected is None else selected
        if not selected or len(selected) != len(set(selected)):
            raise DomainError(422, "FILES_REQUIRED", "请选择至少一份未重复的招标文件。")
        if any(identity not in workflow["files"] for identity in selected):
            raise DomainError(404, "NOT_FOUND", "所选文件不存在或不属于本项目。")
        if explicit and any(tender_files.superseded(workflow["files"][i]) for i in selected):
            raise DomainError(409, "FILE_ALREADY_SUPERSEDED", "已被新版替代的文件不再解析。")
        service = payload.get("service") or "auto"
        if service not in tender_files.SERVICES:
            raise DomainError(422, "VALIDATION_ERROR", "解析服务无效。", {"fields": {"service": "invalid"}})
        # 版本链顺序：招标文件、技术规范书等在前，澄清和补遗按上传先后在后，补遗才能对照到原条款
        rank = tender_files.order(workflow)
        selected.sort(key=lambda identity: rank[identity])
        parsed, errors, pending, used, reused, timing = {}, {}, {}, {}, {}, {}
        recognized: set[str] = set()  # 经扫描件文字识别（RAGFlow DeepDOC）取得文字的文件，条目置信度另算
        from time import monotonic
        from icg.domain.tender_remote import RemoteTenderParser
        remote_parser = RemoteTenderParser(getattr(self.demo, "knowledge_base", None))
        company_id = initial.projects[project_id].company_id
        started_at = iso_time(self.demo._now())
        prefer_deepdoc = os.environ.get("ICG_TENDER_PREFER_DEEPDOC", "").strip() == "1"
        for identity in selected:
            record = workflow["files"][identity]
            clock = monotonic()
            if record.get("status") == "parsing_remote" and record.get("remote_parse"):
                # 上次已交给 RAGFlow：接着查，不重复上传
                outcome = remote_parser.poll(company_id, record["remote_parse"])
                used[identity] = tender_files.REMOTE_SERVICE
            else:
                # 本公司同指纹、同服务、同参数解析过的直接复用（§5.2.1 规则 3，不跨公司）
                hit = None
                auto_candidates = ([tender_files.REMOTE_SERVICE, tender_files.LOCAL_SERVICE] if prefer_deepdoc
                                   else [tender_files.LOCAL_SERVICE, tender_files.REMOTE_SERVICE])
                for candidate in ([tender_files.LOCAL_SERVICE] if service == "local" else [tender_files.REMOTE_SERVICE]
                                  if service == "ragflow" else auto_candidates):
                    hit = tender_files.cached(initial, company_id, record["sha256"], candidate)
                    if hit:
                        parsed[identity], reused[identity] = hit
                        used[identity] = candidate
                        if candidate == tender_files.REMOTE_SERVICE:
                            recognized.add(identity)
                        break
                if hit:
                    timing[identity] = int((monotonic() - clock) * 1000)
                    continue
                if service == "ragflow":
                    outcome = remote_parser.submit(company_id, record["filename"], file_bytes(record))
                    used[identity] = tender_files.REMOTE_SERVICE
                elif (
                    service == "auto"
                    and prefer_deepdoc
                    and PurePosixPath(record["filename"]).suffix.lower() in (".pdf", ".docx")
                    and getattr(remote_parser, "kb", None) is not None
                    and remote_parser.kb.enabled(company_id)
                ):
                    outcome = remote_parser.submit(company_id, record["filename"], file_bytes(record))
                    if outcome.state in ("done", "pending"):
                        used[identity] = tender_files.REMOTE_SERVICE
                    else:
                        try:
                            parsed[identity] = self.parser.parse(record["filename"], file_bytes(record))
                            used[identity] = tender_files.LOCAL_SERVICE
                            timing[identity] = int((monotonic() - clock) * 1000)
                            continue
                        except DomainError as error:
                            errors[identity] = error
                            continue
                else:
                    try:
                        parsed[identity] = self.parser.parse(record["filename"], file_bytes(record))
                        used[identity] = tender_files.LOCAL_SERVICE
                        timing[identity] = int((monotonic() - clock) * 1000)
                        continue
                    except DomainError as error:
                        if service == "local" or not remote_parser.eligible(record["filename"], error):
                            errors[identity] = error
                            continue
                        outcome = remote_parser.submit(company_id, record["filename"], file_bytes(record))
                        used[identity] = tender_files.REMOTE_SERVICE
                        if outcome.state == "failed":
                            outcome.message = f"{error.message} {outcome.message}"
                    except Exception:
                        errors[identity] = DomainError(502, "PARSER_UNAVAILABLE", "解析适配器失败，原件仍保留。")
                        continue
            timing[identity] = int((monotonic() - clock) * 1000)
            if outcome.state == "done":
                parsed[identity] = outcome.document
                recognized.add(identity)
            elif outcome.state == "pending":
                pending[identity] = outcome
            else:
                errors[identity] = DomainError(422, "OCR_REQUIRED", outcome.message)

        # 模型抽取在事务外跑：Mysql→Memory 全局 RLock 持锁期间 login 会排队超时。
        from icg.domain.technical_sources import technical_only as _technical_only
        model_payloads: dict[str, dict] = {}
        scoring_fallbacks: dict[str, dict] = {}
        form_extracts: dict[str, dict] = {}
        provider = None
        model_resolution_error = ""
        if _technical_only(initial, project_id) and parsed:
            if hasattr(self.demo, "resolve_model_provider"):
                try:
                    provider = self.demo.resolve_model_provider(initial, project_id, "technical_structure")
                except DomainError:
                    raise  # 敏感项目模型硬约束等安全语义必须向上抛，不得静默吞掉
                except Exception as exc:
                    # 配置类失败（如密钥解密失败 SECRET_KEY_UNAVAILABLE）不阻断解析，
                    # 但必须把原因显式落盘，杜绝“看似解析成功实则静默降级为规则抽取”。
                    provider = None
                    from icg.infra.safe_diagnostics import safe_exception
                    # Preserve the static configuration error classification
                    # without echoing a reflected credential or provider text.
                    diagnosis = "InvalidToken: 密钥解密失败；" if "InvalidToken" in str(exc) else ""
                    model_resolution_error = (diagnosis + safe_exception(exc))[:200]
            from icg.domain.technical_model_extract import extract_with_model, usable_local_model
            if usable_local_model(provider):
                saw_deepdoc = bool(recognized)
                if on_stage is not None:
                    on_stage("extract", parse_stage_message("extract", recognized=saw_deepdoc), 0)

                def announce(index, total, saw_deepdoc=saw_deepdoc):
                    if on_stage is not None and total:
                        on_stage(
                            "extract",
                            parse_stage_message("extract", recognized=saw_deepdoc, index=index, total=total),
                            index / total,
                        )

                for identity, result in parsed.items():
                    model_payloads[identity] = extract_with_model(result.pages, provider, on_chunk=announce)

            # ISSUE-076：评分表零命中兜底（事务外预跑）——原文存在评标/评分章节信号，
            # 但列感知解析与模型主抽取均为 0 行时，对信号页 ±1 页做定向 LLM 评分表抽取；
            # 逐条 quote 回原文校验，编造的项进 rejected 审计绝不入矩阵。
            # 无本地模型同样显式记录 error="no local model"，绝不静默退化。
            from icg.domain.scoring_table import (
                extract_scoring_with_model,
                has_verified_technical_scoring,
                parse_scoring_tables,
                scoring_signal,
            )
            from icg.domain.technical_digest import preflight_scoring_coverage
            for identity, result in parsed.items():
                coverage = preflight_scoring_coverage(result.pages)
                if not coverage.get("signal_pages"):
                    continue
                table_rows, _audit = parse_scoring_tables(result.pages)
                payload = model_payloads.get(identity)
                # Source completeness cannot be inferred from any one
                # verified technical item. Partial physical/total gaps also
                # require an independently source-verified all-volume pass.
                if has_verified_technical_scoring(table_rows, payload) and not coverage["incomplete"]:
                    continue
                scoring_fallbacks[identity] = extract_scoring_with_model(
                    result.pages, list(coverage["signal_pages"]), provider, all_volumes=True,
                )

            # ISSUE-084 §3.3：形式要求与格式模板语义提取（事务外，与 extract_with_model 同级）。
            # 格式区只做形式要求分流提取，技术矩阵/事实表仍由 mask_format_zones 隔离互不污染；
            # 有本地模型时单次轻量 JSON 精修列角色与分卷，无模型时确定性结构分类兜底。
            from icg.domain.form_template_extract import extract_form_requirements
            for identity, result in parsed.items():
                form_extracts[identity] = extract_form_requirements(result.pages, identity, model=provider)

        fill_matrix_after = [False]
        index_tender_after = [False]

        def operation(state, project, actual):
            actual["parse_confirmed"] = False
            actual["plan_confirmed"] = False
            if parsed:
                actual["extract_degraded"] = False
                actual["extract_timeout_count"] = 0
                actual.pop("technical_extract_model", None)
                if model_resolution_error:
                    actual["technical_model_error"] = model_resolution_error
                else:
                    actual.pop("technical_model_error", None)
            from icg.domain.technical_sources import technical_only
            if technical_only(state, project_id):
                actual["requirements"] = {key: row for key, row in actual["requirements"].items() if not row.get("technical_clause")}
            now = iso_time(self.demo._now())
            for identity in selected:
                record = actual["files"][identity]
                service_name, params = used.get(identity, (None, None))
                # RAGFlow 分几次取回时耗时累计；重新解析从零算
                previous = int(record.get("parse_duration_ms") or 0) if record.get("status") == "parsing_remote" else 0
                record.update(parse_service=service_name, parse_params_version=params, parse_started_at=started_at,
                              parse_duration_ms=previous + timing.get(identity, 0))
            for identity, outcome in pending.items():
                actual["files"][identity].update(status="parsing_remote", remote_parse=outcome.remote,
                                                 warnings=[f"{outcome.message}；稍后再次点击“开始解析”取回结果。"])
            if errors:
                for identity, error in errors.items():
                    actual["files"][identity]["status"] = "failed"
                    actual["files"][identity]["warnings"] = [error.message]
                    actual["files"][identity]["parse_finished_at"] = now
                    # 失败后清掉 remote_parse，避免下次误以为还能接着取回；必须可重试上传。
                    actual["files"][identity].pop("remote_parse", None)
                first = next(iter(errors.values()))
                job = self._job(state, project_id, "parse", "解析未完成，请根据错误重新提供文件或换服务重试。",
                                {"code": first.code, "message": first.message})
                return {"job": job}
            new_requirements: set[str] = set()
            new_facts: set[str] = set()
            for identity, result in parsed.items():
                record = actual["files"][identity]
                record.update(
                    status="parsed",
                    page_count=len(result.pages),
                    pagination=result.pagination,
                    pages=result.pages,
                    warnings=list(result.warnings) + ([f"复用本公司 {reused[identity]['parsed_at'][:10]} 用同一解析服务得到的结果（文件指纹相同）。"]
                                                      if identity in reused else []),
                    regions=getattr(result, "regions", []) or [],
                    batches=getattr(result, "batches", []) or [],
                    parse_finished_at=now,
                    reused_from={"parsed_at": reused[identity]["parsed_at"]} if identity in reused else None,
                )
                record.pop("remote_parse", None)
                if identity not in reused and identity in used:
                    tender_files.remember(state, company_id, record["sha256"], used[identity], result, now)
                # 置信度与“原文不可读”（PRD §5.2.2 规则 2、异常与边界）
                from icg.domain.parse_quality import assess, page_ratios
                record["recognized"] = identity in recognized
                ratios = page_ratios(result.pages)

                def quality(quote: str, page: int) -> dict:
                    ratio = ratios[page - 1] if 1 <= page <= len(ratios) else 0.0
                    return assess(quote, recognized=record["recognized"], page_ratio=ratio)
                from icg.domain.post_process import run_scan
                run_scan(actual, identity, result.pages, iso_time(self.demo._now()))
                existing = {
                    (r["source"]["file_id"], r["source"]["page"], r["source"]["quote"])
                    for r in actual["requirements"].values()
                }
                # 事实按原句去重：人工改过取值的事实原句不变，重新解析不会再插入一条原抽取值（§5.2.2 验收 ③）
                existing_facts = {
                    (f["key"], (f.get("source") or {}).get("file_id"), (f.get("source") or {}).get("page"),
                     (f.get("source") or {}).get("quote"))
                    for f in actual["facts"].values()
                }
                from icg.domain.technical_sources import technical_only
                if technical_only(state, project_id):
                    # ISSUE-084 §3.3 封板：形式提取结果按 file_id 整桶替换落盘（重解析替换旧结果），
                    # 必须先于 apply_technical_extract 执行——其内部评分备注（源 C）并入同一文件桶，
                    # 整桶替换晚于它会冲掉刚生成的备注条目；活跃库仅由未废止有效文件重建。
                    form_result = form_extracts.get(identity) or {}
                    from icg.domain.form_template_extract import store_file_form_items
                    store_file_form_items(actual, identity, form_result.get("items") or [])
                    from icg.domain.technical_clause_extract import apply_technical_extract
                    record["extraction"] = apply_technical_extract(
                        actual, identity, result.pages, new_requirements,
                        model_payload=model_payloads.get(identity),
                        scoring_fallback=scoring_fallbacks.get(identity),
                    )
                    if form_result.get("audit"):
                        actual.setdefault("form_extract_files", {})[str(identity)] = form_result["audit"]
                        merged_audit = actual.setdefault("form_extract_audit", {})
                        merged_audit["files"] = len(actual.get("form_extract_files") or {})
                        merged_audit["items"] = len(actual.get("form_requirements") or [])
                    continue
                from icg.domain.tender_extraction import extract_facts, extract_requirements, is_fact_line
                for item in extract_facts(result.pages):
                    fact_key_tuple = (item.key, identity, item.page, item.quote)
                    if fact_key_tuple in existing_facts:
                        continue
                    fact = {"id": new_id("fact"), "key": item.key, "value": item.value, "status": "pending",
                            "reason": "", "source": {"file_id": identity, "page": item.page, "quote": item.quote},
                            **quality(item.quote, item.page)}
                    actual["facts"][fact["id"]] = fact
                    new_facts.add(fact["id"])
                    existing_facts.add(fact_key_tuple)
                extracted, summary = extract_requirements(result.pages)
                record["extraction"] = summary
                self._mark_stale(actual, identity, result.pages, {(i.page, i.quote) for i in extracted})
                for item in extracted:
                    if is_fact_line(item.quote) and len(item.text) == len(item.quote):
                        continue  # 单行事实（招标编号：…）已进事实表，不重复成条款
                    if item.quote.startswith(("合成招标文件", "招标文件：", "招标文件:")) or TITLE_LINE.match(item.text):
                        continue
                    source_key = (identity, item.page, item.quote)
                    if source_key in existing:
                        continue
                    references = re.findall(r"(?:见|详见|参照)(?:附件|第)[^，。；\n]{0,40}", item.text)
                    requirement = {
                        "id": new_id("req"),
                        "text": item.text,
                        "category": item.category,
                        "volume": item.volume,
                        "chapter_id": None,
                        "status": "pending",
                        "response": "",
                        "reason": "",
                        "evidence_ids": [],
                        "source": {"file_id": identity, "page": item.page, "quote": item.quote},
                        "references": references,
                        "reference_status": "unresolved" if references else "none",
                        "section_path": list(item.section_path),
                        **out_of_scope_fields(state, project_id, item.volume),
                        "section_kind": item.section_kind,
                        "score": item.score,
                        **quality(item.quote, item.page),
                    }
                    actual["requirements"][requirement["id"]] = requirement
                    new_requirements.add(requirement["id"])
                    existing.add(source_key)
            # 抽取后处理（PRD §5.2.4）：补遗覆盖原文 → 去重合并 → 结构化字段冲突；已有人工决定保持不变
            from icg.domain.parse_decisions import after_extraction, blocking_conflicts
            post = after_extraction(actual, new_requirements, new_facts, now)
            # 招标条款清洗分流（ISSUE-060）：残句补全/过滤、技术/非技术标记落盘，
            # 在目录编排与矩阵检索前生效，碎片与商务/资格/格式条款不进技术挂载与偏离判定。
            from icg.domain.technical_clause_cleaning import clean_technical_requirements
            clean_technical_requirements(actual)
            # 清洗阶段的近似重复合并也必须在同一解析事务内进入正式合并终态；
            # after_extraction 先于清洗执行，因此这里补跑一次一致性修复，覆盖清洗窗口内新产生的合并行。
            from icg.domain.parse_decisions import reconcile_merge_metadata, reconcile_response_state
            post["merge_integrity_after_clean"] = reconcile_merge_metadata(actual, now)
            post["response_integrity_after_clean"] = reconcile_response_state(actual, now)
            if actual.get("scoring_extract_missing") or actual.get("scoring_fallback_truncated"):
                actual["extract_degraded"] = True
            if pending and not parsed:
                job = self._job(state, project_id, "parse",
                                f"{len(pending)} 份文件正在由 RAGFlow 识别版面与文字，稍后再次点击“开始解析”取回结果。")
                return {"job": job, "requirements": list(actual["requirements"].values()),
                        "facts": list(actual["facts"].values())}
            from icg.domain.post_process import suspected
            conflicts = len(blocking_conflicts(actual))
            omissions = len(suspected(actual))
            if conflicts or omissions:
                from icg.domain.notifications import notify, project_leads
                notify(state, project_leads(state, project_id), "parse_pending", "解析结果待处理",
                       f"「{state.projects[project_id].name}」有 {conflicts} 个冲突待选定、{omissions} 条疑似遗漏待处理，处理后才能确认解析结果。",
                       now=iso_time(self.demo._now()), project_id=project_id, target_id="parse")
            notes = [f"合并重复抽取 {post['merged']} 条" if post["merged"] else "",
                     f"补遗替代原条目 {post['amendments']['superseded']} 条" if post["amendments"]["superseded"] else "",
                     f"补遗未定位原条款 {post['amendments']['unlocated']} 条待人工指定" if post["amendments"]["unlocated"] else ""]
            notes = "；".join(n for n in notes if n)
            technical_pipeline = False
            technical_empty = False
            if not pending:
                from icg.domain.technical_sources import remember_parsed_sources, technical_only
                remember_parsed_sources(actual)
                if technical_only(state, project_id):
                    technical_pipeline = True
                    technical_empty = not any(
                        row.get("technical_clause") for row in actual["requirements"].values())
                    actual["technical_extract_empty"] = technical_empty
                    if technical_empty:
                        from icg.domain.technical_digest import build_digest
                        build_digest(actual)
                        actual.pop("technical_outline", None)
                        # 抽出为空：停在说明页，不自动当作已确认解析。
                        actual["parse_confirmed"] = False
                    else:
                        from icg.domain.technical_outline import apply_technical_outline
                        # Persist parsed scoring facts, digest and form links
                        # in this source transaction, before any planner call.
                        from icg.domain.technical_digest import build_digest
                        build_digest(actual)
                        from icg.domain.technical_tender_index import build_local_index
                        # 本标页本地索引可在锁内算；RAGFlow 上传放到事务外，避免再占 RLock。
                        build_local_index(actual)
                        from icg.domain.technical_chapter_tree import TREE_PENDING
                        from icg.domain.technical_model_extract import usable_local_model
                        if usable_local_model(provider):
                            from icg.domain.technical_outline import _chapter, detect_title
                            actual["plan_confirmed"] = False
                            actual["outline_reason"] = TREE_PENDING
                            outline = actual.get("technical_outline")
                            if not outline:
                                chapter = _chapter(state, project_id, detect_title(actual))
                                outline = {"chapter_id": chapter.id, "title": chapter.title, "headings": []}
                                actual["technical_outline"] = outline
                            outline["outline_reason"] = TREE_PENDING
                        else:
                            apply_technical_outline(state, project_id, actual, model=None,
                                                    actor_id=principal.user.id, now=self.demo._now())
                        # 最短路径：抽取确认不再作为用户闸门；解析成功即视为可进目录确认。
                        # 但低覆盖率/截断/评分缺失等降质信号必须保留人工复核闸门，绝不伪装成已确认。
                        degraded = bool(
                            actual.get("extract_degraded")
                            or actual.get("scoring_extract_missing")
                            or actual.get("scoring_fallback_truncated")
                        )
                        actual["parse_confirmed"] = not degraded
                        index_tender_after[0] = not degraded
                # 矩阵检索与偏离判断改到事务外，避免 RAG/模型 IO 再占 RLock。
                actual["technical_retrieval"] = "pending"
                if not pending and not technical_empty:
                    fill_matrix_after[0] = True
            if technical_pipeline and technical_empty:
                done_message = "解析完成，但未抽到技术响应内容；请换文件或补充技术规范书后重试。"
            elif technical_pipeline:
                done_message = "解析与抽取完成；已拟技术目录草稿，请到编辑台确认目录。"
            else:
                done_message = "真实文字提取完成；条款、事实及引用仍需人工核对。"
            job = self._job(state, project_id, "parse", done_message
                            + (f"后处理：{notes}。" if notes else "")
                            + (f"另有 {len(pending)} 份文件仍在 RAGFlow 解析中。" if pending else ""))
            from icg.domain.parse_decisions import visible
            return {
                "job": job,
                "requirements": [r for r in actual["requirements"].values() if visible(r)],
                "facts": [f for f in actual["facts"].values() if visible(f)],
                "conflicts": list(actual["conflicts"].values()),
            }

        result = self._write(principal, project_id, "parse.run", payload, expected, key, operation)
        if result["job"]["status"] == "failed":
            from icg.domain.errors import status_for
            error = result["job"]["error"]
            raise DomainError(status_for(error["code"]), error["code"], error["message"],
                              {"job_id": result["job"]["id"], "revision": result["revision"]})
        if fill_matrix_after[0]:
            from icg.domain.technical_model_extract import usable_local_model
            if on_stage is not None and usable_local_model(provider):
                on_stage("tree", parse_stage_message("tree"), 1)
            # 目录只依赖抽取结果，先于矩阵检索落定：解析作业在目录就绪时收口，不被逐条检索拖住
            self._refresh_technical_outline_unlocked(principal, project_id, provider)
            self._refresh_parse_result(result, project_id)
        if on_outline_ready is not None and (fill_matrix_after[0] or index_tender_after[0]):
            on_outline_ready(result)
        if fill_matrix_after[0]:
            self._fill_technical_matrix_unlocked(principal, project_id, provider)
            self._refresh_parse_result(result, project_id)
        if index_tender_after[0]:
            self._index_tender_unlocked(principal, project_id)
        return result

    def _refresh_parse_result(self, result: dict, project_id: str) -> None:
        refreshed = self.repository.read()
        workflow = refreshed.workflows.get(project_id) or {}
        from icg.domain.parse_decisions import visible
        result["requirements"] = [r for r in workflow.get("requirements", {}).values() if visible(r)]
        result["facts"] = [f for f in workflow.get("facts", {}).values() if visible(f)]
        result["revision"] = refreshed.projects[project_id].revision

    def _index_tender_unlocked(self, principal: Principal, project_id: str) -> None:
        """本标 RAGFlow 上传在锁外跑；短事务只写回索引元数据。"""
        state = self.repository.read()
        workflow = state.workflows.get(project_id) or {}
        kb = getattr(self.demo, "knowledge_base", None)
        company_id = state.projects[project_id].company_id
        draft = {
            "files": dict(workflow.get("files") or {}),
            "tender_index": workflow.get("tender_index"),
        }
        from icg.domain.technical_tender_index import index_current_tender
        index = index_current_tender(draft, kb=kb, company_id=company_id, project_id=project_id)

        def write_index(state, project, actual):
            actual["tender_index"] = index
            return {"ok": True}

        self.repository.transaction(
            lambda state: self._apply_matrix_patch(state, principal, project_id, write_index)
        )

    def _refresh_technical_outline_unlocked(
        self, principal: Principal, project_id: str, provider, *, allow_deterministic: bool = False,
    ) -> None:
        """目录模型编排在锁外跑；成功则短事务覆盖规则替身目录。"""
        from icg.domain.technical_model_extract import usable_local_model
        model = provider if usable_local_model(provider) else None
        if model is None and not allow_deterministic:
            return
        state = self.repository.read()
        workflow = state.workflows.get(project_id) or {}
        if not any(row.get("technical_clause") for row in (workflow.get("requirements") or {}).values()):
            return
        import copy
        draft = {
            "requirements": copy.deepcopy(workflow.get("requirements") or {}),
            # 同一原文中的期限事实可能已经由确认事实而不是矩阵行承担，
            # 锁外目录草稿必须能读取相同来源凭据以避免假缺失。
            "facts": copy.deepcopy(workflow.get("facts") or {}),
            # 残句补全必须能看到招标原文页；否则重跑存量目录时只能凭碎片猜，甚至把可补全条款永久过滤。
            "files": dict(workflow.get("files") or {}),
            "technical_sidecars": dict(workflow.get("technical_sidecars") or {}),
            "response_tasks": {key: dict(value) for key, value in (workflow.get("response_tasks") or {}).items()},
            "technical_facts": dict(workflow.get("technical_facts") or {}),
            "technical_promises": dict(workflow.get("technical_promises") or {}),
            # 锁外草稿必须携带形式库与人工目录模式偏好：评分镜像刷新依赖它们保留
            # 承诺函/应答表体裁节；缺省时生产模型路径会把镜像目录退化冲掉。
            "form_requirements": copy.deepcopy(workflow.get("form_requirements") or []),
            "scoring_catalog_files": copy.deepcopy(workflow.get("scoring_catalog_files") or {}),
            "technical_outline": copy.deepcopy(workflow.get("technical_outline") or {}),
            "outline_mode": workflow.get("outline_mode"),
            "outline_mode_reason": workflow.get("outline_mode_reason") or "",
            "technical_extract_model": copy.deepcopy(workflow.get("technical_extract_model") or {}),
            "outline_mode_preference": workflow.get("outline_mode_preference") or workflow.get("requested_outline_mode"),
            "requested_outline_mode": workflow.get("requested_outline_mode"),
            "tree_model": model,
        }
        from icg.domain.technical_digest import build_digest
        build_digest(draft)
        plan_error: Exception | None = None
        try:
            from icg.domain.technical_digest_outline import plan_technical_outline
            try:
                plan = plan_technical_outline(draft)
            except Exception as exc:  # 规划层未预料异常：绝不能吞掉失败事实（ISSUE-061）
                plan_error = exc
                from icg.infra.safe_diagnostics import safe_exception
                plan = {"headings": [], "tasks": [], "validation": {"passed": False, "issues": [safe_exception(exc)[:120]]}}
        finally:
            draft.pop("tree_model", None)
        if plan_error is not None:
            draft["tree_model_failed"] = True
            draft["outline_reason"] = (
                f"模型两阶段目录规划异常（{type(plan_error).__name__}），已自动重试仍失败；"
                "请点击「重新生成目录」重试。"
            )
            from icg.infra.safe_diagnostics import safe_exception
            draft["outline_model_error"] = {"type": type(plan_error).__name__, "message": safe_exception(plan_error)[:200]}
        headings = plan.get("headings") or []
        tasks = plan.get("tasks") or []
        source = draft.get("outline_source") or ""
        failed = bool(draft.get("tree_model_failed"))
        reason = draft.get("outline_reason") or ""
        outline_mode = str(draft.get("outline_mode") or workflow.get("outline_mode") or "topic")
        outline_mode_reason = str(draft["outline_mode_reason"] if "outline_mode_reason" in draft else workflow.get("outline_mode_reason") or "")
        from icg.domain.technical_outline import detect_title, render

        title = detect_title(draft)
        text = render(headings)

        def write_outline(state, project, actual):
            from icg.domain.technical_outline import _chapter
            from icg.domain.technical_clause_cleaning import clear_stale_judgment_fields
            actual.pop("outline_mode_refresh_token", None)
            actual["tree_model_failed"] = failed
            # 覆盖解析时写下的「正在编排」草稿说明。
            actual["outline_reason"] = reason
            # 清洗分流回写（ISSUE-060）：目录编排在锁外跑，清洗发生在草稿副本上；
            # 残句补全文本/范围标记/碎片原因必须写回真实工作流，否则存量项目重跑目录后
            # 矩阵与偏离表仍面对未清洗的旧行。成功/失败两条路径都回写：清洗与目录成败无关。
            # 注意只回写清洗自有字段；矩阵响应字段不回拷草稿，改用 clear_stale_judgment_fields
            # 在真实行上按新 scope 就地清理，避免覆盖用户在锁外间隙里的人工编辑。
            draft_rows = draft.get("requirements") or {}
            for rid, row in (actual.get("requirements") or {}).items():
                source_row = draft_rows.get(rid)
                if not isinstance(source_row, dict) or not source_row.get("clause_cleaned"):
                    continue
                if row.get("manually_edited") and not source_row.get("manually_edited"):
                    continue  # 锁外间隙人工接管了该行：以人工为准，不回写。
                for key in ("digest_id", "text", "extracted_summary", "source_fragment", "requirement_scope",
                            "non_tech_category", "clause_fragment", "fragment_completed",
                            "fragment_reason", "clause_cleaned"):
                    if key in source_row:
                        row[key] = source_row[key]
                if "digest_id" not in source_row:
                    row.pop("digest_id", None)  # 本轮未进清单（被拦截/排除）的行不得残留旧编号。
                clear_stale_judgment_fields(row)
            # Source facts survive both success and failed outline attempts.
            # Preserve current form objects (including concurrent human edits)
            # and rederive their links against the current scored source facts.
            if "tender_digest" in draft:
                actual["tender_digest"] = draft["tender_digest"]
            if "scoring_catalog" in draft:
                actual["scoring_catalog"] = draft["scoring_catalog"]
            from icg.domain.form_template_extract import link_scoring_form_ids
            link_scoring_form_ids(actual)
            if not headings:
                # 模型规划明确失败：不覆盖可见目录（旧模型目录/规则草稿原样保留），
                # outline_source 维持可见目录的真相，失败原因上浮供前端「重新生成目录」。
                outline = actual.get("technical_outline")
                kept = ((outline or {}).get("outline_source") if isinstance(outline, dict) else "") \
                    or actual.get("outline_source") or source
                actual["outline_source"] = kept
                if isinstance(outline, dict):
                    outline["outline_source"] = kept
                    outline["tree_model_failed"] = failed
                    outline["outline_reason"] = reason
                    # Existing headings reflect their actual mode. Do not
                    # relabel them with the unsuccessful attempted mode.
                if failed:
                    actual["plan_confirmed"] = False
                if failed:
                    diagnostic = dict(draft.get("outline_model_error") or {})
                    diagnostic.setdefault("requested_mode", draft.get("outline_mode_preference") or draft.get("requested_outline_mode"))
                    diagnostic.setdefault("selected_mode", outline_mode)
                    diagnostic.setdefault("selection_reason", outline_mode_reason)
                    actual["outline_model_error"] = diagnostic
                return {"ok": True}
            actual["outline_source"] = source or actual.get("outline_source") or "rule"
            actual.pop("outline_model_error", None)  # 规划成功即清掉上一次失败的错误记录。
            actual["plan_confirmed"] = False
            actual["response_tasks"] = {task["task_id"]: task for task in tasks}
            actual["plan_validation"] = plan.get("validation")
            chapter = _chapter(state, project_id, title)
            from icg.domain.technical_outline import migrate_outline_content, write_outline_body
            previous_outline = actual.get("technical_outline") or {}
            migration = migrate_outline_content(
                chapter.content or "",
                previous_outline,
                headings,
                text,
                carried_orphans=list(previous_outline.get("orphaned_content") or []),
            )
            write_outline_body(state, chapter, migration["text"], actor_id=principal.user.id, now=self.demo._now())
            orphaned_content = migration["orphaned_content"]
            chapter.title = title
            for row in (actual.get("requirements") or {}).values():
                if row.get("technical_clause"):
                    row["chapter_id"] = chapter.id
            for task in (actual.get("response_tasks") or {}).values():
                task["chapter_id"] = chapter.id
            actual["chapter_order"] = [chapter.id]
            actual["technical_outline"] = {
                "title": title,
                "chapter_id": chapter.id,
                "text": text,
                "headings": headings,
                "orphaned_content": orphaned_content,
                "plan_validation": plan.get("validation"),
                "outline_source": actual["outline_source"],
                "tree_model_failed": failed,
                "outline_reason": reason,
                "outline_mode": outline_mode,
                "outline_mode_reason": outline_mode_reason,
            }
            actual["outline_mode"] = outline_mode
            actual["outline_mode_reason"] = outline_mode_reason
            return {"ok": True}

        try:
            self.repository.transaction(lambda state: self._apply_matrix_patch(state, principal, project_id, write_outline))
        except Exception as exc:
            # 失败必达（ISSUE-061）：哪怕写回事务本身失败（版本竞争/权限中途变化等），
            # 也用独立异常保护事务把 tree_model_failed 与原因落库，杜绝项目永远停在
            # 「模型正在编排目录」的假中间态。补写也失败时如实抛出，由解析任务记失败。
            import logging
            logging.getLogger(__name__).warning("outline writeback failed for %s: %s", project_id, type(exc).__name__)

            def write_failure(state, project, actual):
                actual["tree_model_failed"] = True
                actual["outline_reason"] = (
                    f"目录编排结果写回失败（{type(exc).__name__}），请点击「重新生成目录」重试。"
                )
                outline = actual.get("technical_outline")
                if isinstance(outline, dict):
                    outline["tree_model_failed"] = True
                    outline["outline_reason"] = actual["outline_reason"]
                return {"ok": False}

            try:
                self.repository.transaction(lambda state: self._apply_matrix_patch(state, principal, project_id, write_failure))
            except Exception:
                logging.getLogger(__name__).exception("outline failure-record writeback also failed for %s", project_id)
            raise

    def rebuild_technical_outline_model(self, principal: Principal, project_id: str) -> dict:
        """用当前三张清单重跑真实本地模型目录编排。

        供解析后人工重触发/终审修复使用：不重抽招标条款、不清空正文；
        正文按章节号/标题由后续生成流程单向迁移。失败时绝不写入通用规则目录冒充成功：
        可见目录保持原样，tree_model_failed/outline_reason/outline_model_error 上浮供前端重试。
        """
        from icg.domain.technical_model_extract import usable_local_model
        state = self.repository.read()
        from icg.domain import project_access
        if not project_access.lead(state, project_id, principal.user.id):
            raise DomainError(403, "FORBIDDEN", "只有项目负责人、公司管理员或平台管理员可以重新生成目录。")
        workflow = state.workflows.get(project_id) or {}
        if not workflow.get("technical_outline"):
            raise DomainError(409, "TECHNICAL_OUTLINE_MISSING", "当前项目还没有技术服务方案目录。")
        try:
            provider = self.demo.resolve_model_provider(state, project_id, "technical_structure")
        except DomainError:
            raise
        except Exception as exc:
            raise DomainError(502, "MODEL_CONFIG_UNAVAILABLE", f"模型配置不可用：{type(exc).__name__}。")
        if not usable_local_model(provider):
            raise DomainError(409, "TECHNICAL_OUTLINE_MODEL_UNAVAILABLE", "真实本地模型不可用，不能重跑模型目录。")
        self._refresh_technical_outline_unlocked(principal, project_id, provider)
        refreshed = self.repository.read()
        actual = refreshed.workflows.get(project_id) or {}
        outline = actual.get("technical_outline") or {}
        return {
            "ok": not bool(actual.get("tree_model_failed")),
            "revision": refreshed.projects[project_id].revision,
            "outline_source": actual.get("outline_source") or outline.get("outline_source") or "",
            "tree_model_failed": bool(actual.get("tree_model_failed") or outline.get("tree_model_failed")),
            "outline_reason": actual.get("outline_reason") or outline.get("outline_reason") or "",
            "headings": len(outline.get("headings") or []),
        }

    def _fill_technical_matrix_unlocked(self, principal: Principal, project_id: str, provider) -> None:
        """在全局锁外做知识库检索与偏离判断，再短事务写回字段。"""
        from icg.domain.technical_matrix import fill_technical_responses

        state = self.repository.read()
        workflow = state.workflows.get(project_id) or {}
        rows = {
            rid: dict(row)
            for rid, row in (workflow.get("requirements") or {}).items()
            if not row.get("merged_into")
        }
        if not rows:
            return
        kb = getattr(self.demo, "knowledge_base", None)
        company_id = state.projects[project_id].company_id

        def knowledge_search(clause: str, kb=kb, company_id=company_id) -> list[dict]:
            if kb is None:
                return []
            hits, _skip = kb.search(company_id, clause, limit=5, kinds={"history", "materials"})
            return [{"score": hit.score, "filename": hit.name, "quote": hit.content,
                     "source": hit.dataset_kind} for hit in hits]

        stored_tasks = workflow.get("response_tasks") or {}
        task_copy = {}
        if isinstance(stored_tasks, dict):
            task_copy = {
                key: dict(value) for key, value in stored_tasks.items() if isinstance(value, dict)
            }
        draft = {
            "requirements": rows,
            "technical_retrieval": "running",
            "response_tasks": task_copy,
        }
        patch_fields = (
            "response", "response_type", "deviation_type", "deviation_reason",
            "response_origin", "history_filename", "history_quote", "status",
            "material_sources",
        )
        missing = object()
        baseline = {
            rid: {key: row.get(key, missing) for key in patch_fields}
            for rid, row in rows.items()
        }
        fill_technical_responses(None, draft, model=provider, search=knowledge_search)
        patches: dict[str, dict[str, Any]] = {}
        for rid, row in rows.items():
            patch: dict[str, Any] = {}
            for key in patch_fields:
                after = row.get(key, missing)
                if after is missing:
                    continue
                if baseline[rid][key] is missing or after != baseline[rid][key]:
                    patch[key] = after
            if patch:
                patches[rid] = patch
        retrieval = draft.get("technical_retrieval") or "done"

        def apply_patches(state, project, actual):
            # 检索在锁外可能耗时数分钟；期间用户已经确认或重新选择响应口径时，
            # 不得用旧快照把 status/response/response_origin 半覆盖回迁移前状态。
            for rid, patch in patches.items():
                target = actual["requirements"].get(rid)
                if target is None or target.get("merged_into"):
                    continue
                drifted = any(target.get(key, missing) != baseline[rid][key] for key in patch)
                if drifted:
                    continue
                target.update(patch)
            actual["technical_retrieval"] = retrieval
            return {"ok": True}

        # 内部跟进写：不走 parse.run 幂等键，避免与主解析回放冲突。
        self.repository.transaction(lambda state: self._apply_matrix_patch(state, principal, project_id, apply_patches))

    def _apply_matrix_patch(self, state, principal: Principal, project_id: str, mutator):
        project = self.demo._project(state, principal, project_id)
        from icg.domain.project_lifecycle import ensure_not_cancelled
        ensure_not_cancelled(state, project_id)
        workflow = self._workflow(state, project_id, create=False)
        result = mutator(state, project, workflow)
        project.revision += 1
        return {"revision": project.revision, **(result or {})}

    @staticmethod
    def _mark_stale(workflow: dict, file_id: str, pages: list[str], fresh: set[tuple[int, str]]) -> None:
        """重新解析（含换服务）后原句在新文字里找不到的旧条目：标“原文已变化”，不删除；
        已确认且未人工修改的回到待确认（只让受影响条目回待确认，§5.2.4 规则 4）。"""
        text = "\n".join(pages)
        for row in workflow["requirements"].values():
            source = row.get("source") or {}
            if source.get("file_id") != file_id or row.get("merged_into"):
                continue
            quote = str(source.get("quote") or "")
            if (source.get("page"), quote) in fresh or (quote and quote in text):
                row.pop("source_stale", None)
                continue
            row["source_stale"] = "重新解析后原文中找不到这句，请对照原件核对。"
            if row.get("status") == "confirmed" and not row.get("manually_edited"):
                row.update(status="pending", reason=row["source_stale"], confirmed_by=None, confirmed_by_name=None,
                           confirmed_at=None)

    def patch_requirement(self, principal: Principal, project_id: str, requirement_id: str, payload: dict, expected: str | None, key: str | None):
        def operation(state, project, workflow):
            requirement = workflow["requirements"].get(requirement_id)
            if requirement is None:
                raise DomainError(404, "NOT_FOUND", "未找到本项目条款。")
            if requirement.get("merged_into"):
                raise DomainError(409, "REQUIREMENT_MERGED", "这条已并入主条目；如需单独处理，请先在主条目上“拆分”。",
                                  {"merged_into": requirement["merged_into"]})
            if requirement.get("effective_status") == "superseded" and "status" in payload and payload["status"] != "rejected":
                raise DomainError(409, "REQUIREMENT_SUPERSEDED", "这条已被补遗或新版文件替代；如替代有误，请在“冲突待选定”中撤销替代。")
            if payload.get("status") == "confirmed":
                from icg.domain.parse_decisions import INDIVIDUAL, blocking_conflicts
                from icg.domain.parse_review import requirement_category
                involved = [c for c in blocking_conflicts(workflow) if requirement_id in (c.get("requirement_ids") or [])]
                if involved and requirement_category(requirement) in INDIVIDUAL:
                    raise DomainError(409, "CONFLICTS_PENDING", "这条星号/废标/资格条目涉及待处理的冲突，请先在“冲突待选定”中处理。",
                                      {"conflict_ids": [c["id"] for c in involved]})
            if any(v is None and k != "chapter_id" for k, v in payload.items()):
                raise DomainError(422, "INVALID_REQUIREMENT", "条款字段不能设为空值。")
            if payload.get("text") is not None and not payload["text"].strip():
                raise DomainError(422, "EMPTY_REQUIREMENT", "条款原文不能为空。")
            chapter_id = payload.get("chapter_id", requirement["chapter_id"])
            volume = payload.get("volume", requirement["volume"])
            if "volume" in payload:
                from icg.domain.project_access import require_project_volume
                require_project_volume(state, project_id, volume)
                if requirement.get("out_of_scope") and volume == "technical":
                    requirement["out_of_scope"] = False  # 人工把商务条款纳入技术标
            if chapter_id:
                chapter = self.demo._chapter(state, principal, chapter_id)
                if chapter.project_id != project_id or chapter.volume != volume:
                    raise DomainError(409, "CHAPTER_VOLUME_MISMATCH", "条款只能映射到本项目同分册章节。")
            for evidence_id in payload.get("evidence_ids", requirement["evidence_ids"]):
                evidence = state.library.get(evidence_id)
                if evidence is None or evidence["company_id"] != principal.user.company_id:
                    raise DomainError(404, "NOT_FOUND", "证据不存在或不属于当前公司。")
                if evidence["type"] == "history" or evidence["status"] != "confirmed":
                    raise DomainError(409, "EVIDENCE_NOT_USABLE", "历史标书仅可参考；其他证据必须先确认。")
                self._reject_unusable_mount(state, principal, project, evidence)
            if "evidence_ids" in payload and len(payload["evidence_ids"]) != len(set(payload["evidence_ids"])):
                raise DomainError(422, "DUPLICATE_EVIDENCE", "同一证据不能重复挂接。")
            if "shared_chapter_id" in payload:
                shared_id = payload["shared_chapter_id"]
                if not lead(state, project_id, principal.user.id):
                    raise DomainError(403, "PROJECT_LEAD_REQUIRED", "跨分册共用行的另一分册章节只能由项目负责人对应。")
                if shared_id:
                    shared = self.demo._chapter(state, principal, shared_id)
                    if (shared.project_id != project_id or not requirement.get("is_cross_volume")
                            or shared.volume == payload.get("volume", requirement["volume"])):
                        raise DomainError(409, "CHAPTER_VOLUME_MISMATCH", "只有标为跨分册共用的行能再对应另一分册的章节。")
            if "response" in payload and (payload.get("response") or "") != (requirement.get("response") or ""):
                raise DomainError(422, "VALIDATION_ERROR", "响应正文由知识库检索生成，不能手写。标为不适用时只填写理由。")
            payload.pop("response", None)
            from icg.domain.matrix import apply_response_type, validate_response
            # Devin Review 二轮修复2：显式修改响应方式或偏离说明都算响应意图变更。
            explicit_response = "response_type" in payload or "deviation_reason" in payload or "reason" in payload
            payload.update(apply_response_type(requirement, payload))
            if payload.get("assignee_id") and not writable(state, project_id, payload["assignee_id"]):
                raise DomainError(422, "ASSIGNEE_NOT_WRITABLE", "负责人必须是本项目可以编写的成员。")
            updated = {**requirement, **payload}
            validate_response(updated, explicit_response)
            # Devin Review 修复1：人工选定响应方式后系统按条款本身中性生成响应文本——
            # 文本源自「本标条款 + 人工确认的响应口径」这一事实，严禁历史做法编造；
            # 这是无双分册技术正文 SSOT 的普通/资格条款的合法响应确认路径。
            # Devin Review 二轮修复2：空响应或既有 manual 中性文本都随最新方式/说明重新生成；
            # 非 manual 的独立来源文本（检索/提炼）保持既有保护策略不覆盖。
            regenerable = not str(updated.get("response") or "").strip() or updated.get("response_origin") == "manual"
            if explicit_response and regenerable:
                from icg.domain.matrix import response_type as _rtype
                kind = _rtype(updated)
                reason = str(updated.get("deviation_reason") or updated.get("reason") or "").strip()
                if kind == "comply":
                    updated["response"] = "无偏离。按本次招标文件要求响应。"
                elif kind == "exceed" and reason:
                    updated["response"] = f"正偏离。{reason}"
                elif kind == "deviate" and reason:
                    updated["response"] = f"偏离。{reason}"
                elif kind == "not_applicable" and reason:
                    updated["response"] = f"不适用。{reason}"
                if updated.get("response"):
                    updated["response_origin"] = "manual"
            touched = any(key in payload and payload[key] != requirement.get(key)
                          for key in ("response", "response_type", "deviation_type", "deviation_reason"))
            if requirement.get("technical_clause") and touched and payload.get("status") != "confirmed":
                updated["status"] = "pending"
            if updated.get("out_of_scope") and updated.get("status") == "confirmed" and requirement.get("out_of_scope"):
                from icg.domain.project_access import project_volumes
                if updated.get("volume") not in project_volumes(state, project_id):
                    raise DomainError(409, "REQUIREMENT_NOT_READY", "本项目只写技术标：要响应这条商务条款，请先把分册改为技术分册。")
            if requirement["category"] == "sla" or payload.get("category") == "sla":
                updated["sla_required"] = True
            text_changed = "text" in payload and payload["text"] != requirement["text"]
            if text_changed:
                references = re.findall(r"(?:见|详见|参照)(?:附件|第)[^，。；\n]{0,40}", updated["text"])
                updated.update(references=references, reference_status="unresolved" if references else "none",
                               status="pending", reason="")
                # 人工改过原文的条目加锁：重新抽取时按原句去重，不会被新的抽取结果覆盖（§5.2.2 操作“修改”）
                updated["manually_edited"] = True
                updated["manually_edited_by"] = principal.user.id
            if updated["status"] == "rejected" and not updated["reason"].strip():
                raise DomainError(422, "REASON_REQUIRED", "忽略条款必须填写理由。")
            if updated["reference_status"] == "unresolved" and updated["status"] == "confirmed":
                if not updated["reason"].strip():
                    raise DomainError(409, "REFERENCE_REASON_REQUIRED", "存在未解析交叉引用，请在理由中写明人工核对结果。")
                updated["reference_status"] = "resolved"
            if text_changed or any(k in payload and payload[k] != requirement[k] for k in ("category", "volume", "status")):
                workflow["parse_confirmed"] = False
                if not requirement.get("technical_clause"):
                    workflow["plan_confirmed"] = False
            if any(k in payload and payload[k] != requirement.get(k) for k in ("chapter_id", "response", "evidence_ids", "shared_chapter_id")):
                if not requirement.get("technical_clause"):
                    workflow["plan_confirmed"] = False
            # 分册分流（PRD §5.3.1 规则 8）：项目负责人改分册或对应章节，即确认了这一行的分流；
            # 其他人改分册只算修改建议，这一行回到“待确认”，确认前不进入写作方案。
            routed = any(k in payload and payload[k] is not None for k in ("volume", "chapter_id"))
            if routed and lead(state, project_id, principal.user.id):
                updated.update(volume_confirmed_by=principal.user.id, volume_confirmed_at=iso_time(self.demo._now()))
            elif "volume" in payload and payload["volume"] != requirement["volume"]:
                updated.update(volume_confirmed_by=None, volume_confirmed_at=None)
            if updated["status"] == "confirmed" and (requirement["status"] != "confirmed" or text_changed):
                # 响应追溯表（APP-M2-T201）需要“确认人”
                confirmed_now = iso_time(self.demo._now())
                updated.update(confirmed_by=principal.user.id, confirmed_by_name=principal.user.name,
                               confirmed_at=confirmed_now)
                if updated.get("volume") and not updated.get("volume_confirmed_at"):
                    updated.update(volume_confirmed_by=principal.user.id, volume_confirmed_at=confirmed_now)
            elif updated["status"] != "confirmed":
                updated.update(confirmed_by=None, confirmed_by_name=None, confirmed_at=None)
            from icg.domain.parse_quality import unresolved_unreadable
            if updated.get("technical_clause") and updated["status"] == "confirmed":
                from icg.domain.technical_matrix import guard_technical_confirm
                guard_technical_confirm(workflow, updated, batch=False)
            if updated["status"] == "confirmed" and unresolved_unreadable(updated):
                raise DomainError(409, "REQUIREMENT_NOT_READY", "这条原文不可读，请对照原页补录文字后再确认，或填写理由删除。")
            requirement.update(updated)
            return {"requirement": requirement}

        return self._write(principal, project_id, "requirement.update:" + requirement_id, payload, expected, key, operation)

    def patch_fact(self, principal: Principal, project_id: str, fact_id: str, payload: dict, expected: str | None, key: str | None):
        def operation(state, project, workflow):
            if fact_id.startswith("sla:"):
                return self.sla.confirm_fact(state, principal, project_id, workflow, fact_id[4:], payload)
            fact = workflow["facts"].get(fact_id)
            if fact is None:
                raise DomainError(404, "NOT_FOUND", "未找到本项目事实。")
            if fact.get("merged_into"):
                raise DomainError(409, "REQUIREMENT_MERGED", "这项事实已并入同值的主事实；如需单独处理，请先拆分。",
                                  {"merged_into": fact["merged_into"]})
            if fact.get("effective_status") == "superseded" and payload.get("status") not in (None, "rejected"):
                raise DomainError(409, "REQUIREMENT_SUPERSEDED", "这项取值已被补遗替代；如替代有误，请在“冲突待选定”中撤销替代。")
            if fact.get("required") and not lead(state, project_id, principal.user.id):
                raise DomainError(403, "FACT_MANAGER_REQUIRED", "必备事实的维护和确认仅限本公司项目负责人。")
            if any(v is None for v in payload.values()):
                raise DomainError(422, "INVALID_FACT", "事实字段不能设为空值。")
            updated = {**fact, **payload}
            if not lead(state, project_id, principal.user.id) and "value" in payload and payload["value"] != fact["value"]:
                updated["status"] = "pending"
            if not updated["value"].strip():
                raise DomainError(422, "EMPTY_FACT", "事实取值不能为空。")
            if "value" in payload and payload["value"] != fact["value"]:
                updated.update(manually_edited=True, manually_edited_by=principal.user.id)
            from icg.domain.parse_quality import unresolved_unreadable
            if updated["status"] == "confirmed" and unresolved_unreadable(updated):
                raise DomainError(409, "FACT_NOT_READY", "这条事实的原文不可读，请对照原页补录取值后再确认，或填写理由忽略。")
            if updated["status"] == "rejected" and not updated["reason"].strip():
                raise DomainError(422, "REASON_REQUIRED", "忽略事实必须填写理由。")
            from icg.domain.parse_decisions import conflict_type, current, refresh_fact_conflicts
            changed = any(k in payload and payload[k] != fact[k] for k in ("value", "status"))
            for conflict in workflow["conflicts"].values():
                # 已选定的冲突里改了取值或状态：选定作废，重新待处理；已按补遗处理、不构成冲突的不受影响
                if (changed and fact_id in (conflict.get("fact_ids") or []) and current(conflict)
                        and conflict.get("status") == "resolved" and conflict_type(conflict) != "addendum_unlocated"):
                    conflict.update(status="pending", selected_fact_id=None, reason="")
            fact.update(updated)
            if fact.get("status") != "rejected":
                fact.pop("rejected_by_conflict", None)
            refresh_fact_conflicts(workflow, iso_time(self.demo._now()))
            workflow["plan_confirmed"] = False
            return {"fact": fact}

        return self._write(principal, project_id, "fact.update:" + fact_id, payload, expected, key, operation)

    def resolve_conflict(self, principal: Principal, project_id: str, conflict_id: str, payload: dict, expected: str | None, key: str | None):
        """PATCH /conflicts/{id}：选定一方取值（等同 decide_conflict 的 choose）。"""
        return self.decide_conflict(principal, project_id, conflict_id, {"action": "choose", **payload}, expected, key)

    def confirm_parse(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None):
        def operation(state, project, workflow):
            from icg.domain.parse_decisions import blocking_conflicts, conflict_selection_valid
            from icg.domain.tender_files import effective_files
            files = effective_files(workflow)  # 已被新版替代的文件不再要求解析成功
            if not files or any(f["status"] != "parsed" for f in files):
                raise DomainError(409, "PARSE_INCOMPLETE", "所有上传文件必须成功解析后才能确认。")
            if not workflow["requirements"]:
                raise DomainError(409, "REQUIREMENTS_EMPTY", "没有招标条款，不能确认解析。")
            from icg.domain.parse_decisions import reconcile_response_state
            reconcile_response_state(workflow, iso_time(self.demo._now()))
            from icg.domain.parse_review import blocking_fact
            # 与解析核对台使用同一可见行口径：已被合并或判定出本册范围的终态行不再单列，
            # 不能作为“仍有待确认条款”阻断解析确认。
            requirement_rows = [
                row for row in workflow["requirements"].values()
                if not row.get("merged_into") and not row.get("out_of_scope")
            ]
            if any(r["status"] == "pending" for r in requirement_rows) or any(blocking_fact(f) for f in workflow["facts"].values()):
                raise DomainError(409, "REVIEW_PENDING", "请先确认条款，并处理废标相关事实和取值冲突。")
            if not any(r["status"] == "confirmed" for r in requirement_rows):
                raise DomainError(409, "CONFIRMED_REQUIREMENTS_EMPTY", "至少需要一条已确认条款。")
            if blocking_conflicts(workflow):
                raise DomainError(409, "CONFLICTS_PENDING", "存在待处理的冲突，请先选定一方或写明理由标“不构成冲突”。")
            if not all(conflict_selection_valid(workflow, c) for c in workflow["conflicts"].values()):
                raise DomainError(409, "CONFLICT_SELECTION_INVALID", "冲突必须有且只有一个确认取值，其余候选需忽略。")
            from icg.domain.post_process import require_no_omissions
            require_no_omissions(workflow)
            workflow["parse_confirmed"] = True
            return {"parse_confirmed": True}

        return self._write(principal, project_id, "parse.confirm", payload, expected, key, operation)


class TenderOrchestrator(TenderOrchestratorMixin):
    """招标文件与响应矩阵独立领域编排服务。"""

    def __init__(self, workflow: Any = None):
        self._workflow_service = workflow

    def __getattr__(self, name: str) -> Any:
        if hasattr(self, "_workflow_service") and self._workflow_service is not None and hasattr(self._workflow_service, name):
            return getattr(self._workflow_service, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
