# 为什么有这个文件：ISSUE-083 PR-3 单轨静态治理断言。
# 它解决什么问题：正文切节统一带目录 markers；质量 8 条检测只下沉复用、无用户面调用；覆盖行不复制任务告警；跨行业零硬编码边界不退化。

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DOMAIN = ROOT / "backend" / "bid-core" / "icg" / "domain"
TAXONOMY = ROOT / "backend" / "bid-core" / "icg" / "taxonomy"


def _python_files(root):
    return [path for path in root.rglob("*.py") if "__pycache__" not in path.parts]


def _calls(text: str, name: str = "section_body") -> list[tuple[int, str]]:
    """提取括号平衡的调用片段；足够用于本仓静态门禁，不解析任意 Python 语法树。"""
    out: list[tuple[int, str]] = []
    pos = 0
    while True:
        start = text.find(name + "(", pos)
        if start < 0:
            break
        if start and (text[start - 1].isalnum() or text[start - 1] == "_"):
            pos = start + len(name)
            continue
        index = start + len(name) + 1
        depth = 1
        quote = None
        escaped = False
        while index < len(text) and depth:
            char = text[index]
            if quote:
                if escaped:
                    escaped = False
                elif char == chr(92):
                    escaped = True
                elif char == quote:
                    quote = None
            elif char in ("'", '"'):
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            index += 1
        out.append((start, text[start:index]))
        pos = index
    return out


def test_every_section_body_call_passes_outline_markers():
    violations = []
    for path in _python_files(DOMAIN):
        text = path.read_text(encoding="utf-8")
        for start, call in _calls(text):
            before = text[max(0, start - 12):start]
            if "def " in before:
                continue
            if "markers" not in call:
                line = text.count("\n", 0, start) + 1
                violations.append(f"{path.relative_to(ROOT)}:{line}")
    assert violations == []


def test_quality_eight_detector_has_no_user_facing_caller_and_rows_do_not_copy_task_warnings():
    callers = []
    for path in _python_files(DOMAIN):
        text = path.read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if "evaluate_quality(" in line and not line.strip().startswith("def evaluate_quality"):
                callers.append(f"{path.relative_to(ROOT)}:{number}")
    assert callers == []

    plan = (DOMAIN / "technical_response_plan.py").read_text(encoding="utf-8")
    assert '"verify_warnings": []' in plan
    assert "rowsWithDerivedWarnings" not in plan


def test_cross_industry_zero_hardcoding_scan():
    # 设计 §8.5 要求扫描“测试夹具中登记的客户名”。这里从既有夹具登记处读取，
    # 本新增测试自身不重复写入任何真实客户名。
    fixture_text = (ROOT / "tests" / "backend" / "test_technical_tender_ground.py").read_text(encoding="utf-8")
    customer_names = tuple(dict.fromkeys(re.findall(r'"who"\s*:\s*"([^"]+)"', fixture_text)))
    assert customer_names
    middleware_brands = ("Oracle", "MySQL", "SQL Server", "DB2", "达梦", "人大金仓", "WebLogic", "WebSphere", "Tomcat", "Kafka", "RabbitMQ")
    industry_branch = re.compile(r"^\s*(?:if|elif|case)\b.*(?:医疗|医院|银行|烟草|政务|制造)")
    brand_branch = re.compile(r"^\s*(?:if|elif|case)\b.*(?:" + "|".join(re.escape(item) for item in middleware_brands) + r")", re.I)
    violations = []

    for path in _python_files(DOMAIN):
        text = path.read_text(encoding="utf-8")
        for name in customer_names:
            if name in text:
                violations.append(f"customer:{path.relative_to(ROOT)}:{name}")
        for number, line in enumerate(text.splitlines(), start=1):
            if industry_branch.search(line):
                violations.append(f"industry-branch:{path.relative_to(ROOT)}:{number}")
            if brand_branch.search(line):
                violations.append(f"brand-branch:{path.relative_to(ROOT)}:{number}")

    for path in TAXONOMY.rglob("*.json"):
        text = path.read_text(encoding="utf-8")
        for name in customer_names:
            if name in text:
                violations.append(f"customer:{path.relative_to(ROOT)}:{name}")
        if path.name != "product_family.json":
            for brand in middleware_brands:
                if brand in text:
                    violations.append(f"brand-taxonomy:{path.relative_to(ROOT)}:{brand}")
    assert violations == []
