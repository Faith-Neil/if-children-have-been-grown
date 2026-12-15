# 为什么有这个文件：统一核验器与质量巡检的人员姓名形态检测，避免两处名单漂移。
# 它解决什么问题：不写死样本姓名黑名单，按人员表/岗位角色上下文识别未登记的 2～3 字中文人名并提示人工复核。
from __future__ import annotations

import re

_ROLE_CONTEXT = re.compile(
    r"(?:项目负责人|项目经理|技术负责人|驻场工程师|运维工程师|实施工程师|服务经理|安全负责人)\s*(?:为|是|由|：|:)\s*([\u4e00-\u9fff]{2,3})(?=负责|主持|统筹|，|。|\s|$)"
)
_NAME_CELL = re.compile(r"^[\u4e00-\u9fff]{2,3}$")
_GENERIC_TOKENS = {
    "待定", "暂无", "拟派", "一名", "专人", "轮值", "值守", "全体", "团队", "岗位", "姓名", "人员", "工程师", "负责人", "项目经理",
    "技术", "运维", "实施", "服务", "安全", "驻场", "本科", "大专", "硕士", "高级", "中级", "初级",
}


def _clean_name(value: str) -> str:
    name = str(value or "").strip().strip("|，,。；;：: ")
    return name if _NAME_CELL.fullmatch(name) and name not in _GENERIC_TOKENS else ""


def unregistered_person_names(body: str, evidence_text: str = "") -> list[str]:
    """返回人员语境中出现、但证据语料未登记的疑似人名；占位符与泛称岗位不命中。"""
    text = str(body or "")
    if not text.strip() or "[表格占位符" in text:
        # 表格占位符本身不是人名证据；占位符之外仍继续检查其余正文。
        text = re.sub(r"\[表格占位符[^\n\]]*\]", "", text)
    evidence = str(evidence_text or "")
    found: list[str] = []

    def add(name: str) -> None:
        name = _clean_name(name)
        if name and name not in evidence and name not in found:
            found.append(name)

    for match in _ROLE_CONTEXT.finditer(text):
        add(match.group(1))

    lines = text.splitlines()
    in_person_table = False
    name_column = 0
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            in_person_table = False
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if "姓名" in cells:
            in_person_table = True
            name_column = cells.index("姓名")
            continue
        if in_person_table and len(cells) > name_column and not re.fullmatch(r"[:\-\s]+", cells[name_column]):
            add(cells[name_column])
    return found


def personnel_name_warning(body: str, evidence_text: str = "") -> str:
    names = unregistered_person_names(body, evidence_text)
    if not names:
        return ""
    return "疑似 AI 占位假人名/未登记人员姓名：{}出现在人员配置/岗位语境，请人工复核真实人员材料".format("、".join(names[:4]))
