# 为什么有这个文件：实现 PRD MVP §5.8 / §5.8.1 / §5.8.5 第一批核心合规规则体系（P0 规则编号落地）。
# 它解决什么问题：
# 1. 结构化实现 R15（证明材料齐全性核验）、R23（废标红线与关键标星条款响应率核验）、
#    R34（占位符与“待补/待完善”残留字样核验）、R37（技术/商务偏离表一致性核验）；
# 2. 为合规检查中心、分册定稿前置门禁与整本递交导出门禁提供确定性、可复现的编号规则裁决；
# 3. 输出结构化结果：rule_id, title, severity, passed, finding_summary, suggestion 与具体问题项；
# 4. 严禁巨石逻辑膨胀，新业务全部封装在 icg.domain 上下文子包内。

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

from icg.domain.domain import (
    DemoService,
    DemoState,
    DomainError,
    Principal,
    iso_time,
    new_id,
)
from icg.domain.generation_context import evidence_expired
from icg.domain.project_access import (
    VOLUMES,
    is_platform_super,
    lead,
    writable,
)

SHANGHAI = timezone = None
try:
    from icg.domain.export_service import SHANGHAI
except ImportError:
    from datetime import timedelta, timezone
    SHANGHAI = timezone(timedelta(hours=8))


def is_critical_requirement(row: dict) -> bool:
    """判定是否为废标红线或关键标星条款。"""
    text = str(row.get("text", "") or "")
    is_disqual = bool(
        row.get("is_disqualification") is True
        or row.get("category") == "disqualification"
        or "废标" in text
        or "否决" in text
    )
    is_star = bool(
        row.get("importance") == "star"
        or row.get("category") == "star"
        or "★" in text
        or "标星" in text
        or "星号" in text
    )
    return is_disqual or is_star


def plan_is_current(state: DemoState, project_id: str, chapter_id: str) -> bool:
    chapter = state.chapters.get(chapter_id)
    return bool(chapter and chapter.project_id == project_id and chapter.writing_input.is_current)


@dataclass
class ComplianceRuleIssue:
    id: str
    rule_id: str
    code: str
    severity: Literal["blocker", "blocking", "warning", "info"]
    message: str
    requirement_id: str | None = None
    chapter_id: str | None = None
    evidence_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ComplianceRuleResult:
    rule_id: str
    title: str
    severity: Literal["blocker", "blocking", "warning", "info"]
    passed: bool
    finding_summary: str
    suggestion: str
    issues: list[dict[str, Any]] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_SERVICE_PERIOD_WORDS = ("服务期", "工期", "交货期", "服务期限", "交付时限", "运维周期", "实施周期", "完成时限")


def _project_rule_override(workflow: dict, key: str):
    """读取已保存的项目规则覆盖。没有这项时返回 None，检查沿用代码里的原判定。"""
    entry = (workflow.get("rule_overrides") or {}).get(key)
    if isinstance(entry, dict):
        return entry.get("value")
    return None


class ComplianceRulesEngine:
    """PRD P0 级合规规则执行引擎（R15、R23、R34、R37）。"""

    CATALOG = [
        {
            "rule_id": "R01",
            "title": "不可引用的资料禁止引用",
            "category": "evidence",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "未确认、未审核、已停用、已删除或仅供参考的资料不得作为证据引用；章节循环与导出前复核正文 [证] 引用。",
        },
        {
            "rule_id": "R02",
            "title": "资料来源分级与投标主体一致",
            "category": "evidence",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "合作伙伴资料须已登记合作方并上传协议；引用时注明来源；来源分级与投标主体不一致阻断。",
        },
        {
            "rule_id": "R03",
            "title": "资质有效期与信誉核验",
            "category": "qualification",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验营业执照与行业资质证书在投标截止时间是否有效，且未被列入失信被执行人或重大违法名单，过期直接判定阻断红线。",
        },
        {
            "rule_id": "R04",
            "title": "临期与复审提醒",
            "category": "library",
            "default_severity": "info",
            "can_disable": False,
            "description": "每日定时扫描资料库有效期，对 30 天内到期的资料向资料负责人发出复审提醒。",
        },
        {
            "rule_id": "R05",
            "title": "财务指标核验（资产负债率、净利润连续性）",
            "category": "qualification",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验企业审计报告中资产负债率是否低于招标最高限额要求（如不超过70%）、近三年净利润是否为正；严重资不抵债或亏损判定为阻断红线。",
        },
        {
            "rule_id": "R06",
            "title": "业绩案例核验（合同金额、类似项目与签字盖章页）",
            "category": "performance",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验提供的业绩案例合同金额是否达到招标门槛金额、签订时间是否在有效年限内、是否附带双方签字盖章页及验收证明；业绩金额不足或缺少盖章页判定为阻断红线。",
        },
        {
            "rule_id": "R07",
            "title": "原厂授权覆盖与多级授权链核验",
            "category": "qualification",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标明确要求原厂授权时，核验原厂授权书是否覆盖招标涉及的产品、授权链是否逐级有效；缺失原厂授权书判定为阻断红线。",
        },
        {
            "rule_id": "R08",
            "title": "交付周期与进度计划偏离核验",
            "category": "commitment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标明确要求交付天数上限（如60日历天），投标响应承诺交付周期若超过招标上限，判定为负偏离重大违规阻断红线。",
        },
        {
            "rule_id": "R09",
            "title": "服务期/工期与 SLA 承诺核验",
            "category": "commitment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验服务承诺工期是否满足招标文件要求，负偏离或未承诺指标直接判为阻断缺陷。",
        },
        {
            "rule_id": "R10",
            "title": "质保期与服务响应时间核验",
            "category": "commitment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验质保期年限与故障响应时限，低于招标基线或各章节承诺自相矛盾直接判为阻断缺陷。",
        },
        {
            "rule_id": "R11",
            "title": "本单位人员与社保缴纳核验",
            "category": "personnel",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验拟派团队人员归属单位与社保缴纳单位是否与投标主体一致、劳动合同在投标截止时间是否有效，人员归属不一致或社保未连续缴纳判定为阻断红线。",
        },
        {
            "rule_id": "R12",
            "title": "服务响应 SLA 与质保期偏离核验",
            "category": "commitment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标要求质保期最低年限（如3年）及现场到达响应时间（如2小时），响应若低于质保期要求或超出到达响应时间，判定为阻断红线。",
        },
        {
            "rule_id": "R14",
            "title": "必备附件齐全性核验",
            "category": "attachment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验招标文件强制要求的必备附件（开标一览表、法定代表人身份证明与授权委托书、投标保证金证明或电子保函、承诺函、资质证书附件）是否全部上传，缺失任一必备附件判定为阻断红线。",
        },
        {
            "rule_id": "R15",
            "title": "占位符与【待补】清零",
            "category": "content_integrity",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "章节正文与条款响应中的【待补】、占位符与未替换变量须清零后方可导出。",
        },
        {
            "rule_id": "R20",
            "title": "报价雷同排查（分项报价比例与异常一致性排查）",
            "category": "collusion",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "排查分项报价清单是否存在异常数字规律、或明显复制其他投标主体的报价结构，排查违规串通投标风险；识别重大异常判定为阻断红线。",
        },
        {
            "rule_id": "R23",
            "title": "废标红线与关键标星条款响应率核验",
            "category": "matrix",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "废标红线与★关键条款必须100%确认响应并映射有效章节编写正文，未响应直接阻断定稿与递交导出。",
        },
        {
            "rule_id": "R25",
            "title": "其他公司/旧项目名称与文档残留排查",
            "category": "content_integrity",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "扫描正文文本与条款响应，排查复制旧标书遗留的其他公司全称/简称、其他招标人或旧项目名称残留，存在残留判定为阻断红线。",
        },
        {
            "rule_id": "R31",
            "title": "真实巡检报告与敏感信息残留排查",
            "category": "security",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "扫描正文文本排查明文身份证号（18位）、银行卡号、数据库明文口令或整段真实客户现场巡检报告特征，违规暴露高敏信息判定为阻断红线。",
        },
        {
            "rule_id": "R34",
            "title": "AI 痕迹与格式符号残留",
            "category": "content_integrity",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "对话残留句阻断；Markdown 符号（#、**、代码块等）警告，导出时可自动转换。",
        },
        {
            "rule_id": "R35",
            "title": "投标主体自称与称谓统一性核验",
            "category": "consistency",
            "default_severity": "warning",
            "can_disable": False,
            "description": "全册核验投标主体自称（我方/本投标人/公司全称）与对招标方称谓（贵方/招标人/采购人）是否口径统一，提示口径混乱瑕疵。",
        },
        {
            "rule_id": "R37",
            "title": "技术/商务偏离表一致性核验",
            "category": "deviation",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "技术与商务条款偏离表与响应矩阵严格一致性校验；关键条款负偏离强阻断，正偏离与无偏离前后一致。",
        },
        {
            "rule_id": "R13",
            "title": "团队人员配置核验（项目经理执业资格、持证人数门槛）",
            "category": "personnel",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验拟派项目经理是否具备招标文件要求的执业证书（如一级建造师、PMP等）、社保证明连续性及团队专业技术人员配置门槛；项目经理资质缺失或证书不满足判定为阻断红线。",
        },
        {
            "rule_id": "R16",
            "title": "投标保证金与保函有效性核验",
            "category": "finance",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验投标保证金金额是否满足招标文件金额或比例要求、保函有效期是否覆盖投标有效期、出账单位是否与投标主体完全一致；保证金不足或开具单位不一致判定为阻断红线。",
        },
        {
            "rule_id": "R18",
            "title": "联合体投标协议与资质认定核验",
            "category": "consortium",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "若声明联合体投标，核验是否签署正式有效的联合体协议书、牵头人授权及各成员资质分工；非联合体投标放行，若联合体协议缺失或资质不符判定为阻断红线。",
        },
        {
            "rule_id": "R24",
            "title": "响应格式排版与强制表单签名盖章完整性核验",
            "category": "compliance",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验法定代表人或授权委托人签字盖章页、投标函等关键法定表单的签名盖章完整性；缺少签名或盖章占位标记判定为阻断红线。",
        },
        {
            "rule_id": "R32",
            "title": "投标有效期与承诺不可撤销性核验",
            "category": "commitment",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验投标函中承诺的投标有效期是否小于招标文件规定的日历天数（如 90 天）；承诺有效期缩水或附带可撤销条件判定为重大负偏离阻断红线。",
        },
        {
            "rule_id": "R17",
            "title": "关联交易与利害关系回避核验",
            "category": "qualification",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验投标人与招标人、招标代理机构是否存在单位负责人为同一人或控股参股等利害关系；存在实质性利害关系未回避判定为废标红线。",
        },
        {
            "rule_id": "R19",
            "title": "关联投标冲突",
            "category": "qualification",
            "default_severity": "warning",
            "can_disable": False,
            "description": "集团内另一家公司已对同一招标项目同一标段立项（招标编号 + 标段；无编号时按招标人 + 项目名称近似）；项目负责人须填写说明确认无控股、管理关系或单位负责人相同，并通知集团管理员（PRD §5.1.2、§8.3）。",
        },
        {
            # 原先误标为 R19；PRD 没有这条规则，作为扩展规则保留（APP-M2-T096 更正）
            "rule_id": "EXT-GREEN",
            "title": "环保、节能与绿色采购强制产品认证核验",
            "category": "qualification",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验设备耗材是否属于国家强制节能品目并附有效证书清单；强制品目未提供认证判定为废标红线。",
        },
        {
            "rule_id": "R26",
            "title": "知识产权与侵权无争议声明核验",
            "category": "legal",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验方案/产品是否声明自主知识产权并提供侵权免责与争议兜底承诺；缺少合规声明判定为废标红线。",
        },
        {
            "rule_id": "R27",
            "title": "本地化服务网点与常驻技术力量核验",
            "category": "service",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验招标文件强制要求的本地售后网点或驻场机构证明；要求本地化而无有效网点判定为废标红线。",
        },
        {
            "rule_id": "R28",
            "title": "关键技术规格实质性负偏离排查",
            "category": "technical",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "核验技术规格参数偏离表中是否存在招标文件中声明不得负偏离的关键指标负偏离；存在负偏离判定为废标红线。",
        },
        {
            "rule_id": "R29",
            "title": "本公司查重",
            "category": "duplication",
            "default_severity": "warning",
            "can_disable": False,
            "description": "全文检查时与本公司近 24 个月历史标书、同期在编标书和“仅供参考”资料逐字比对，去掉空格标点后连续 8 字相同记一处重复；招标原文、注明出处的段落与英文/数字术语不算。与“仅供参考”资料重复为警告，其余为提示。",
        },
        {
            "rule_id": "R30",
            "title": "超范围响应",
            "category": "scope",
            "default_severity": "warning",
            "can_disable": False,
            "description": "非增值章节中没有对应招标条款的段落为警告；正文中招标未要求的额外数值承诺（时限、次数、人数、比例、期限）为警告，须项目负责人逐条确认，章节循环中直接转人工。",
        },
        {
            "rule_id": "R36",
            "title": "跨分册一致性",
            "category": "consistency",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "技术分册提到的资质、人员须在商务分册有对应证明或人员表；两册偏离口径一致。只有一个分册时跳过并在合标清单写明须人工核对。",
        },
        {
            "rule_id": "R39",
            "title": "披露类条款",
            "category": "disclosure",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标要求披露安全隐患、行政处罚、责任事故时正文须有披露段落；资料库无事件记录时为警告，须项目负责人确认已核实。",
        },
        {
            "rule_id": "R40",
            "title": "评审索引表",
            "category": "index",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标要求评审索引表时，索引表逐项覆盖评分项、顺序与评审标准一致、指向的章节存在；页码合标后填写。",
        },
        {
            "rule_id": "R33",
            "title": "拟派人员条件",
            "category": "personnel",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "学历、专业、工作年限（算到投标截止时间）、证书、人数、角色、AB 角、不得兼任与招标结构化人员条件逐项核对；资格要求不满足阻断，评分要求不满足提示，资料缺失警告。",
        },
        {
            "rule_id": "R38",
            "title": "证明材料与评分要点对应",
            "category": "proof",
            "default_severity": "warning",
            "can_disable": False,
            "description": "评分项要求截图或证明的，每个功能点至少挂一份附件，附件功能点标签或资料内容能找到该功能点或其同义词。",
        },
        {
            "rule_id": "R41",
            "title": "证明材料齐全与盖章",
            "category": "proof",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "资格项要求的证明材料未挂接为阻断，评分项为警告；招标要求盖章时提示人工核对盖章状态。",
        },
        {
            "rule_id": "R42",
            "title": "暗标",
            "category": "blind",
            "default_severity": "blocker",
            "can_disable": False,
            "description": "招标要求暗标时，暗标分册正文不得出现投标人名称简称、人员姓名与联系方式。",
        },
        {
            "rule_id": "R43",
            "title": "AI 腔调检查",
            "category": "style",
            "default_severity": "warning",
            "can_disable": False,
            "description": "套话每千字密度超阈值、否定对比/递进/序列句式超次数、中间段落总结句、连续段首相同时警告；招标原文出现过的词放行。",
        },
        {
            "rule_id": "R44",
            "title": "事实密度检查",
            "category": "facts",
            "default_severity": "warning",
            "can_disable": False,
            "description": "得分章节的可核验具体事实（数字、人员、案例、证据、事实变量）少于评分项数时警告。",
        }
    ]

    # R34 敏感占位符与残留模式
    PLACEHOLDER_REGEXES = [
        re.compile(r"【待补(?:：[^】]*)?】"),
        re.compile(r"\[待补(?:：[^\]]*)?\]"),
        re.compile(r"待补"),
        re.compile(r"【待完善(?:：[^】]*)?】"),
        re.compile(r"\[待完善(?:：[^\]]*)?\]"),
        re.compile(r"待完善"),
        re.compile(r"【待确认(?:：[^】]*)?】"),
        re.compile(r"\[待确认(?:：[^\]]*)?\]"),
        re.compile(r"待确认"),
        re.compile(r"【占位(?:：[^】]*)?】"),
        re.compile(r"\[占位(?:：[^\]]*)?\]"),
        re.compile(r"占位符"),
        re.compile(r"【待定(?:：[^】]*)?】"),
        re.compile(r"\[待定(?:：[^\]]*)?\]"),
        re.compile(r"\b(?:TODO|TBD|FIXME|XXX)\b", re.IGNORECASE),
        re.compile(r"\{\{(?!(?:fact|sla):)[^}]+\}\}"),  # 未替换的模板 Handlebars 变量（排除合法变量标记 {{fact:...}} 与 {{sla:...}}）
        re.compile(r"\$\{(?!(?:fact|sla):)[^}]+\}"),
    ]

    AI_CONVERSATION_RESIDUALS = [
        "希望对你有帮助",
        "作为AI语言模型",
        "作为人工智能模型",
        "以下是为您生成的",
        "如需进一步修改",
        "希望以上方案能满足",
        "如果还有其他需要补充",
    ]


    @classmethod
    def _legacy_misaligned_r01(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R01：招标单位与项目名称提取一致性核验。
        核验项目名称、招标编号与条款/正文中的引用一致性，防范张冠李戴错漏。
        """
        issues: list[ComplianceRuleIssue] = []
        expected_code = str(getattr(project, "tender_number", "") or "").strip()
        expected_name = str(getattr(project, "name", "") or "").strip()

        # 检查项目章节正文
        chapters = [ch for ch in state.chapters.values() if ch.project_id == project.id]
        if volume != "all":
            chapters = [ch for ch in chapters if ch.volume == volume]

        code_pattern = re.compile(r"\b[A-Z0-9]{3,}-[0-9]{4}-[A-Z0-9-]+\b")

        for ch in chapters:
            if not ch.content:
                continue
            # 若正文中出现其他编号且与项目招标编号不符
            if expected_code:
                found_codes = code_pattern.findall(ch.content)
                for fc in set(found_codes):
                    if fc != expected_code:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R01",
                                code="TENDER_NUMBER_CONFLICT",
                                severity="blocker",
                                message=f"章节【{ch.title}】正文中出现与项目招标编号不符的编号：{fc}（期望：{expected_code}）",
                                chapter_id=ch.id,
                                details={"found_code": fc, "expected_code": expected_code},
                            )
                        )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"核验项目名称【{expected_name}】与招标编号【{expected_code or '未设置'}】，正文未发现编号冲突或串标瑕疵。"
            if passed
            else f"发现 {len(issues)} 处项目编号或招标名称不一致风险，存在张冠李戴阻断红线。"
        )
        suggestion = "核验通过" if passed else "请修正正文中错误的招标编号或项目名称，确保与招标公告一致。"

        return ComplianceRuleResult(
            rule_id="R01",
            title="招标单位与项目名称提取一致性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"expected_code": expected_code, "expected_name": expected_name},
        )

    @classmethod
    def _legacy_misaligned_r02(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R02：资质有效性与原件备查承诺核验。
        对明确要求原件备查或资质承诺的关键条款进行响应核验。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked = 0

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            need_original = any(w in text for w in ("原件备查", "原件核对", "提供原件", "核验原件"))
            if not need_original:
                continue

            checked += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            # 检查响应中是否明确承诺真实原件备查
            has_commitment = any(w in resp for w in ("原件备查", "提供原件", "承诺", "真实有效", "备查"))

            if not has_commitment:
                is_crit = is_critical_requirement(req)
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R02",
                        code="QUALIFICATION_ORIGINAL_COMMITMENT_MISSING",
                        severity="blocker" if is_crit else "blocking",
                        message=f"条款要求原件备查，但响应说明中未见明确书面承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"requirement_text": text, "response": resp},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if any(i.severity == "blocker" for i in issues) else ("blocking" if issues else "info")
        summary = (
            f"共核验 {checked} 条原件备查与资质条款，全部具备真实有效原件备查书面承诺。"
            if passed
            else f"共核验 {checked} 条原件备查条款，发现 {len(issues)} 处缺少原件承诺书面声明。"
        )
        suggestion = "核验通过" if passed else "请在响应说明中补充'我方承诺按招标文件要求提供相关真实有效原件备查'。"

        return ComplianceRuleResult(
            rule_id="R02",
            title="资质有效性与原件备查承诺核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked},
        )

    @classmethod
    def check_r03(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        """
        R03：资质有效期与信誉核验。
        核验营业执照与行业资质证书在投标截止时间 deadline 是否有效，且未被列入失信名单；过期或缺失判为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked = 0

        today = (
            datetime.fromtimestamp(now_ts, SHANGHAI).date()
            if now_ts
            else datetime.now(SHANGHAI).date()
        )
        deadline_str = getattr(project, "deadline", "") or ""

        # 1. 核验资质与信誉类条款
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_qual = bool(
                req.get("category") == "qualification"
                or any(w in text for w in ("营业执照", "资质", "许可", "认证证书", "资格证书", "信用", "信誉", "失信", "黑名单", "纳税信用"))
            )
            if not is_qual:
                continue

            checked += 1
            is_crit = is_critical_requirement(req)
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()

            # 信誉/失信名单排查
            if any(w in text for w in ("失信", "黑名单", "信用中国", "受惩黑名单", "违法失信")):
                dishonest_triggers = ("列入失信", "存在失信", "行政处罚", "被执行人", "有失信记录", "重大税收违法")
                has_dishonest = False
                sentences = re.split(r"[，,。；;！!\n]", resp)
                for sentence in sentences:
                    sentence = sentence.strip()
                    for trig in dishonest_triggers:
                        if trig in sentence:
                            t_idx = sentence.find(trig)
                            pre = sentence[:t_idx]
                            negations = ("未", "无", "不", "免", "非", "没", "零", "排除")
                            if not any(neg in pre for neg in negations):
                                has_dishonest = True
                                break
                    if has_dishonest:
                        break
                if has_dishonest:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R03",
                            code="DISHONEST_RECORD_EXISTS",
                            severity="blocker",
                            message=f"投标主体存在被列入失信被执行人或重大税收违法失信记录风险：{text[:50]}",
                            requirement_id=req_id,
                            details={"response": resp},
                        )
                    )
                elif not resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R03",
                            code="CREDIT_COMMITMENT_MISSING",
                            severity="blocker",
                            message=f"招标文件要求的信用与无重大违法记录声明未作响应承诺：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text},
                        )
                    )

            # 资质证书挂接核验
            needs_cert = any(w in text for w in ("营业执照", "资质", "证书", "许可", "认证"))
            if needs_cert:
                evidence_ids = req.get("evidence_ids") or []
                if not evidence_ids:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R03",
                            code="QUALIFICATION_CERTIFICATE_MISSING",
                            severity="blocker",
                            message=f"资质证明材料缺失：招标文件要求的资质/证照未挂接有效证书材料：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text, "is_critical": is_crit},
                        )
                    )
                    continue

                for eid in evidence_ids:
                    evidence = state.library.get(eid)
                    if evidence is None or evidence.get("company_id") != project.company_id:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R03",
                                code="QUALIFICATION_CERTIFICATE_INVALID",
                                severity="blocker",
                                message=f"挂接的资质证明材料不存在或属于其他公司空间：{eid}",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"reason": "cross_company_or_missing"},
                            )
                        )
                        continue

                    if evidence.get("status") != "confirmed":
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R03",
                                code="QUALIFICATION_CERTIFICATE_UNCONFIRMED",
                                severity="blocker",
                                message=f"挂接的资质证明材料【{evidence.get('name', eid)}】尚未完成审核确认",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"status": evidence.get("status")},
                            )
                        )
                        continue

                    if evidence.get("is_dishonest") or "失信" in str(evidence.get("name", "")):
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R03",
                                code="DISHONEST_RECORD_EXISTS",
                                severity="blocker",
                                message=f"挂接的企业材料【{evidence.get('name')}】包含不良信用或失信信息记录",
                                requirement_id=req_id,
                                evidence_id=eid,
                            )
                        )

                    if evidence_expired(evidence, deadline_str, today=today):
                        valid_to = evidence.get("valid_to") or evidence.get("valid_until") or "已过期"
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R03",
                                code="QUALIFICATION_CERTIFICATE_EXPIRED",
                                severity="blocker",
                                message=f"资质证书【{evidence.get('name')}】有效截止期为 {valid_to}，无法覆盖投标截止时间（{deadline_str[:10] or '未设定'}）",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"valid_to": valid_to, "deadline": deadline_str},
                            )
                        )

        # 2. 核验企业基础营业执照有效性（在 library 中登记的 license）
        company_libs = [item for item in state.library.values() if item.get("company_id") == project.company_id]
        license_items = [item for item in company_libs if "营业执照" in str(item.get("name", "")) or item.get("type") == "license"]
        for lic in license_items:
            if evidence_expired(lic, deadline_str, today=today):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R03",
                        code="BUSINESS_LICENSE_EXPIRED",
                        severity="blocker",
                        message=f"企业营业执照【{lic.get('name')}】在投标截止时间已过期失效",
                        evidence_id=lic.get("id"),
                        details={"deadline": deadline_str},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked} 条资质与信誉要求及企业证照，资质证照均在投标截止期内真实有效且无失信记录。"
            if passed
            else f"共核验 {checked} 条资质与信誉要求，发现 {len(issues)} 处资质证照缺失、过期或失信阻断红线。"
        )
        suggestion = "核验通过" if passed else "请补充挂接真实有效且在投标截止期内有效的营业执照与行业资质证书，确保无失信受惩记录。"

        return ComplianceRuleResult(
            rule_id="R03",
            title="资质有效期与信誉核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked, "deadline": deadline_str},
        )

    @classmethod
    def _legacy_misaligned_r04(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R04：联合体投标协议核验。
        当项目为联合体投标时，核验是否已附联合体协议书及各成员资质，缺失判为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        is_consortium = bool(
            getattr(project, "is_consortium", False)
            or getattr(project, "consortium", False)
            or getattr(project, "joint_venture", False)
            or workflow.get("is_consortium")
            or workflow.get("joint_venture")
            or workflow.get("is_joint_venture")
            or state.project_partners.get(project.id)
            or getattr(project, "partner_ids", None)
            or workflow.get("partners")
        )

        if not is_consortium:
            requirements = workflow.get("requirements", {})
            for r in requirements.values():
                t = str(r.get("text", "") or "")
                resp = str(r.get("response", "") or "")
                if "联合体投标" in t and ("是以联合体" in resp or "作为联合体牵头人" in resp or "联合体成员" in resp):
                    is_consortium = True
                    break

        if not is_consortium:
            return ComplianceRuleResult(
                rule_id="R04",
                title="联合体投标协议核验",
                severity="info",
                passed=True,
                finding_summary="本项目为单一主体独立投标，不涉及联合体协议及各成员资质核验。",
                suggestion="核验通过",
                issues=[],
                details={"is_consortium": False},
            )

        # 联合体投标：1. 核验联合体协议书文件
        uploaded_files = workflow.get("files", {})
        if isinstance(uploaded_files, dict):
            file_list = list(uploaded_files.values())
        elif isinstance(uploaded_files, list):
            file_list = uploaded_files
        else:
            file_list = []

        library_files = [item for item in state.library.values() if item.get("company_id") == project.company_id]

        has_agreement = any(
            any(w in str(f.get("name", "") or f.get("title", "") or f.get("filename", "")) for w in ("联合体协议", "联合体投标协议", "联合体协议书", "联合体合作协议"))
            for f in file_list
        ) or any(
            any(w in str(lib.get("name", "")) for w in ("联合体协议", "联合体投标协议", "联合体协议书", "联合体合作协议"))
            for lib in library_files
        ) or bool(workflow.get("consortium_agreement_file_id") or workflow.get("consortium_agreement")) or any(
            bool(p.get("agreement_attachment_id")) for p in (state.project_partners.get(project.id, []) or [])
        )

        if not has_agreement:
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R04",
                    code="CONSORTIUM_AGREEMENT_MISSING",
                    severity="blocker",
                    message="本项目为联合体投标，但未上传由各成员共同盖章签署的《联合体投标协议书》。",
                    details={"is_consortium": True},
                )
            )

        # 2. 核验各成员单位信息与资质文件
        partners = (
            state.project_partners.get(project.id, [])
            or workflow.get("partners", [])
            or getattr(project, "partner_ids", [])
        )

        if not partners and is_consortium:
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R04",
                    code="CONSORTIUM_MEMBERS_MISSING",
                    severity="blocker",
                    message="项目已标记为联合体投标，但未登记联合体成员单位名单。",
                    details={"is_consortium": True},
                )
            )
        else:
            for p in partners:
                p_name = p.get("name") or p.get("partner_entity_id") if isinstance(p, dict) else str(p)
                p_qual = (
                    p.get("license_file_id")
                    or p.get("evidence_ids")
                    or p.get("qualification_id")
                    or p.get("has_qualification")
                    if isinstance(p, dict) else False
                )
                if isinstance(p, dict) and not p_qual:
                    has_lib_qual = any((p_name in str(lib.get("name", ""))) or (lib.get("partner_entity_id") == p_name and lib.get("status") == "confirmed") for lib in library_files)
                    if not has_lib_qual:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R04",
                                code="CONSORTIUM_MEMBER_QUALIFICATION_MISSING",
                                severity="blocker",
                                message=f"联合体成员单位【{p_name}】未上传营业执照或法定资质证明材料。",
                                details={"partner_name": p_name},
                            )
                        )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "联合体投标协议书齐全，各成员单位法定资质文件完备。"
            if passed
            else f"联合体投标核验未通过，发现 {len(issues)} 处协议或成员资质缺失阻断红线。"
        )
        suggestion = "核验通过" if passed else "请上传由联合体牵头人与各成员单位法定代表人签署盖章的协议书，并补充各成员资质证明。"

        return ComplianceRuleResult(
            rule_id="R04",
            title="联合体投标协议核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"is_consortium": is_consortium, "partners_count": len(partners)},
        )

    @classmethod
    def check_r09(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R09：服务期/工期与 SLA 承诺核验。
        核验服务承诺工期是否满足招标文件要求，负偏离或无承诺判为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0
        skip_service_period = _project_rule_override(workflow, "check_service_period") is False

        # 1. 工期与服务期条款核验。项目明确关闭时跳过，SLA 负偏离仍检查。
        for req_id, req in requirements.items():
            if skip_service_period:
                break
            if volume != "all" and req.get("volume") != volume:
                continue
            from icg.domain.technical_clause_cleaning import row_excluded_from_technical

            text = str(req.get("text", "") or "")
            if row_excluded_from_technical(req):
                # 单一事实来源：清洗排除的行（残句/非技术）矩阵不生成响应且禁止手写，
                # R09 必须无条件同步跳过，严禁例外回查造成「无人可答却被要求响应」的定稿死锁。
                # 含独立服务期时长承诺的混合条款在清洗分流阶段已保留为 technical，自然会走到这里。
                continue

            is_service_period = any(w in text for w in _SERVICE_PERIOD_WORDS)
            if not is_service_period:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            # Devin Review 修复2：共享响应有效性判定——服务期承诺真源为已生成正文，
            # 正文未生成有效内容时继续拦截。
            from icg.domain.technical_matrix import effective_response_present
            r09_chapter = state.chapters.get(req.get("chapter_id") or "") if req.get("chapter_id") else None
            if not effective_response_present(req, r09_chapter.content if r09_chapter is not None else ""):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R09",
                        code="SERVICE_PERIOD_COMMITMENT_MISSING",
                        severity="blocker",
                        message=f"服务期/工期条款未填写响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            # 负偏离核验
            is_negative = (
                dev_type in ("negative", "负偏离")
                or any(w in resp for w in ("负偏离", "无法满足工期", "无法按期", "延迟交付", "延长工期", "不能满足服务期", "超出招标要求时限"))
            )
            if is_negative:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R09",
                        code="SERVICE_PERIOD_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"服务期承诺劣于招标文件要求，构成实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )

        # 2. SLA 核心指标承诺核验
        sla = workflow.get("sla") or {}
        sla_values = sla.get("values") or {}
        if isinstance(sla_values, dict):
            for k, item in sla_values.items():
                if not isinstance(item, dict):
                    continue
                checked_count += 1
                val = str(item.get("project_value") or item.get("current_value") or item.get("value") or "").strip()
                dev = str(item.get("deviation") or "").lower()
                name = item.get("name") or k

                if not val:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R09",
                            code="SLA_VALUE_MISSING",
                            severity="blocker",
                            message=f"SLA 核心服务指标【{name}】尚未承诺取值",
                            details={"variable_key": k},
                        )
                    )
                elif dev in ("negative", "负偏离") or item.get("is_negative"):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R09",
                            code="SLA_COMMITMENT_NEGATIVE_DEVIATION",
                            severity="blocker",
                            message=f"SLA 核心指标【{name}】承诺劣于招标基线，存在负偏离",
                            details={"variable_key": k, "value": val},
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked_count} 条服务期/工期与 SLA 承诺项，服务承诺完全满足招标文件基线要求。"
            if passed
            else f"共核验 {checked_count} 条服务期与 SLA 承诺项，发现 {len(issues)} 处负偏离或未承诺阻断缺陷。"
        )
        suggestion = "核验通过" if passed else "请修正负偏离工期表述，补充未填报的 SLA 承诺指标，确保满足招标文件要求。"

        return ComplianceRuleResult(
            rule_id="R09",
            title="服务期/工期与 SLA 承诺核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count},
        )

    @classmethod
    def _legacy_misaligned_r10(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R10：质保期与服务响应时间核验。
        质保期年限与响应时间核验，低于招标基线或各分册自相矛盾判为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        # 1. 质保期条款核验
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_warranty = any(
                w in text for w in ("质保期", "维保期", "保修期", "免费维保", "免费质保", "质量保证期")
            )
            if not is_warranty:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R10",
                        code="WARRANTY_PERIOD_MISSING",
                        severity="blocker",
                        message=f"质保期/维保期条款未填写响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            if dev_type in ("negative", "负偏离") or any(
                w in resp for w in ("负偏离", "无法满足", "不满足质保", "缩短质保期", "少于招标文件要求", "不提供免费质保")
            ):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R10",
                        code="WARRANTY_PERIOD_BELOW_BASELINE",
                        severity="blocker",
                        message=f"承诺质保期低于招标文件基线要求：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )

        # 2. 服务响应时间条款核验
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_response_time = any(
                w in text for w in ("响应时间", "响应时限", "到达现场时间", "解决时限", "故障排除时间", "恢复时限")
            )
            if not is_response_time:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R10",
                        code="RESPONSE_TIME_COMMITMENT_MISSING",
                        severity="blocker",
                        message=f"服务响应时间条款未填写明确响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            if dev_type in ("negative", "负偏离") or any(
                w in resp for w in ("负偏离", "超时响应", "无法达到响应时间", "响应时间延长", "无法满足响应")
            ):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R10",
                        code="RESPONSE_TIME_BELOW_BASELINE",
                        severity="blocker",
                        message=f"服务响应时间承诺劣于招标文件基线要求：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )

        # 3. 章节间质保期与响应时间一致性核验（全文一致性）
        chapters = [ch for ch in state.chapters.values() if ch.project_id == project.id]
        if volume != "all":
            chapters = [ch for ch in chapters if ch.volume == volume]

        warranty_pattern = re.compile(r"([1-9][0-9]*)\s*年(?:免费)?(?:质保|维保|保修)")
        found_warranties: dict[int, list[str]] = {}
        for ch in chapters:
            if not ch.content:
                continue
            matches = warranty_pattern.findall(ch.content)
            for m in matches:
                y = int(m)
                found_warranties.setdefault(y, []).append(ch.title)

        if len(found_warranties) > 1:
            years_str = " vs ".join(f"{y}年（{', '.join(titles)}）" for y, titles in found_warranties.items())
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R10",
                    code="WARRANTY_PERIOD_INCONSISTENT",
                    severity="blocker",
                    message=f"投标文件各章节质保期年限承诺自相矛盾：{years_str}",
                    details={"warranties": {str(k): v for k, v in found_warranties.items()}},
                )
            )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked_count} 条质保期与响应时限条款，承诺均满足招标要求且全册口径一致。"
            if passed
            else f"共核验 {checked_count} 条质保与响应条款，发现 {len(issues)} 处低于基线或自相矛盾阻断红线。"
        )
        suggestion = "核验通过" if passed else "请修正低于招标要求的质保与响应指标，统一各章节承诺年限与响应时限。"

        return ComplianceRuleResult(
            rule_id="R10",
            title="质保期与服务响应时间核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count},
        )


    @classmethod
    def check_r35(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R35：投标主体自称与称谓统一性核验。
        检查全册自称口径（我方/本公司/本单位）及客户称呼规范性。
        """
        issues: list[ComplianceRuleIssue] = []
        chapters = [ch for ch in state.chapters.values() if ch.project_id == project.id]
        if volume != "all":
            chapters = [ch for ch in chapters if ch.volume == volume]

        self_terms = {"我方": 0, "本投标人": 0, "我司": 0, "我们公司": 0, "本单位": 0}
        counter_terms = {"贵方": 0, "招标人": 0, "采购人": 0, "甲方": 0}

        for ch in chapters:
            content = ch.content or ""
            for t in self_terms:
                self_terms[t] += content.count(t)
            for t in counter_terms:
                counter_terms[t] += content.count(t)

        used_self = [t for t, cnt in self_terms.items() if cnt > 0]
        if len(used_self) > 2:
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R35",
                    code="SELF_DESIGNATION_INCONSISTENT",
                    severity="warning",
                    message=f"投标主体自称口径不统一，混合使用了多种表达：{', '.join(used_self)}（建议统一为'我方'或'本投标人'）",
                    details={"used_self": used_self, "counts": self_terms},
                )
            )

        if counter_terms["甲方"] > 0:
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R35",
                    code="COUNTERPARTY_DESIGNATION_IRREGULAR",
                    severity="warning",
                    message="投标文件正文中出现'甲方'非规范招投标称谓（建议规范使用'贵方'或'招标人/采购人'）",
                    details={"counts": counter_terms},
                )
            )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "warning" if issues else "info"
        summary = (
            "全册自称与称谓口径一致规范。"
            if passed
            else f"检测到 {len(issues)} 处称谓口径不一致或非规范称谓风险提示。"
        )
        suggestion = "核验通过" if passed else "建议通读全书，将自称统一规范为'我方'，客户称谓统一为'贵方/招标人'。"

        return ComplianceRuleResult(
            rule_id="R35",
            title="投标主体自称与称谓统一性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"self_terms": self_terms, "counter_terms": counter_terms},
        )

    @classmethod
    def _legacy_misaligned_r15(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        """
        R15：证明材料齐全性核验。
        检查证明类要求是否有已生效且在保质期内的资质/业绩证据挂接。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0
        missing_count = 0
        expired_count = 0

        today = (
            datetime.fromtimestamp(now_ts, SHANGHAI).date()
            if now_ts
            else datetime.now(SHANGHAI).date()
        )

        for req in requirements.values():
            if volume != "all" and req.get("volume") != volume:
                continue

            # 判定是否为证明类要求
            text = str(req.get("text", "") or "")
            need_evidence = bool(
                req.get("need_evidence") is True
                or any(w in text for w in ("资质", "证书", "证明", "业绩", "授权", "合同", "认证", "发票", "财务", "纳税", "社保"))
            )
            if not need_evidence:
                continue

            checked_count += 1
            is_crit = is_critical_requirement(req)
            sev: Literal["blocker", "blocking"] = "blocker" if is_crit else "blocking"
            evidence_ids = req.get("evidence_ids") or []

            # 1. 证据缺失校验
            if not evidence_ids:
                missing_count += 1
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R15",
                        code="EVIDENCE_MISSING",
                        severity=sev,
                        message=f"证明类条款缺少已确认的企业证据挂接：{text[:50]}",
                        requirement_id=req.get("id"),
                        details={"is_critical": is_crit, "volume": req.get("volume")},
                    )
                )
                continue

            # 2. 挂接证据有效性与保质期校验
            for eid in evidence_ids:
                evidence = state.library.get(eid)
                if evidence is None or evidence.get("company_id") != project.company_id:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R15",
                            code="EVIDENCE_NOT_USABLE",
                            severity=sev,
                            message="条款引用的证明材料不存在或属于其他公司空间",
                            requirement_id=req.get("id"),
                            evidence_id=eid,
                            details={"reason": "cross_company_or_missing"},
                        )
                    )
                    continue

                if evidence.get("status") != "confirmed":
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R15",
                            code="EVIDENCE_NOT_USABLE",
                            severity=sev,
                            message=f"条款引用的证明材料尚未确认（状态：{evidence.get('status')}）",
                            requirement_id=req.get("id"),
                            evidence_id=eid,
                            details={"evidence_name": evidence.get("name")},
                        )
                    )
                    continue

                if evidence.get("type") == "history":
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R15",
                            code="EVIDENCE_NOT_USABLE",
                            severity=sev,
                            message="历史参考资料仅供内部查阅，禁止作为正式投标证明材料引用",
                            requirement_id=req.get("id"),
                            evidence_id=eid,
                            details={"type": "history"},
                        )
                    )
                    continue

                # 有效期校验
                if evidence_expired(evidence, project.deadline, today=today):
                    expired_count += 1
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R15",
                            code="EVIDENCE_EXPIRED",
                            severity=sev,
                            message=f"证明材料有效期（{evidence.get('valid_until') or evidence.get('valid_to')}）无法覆盖投标截止日",
                            requirement_id=req.get("id"),
                            evidence_id=eid,
                            details={"evidence_name": evidence.get("name"), "deadline": project.deadline},
                        )
                    )

        passed = len(issues) == 0
        overall_severity: Literal["blocker", "blocking", "warning", "info"] = (
            "blocker"
            if any(i.severity == "blocker" for i in issues)
            else ("blocking" if issues else "info")
        )

        if passed:
            summary = f"共核验 {checked_count} 条证明类要求，全部已挂接有效且在保质期内的证明材料。"
            suggestion = "证明材料完备，符合PRD R15齐全性门禁要求。"
        else:
            summary = f"共核验 {checked_count} 条证明类要求，发现 {len(issues)} 处材料缺失或失效缺陷（缺失 {missing_count} 项，过期 {expired_count} 项）。"
            suggestion = "请在企业资料库中核实并挂接有效资质证书、业绩合同或认证文件，确保有效期覆盖投标截止日。"

        return ComplianceRuleResult(
            rule_id="R15",
            title="证明材料齐全性核验",
            severity=overall_severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_requirements": checked_count, "missing_count": missing_count, "expired_count": expired_count},
        )

    @classmethod
    def check_r23(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R23：废标红线与关键标星条款响应率核验。
        100% 覆盖与非空确认，未响应则 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        total_critical = 0

        for req in requirements.values():
            if volume != "all" and req.get("volume") != volume:
                continue

            if not is_critical_requirement(req):
                continue

            total_critical += 1
            text = str(req.get("text", "") or "")
            req_id = req.get("id")

            # 1. 状态必须已确认（不能为 pending 或 rejected）
            if req.get("status") == "pending":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="REQUIREMENT_PENDING",
                        severity="blocker",
                        message=f"废标红线/标星条款尚未确认响应：{text[:50]}",
                        requirement_id=req_id,
                        details={"category": req.get("category"), "status": req.get("status")},
                    )
                )
            elif req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="CRITICAL_REQUIREMENT_REJECTED",
                        severity="blocker",
                        message=f"废标红线与标星条款绝对禁止忽略或标记为不适用：{text[:50]}",
                        requirement_id=req_id,
                        details={"category": req.get("category"), "status": req.get("status")},
                    )
                )

            # 2. 必须映射到本分册有效章节
            chapter_id = req.get("chapter_id")
            chapter = state.chapters.get(chapter_id) if chapter_id else None
            if chapter is None or chapter.project_id != project.id or chapter.volume != req.get("volume"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="MATRIX_MAPPING_MISSING",
                        severity="blocker",
                        message=f"废标/标星条款未映射到本分册有效章节：{text[:50]}",
                        requirement_id=req_id,
                        details={"mapped_chapter_id": chapter_id},
                    )
                )

            # 3. 条款响应必须非空且不得含待补
            resp = str(req.get("response", "") or "").strip()
            # Devin Review 修复2：共享响应有效性判定——awaiting 技术行须挂载章节正文已生成
            # 有效内容才视为已响应；正文未生成继续按废标阻断，不放松关键条款把关。
            from icg.domain.technical_matrix import effective_response_present
            if resp and ("待补" in resp or "待完善" in resp):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="CRITICAL_RESPONSE_INVALID",
                        severity="blocker",
                        message=f"废标/标星条款响应内容包含待补瑕疵：{resp[:40]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
            elif not effective_response_present(req, chapter.content if chapter is not None else ""):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="MATRIX_RESPONSE_MISSING",
                        severity="blocker",
                        message=f"废标/标星条款响应内容为空：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )

            # 4. 章节正文校验
            if chapter is not None:
                content = str(chapter.content or "").strip()
                if not content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R23",
                            code="CHAPTER_CONTENT_EMPTY",
                            severity="blocker",
                            message=f"关键条款映射章节正文为空：{chapter.title}",
                            requirement_id=req_id,
                            chapter_id=chapter.id,
                        )
                    )
                elif "待补" in content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R23",
                            code="CHAPTER_CONTENT_PENDING",
                            severity="blocker",
                            message=f"关键条款映射章节正文包含待补内容：{chapter.title}",
                            requirement_id=req_id,
                            chapter_id=chapter.id,
                        )
                    )

            # 5. 引用核对状态校验
            if req.get("reference_status") == "unresolved":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R23",
                        code="REFERENCE_UNRESOLVED",
                        severity="blocker",
                        message=f"关键条款招标文件引用尚未人工核对：{text[:50]}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"

        if passed:
            summary = f"共核验 {total_critical} 条废标红线与关键标星条款，100% 确认响应并映射有效章节正文。"
            suggestion = "废标红线与★条款响应率 100%，符合导出合规门禁。"
        else:
            summary = f"共核验 {total_critical} 条废标红线与关键标星条款，发现 {len(issues)} 处阻断缺陷（未响应、未映射或正文待补）。"
            suggestion = "废标红线与★条款必须实现 100% 实质性响应、映射有效章节并完成正文编写，严禁缺漏、忽略或残留待补。"

        return ComplianceRuleResult(
            rule_id="R23",
            title="废标红线与关键标星条款响应率核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"total_critical_requirements": total_critical, "blocker_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r34(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R34：占位符与“待补/待完善”残留字样核验。
        检测到残留即为 blocking / blocker，禁止带草稿瑕疵导出。
        """
        issues: list[ComplianceRuleIssue] = []

        # 1. 扫描相关章节正文
        chapters = [
            c for c in state.chapters.values()
            if c.project_id == project.id and (volume == "all" or c.volume == volume)
        ]

        for chapter in chapters:
            content = chapter.content or ""
            if not content.strip():
                continue

            # 检查占位符正则
            for pattern in cls.PLACEHOLDER_REGEXES:
                match = pattern.search(content)
                if match:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R34",
                            code="PLACEHOLDER_RESIDUAL",
                            severity="blocking",
                            message=f"章节《{chapter.title}》正文包含占位符或待补字样：'{match.group(0)}'",
                            chapter_id=chapter.id,
                            details={"matched_token": match.group(0), "volume": chapter.volume},
                        )
                    )
                    break

            # 检查 AI 遗留对话残留
            for dialogue in cls.AI_CONVERSATION_RESIDUALS:
                if dialogue in content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R34",
                            code="AI_CONVERSATION_RESIDUAL",
                            severity="blocking",
                            message=f"章节《{chapter.title}》正文检测到 AI 对话残留语句：'{dialogue}'",
                            chapter_id=chapter.id,
                            details={"dialogue": dialogue, "volume": chapter.volume},
                        )
                    )
                    break

        # 2. 扫描条款响应矩阵
        requirements = workflow.get("requirements", {})
        for req in requirements.values():
            if volume != "all" and req.get("volume") != volume:
                continue

            resp = req.get("response", "") or ""
            is_crit = is_critical_requirement(req)
            sev: Literal["blocker", "blocking"] = "blocker" if is_crit else "blocking"

            for pattern in cls.PLACEHOLDER_REGEXES:
                match = pattern.search(resp)
                if match:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R34",
                            code="PLACEHOLDER_RESIDUAL",
                            severity=sev,
                            message=f"条款响应文本包含占位符或待补标记：'{match.group(0)}'",
                            requirement_id=req.get("id"),
                            details={"matched_token": match.group(0), "is_critical": is_crit},
                        )
                    )
                    break

        passed = len(issues) == 0
        overall_severity: Literal["blocker", "blocking", "warning", "info"] = (
            "blocker"
            if any(i.severity == "blocker" for i in issues)
            else ("blocking" if issues else "info")
        )

        if passed:
            summary = "正文与条款响应中未发现待补、占位符或 AI 对话残留字样。"
            suggestion = "正文内容清洁完整，符合 PRD R34 占位符清零门禁要求。"
        else:
            summary = f"在 {len(issues)} 处正文或条款响应中检测到“待补/占位符/AI残留”字样，导出阻断。"
            suggestion = "请人工清理相关章节正文与条款响应中的【待补】、TODO占位符及AI遗留对话，确保交付文件严谨完整。"

        return ComplianceRuleResult(
            rule_id="R34",
            title="占位符与“待补/待完善”残留字样核验",
            severity=overall_severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"residual_locations_count": len(issues)},
        )

    @classmethod
    def check_r37(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R37：技术/商务偏离表一致性核验。
        负偏离强阻断，正偏离与无偏离一致性校验。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        total_checked = 0
        negative_deviations = 0
        positive_deviations = 0

        # 获取工作流中显式登记的偏离表字典（如果有）
        deviations_map = workflow.get("deviations", {})

        for req in requirements.values():
            if volume != "all" and req.get("volume") != volume:
                continue

            total_checked += 1
            req_id = req.get("id")
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "")
            is_crit = is_critical_requirement(req)

            # 偏离类型推断：优先读取字段，次之读取偏离表字典，再次语义推导
            dev_type = req.get("deviation_type")
            if not dev_type and req_id in deviations_map:
                dev_type = deviations_map[req_id].get("type")

            # 归一化为 standard: none, positive, negative
            normalized_type: Literal["none", "positive", "negative"] = "none"
            if dev_type in ("negative", "负偏离"):
                normalized_type = "negative"
            elif dev_type in ("positive", "正偏离"):
                normalized_type = "positive"
            elif dev_type in ("none", "无偏离", "完全满足"):
                normalized_type = "none"
            else:
                # 语义推断
                if any(w in resp for w in ("负偏离", "无法满足", "不满足指标", "存在负偏离")):
                    normalized_type = "negative"
                elif any(w in resp for w in ("正偏离", "优于要求", "高于招标要求", "指标更优")):
                    normalized_type = "positive"
                else:
                    normalized_type = "none"

            # 1. 负偏离强门禁
            if normalized_type == "negative":
                negative_deviations += 1
                if is_crit:
                    # 关键废标/标星条款绝对禁止负偏离！
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R37",
                            code="DEVIATION_NEGATIVE_CRITICAL",
                            severity="blocker",
                            message=f"废标红线与标星关键条款绝对禁止负偏离：{text[:50]}",
                            requirement_id=req_id,
                            details={"is_critical": True, "response": resp},
                        )
                    )
                else:
                    # 一般条款负偏离：缺少书面说明则 blocker，有说明则 blocking
                    explanation = req.get("deviation_reason") or req.get("reason") or ""
                    if not explanation.strip():
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R37",
                                code="DEVIATION_NEGATIVE_UNEXPLAINED",
                                severity="blocker",
                                message=f"条款存在负偏离但缺少审批说明：{text[:50]}",
                                requirement_id=req_id,
                                details={"response": resp},
                            )
                        )
                    else:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R37",
                                code="DEVIATION_NEGATIVE_EXISTS",
                                severity="blocking",
                                message=f"条款存在负偏离，须由项目负责人专项核准确认方可导出：{text[:50]}",
                                requirement_id=req_id,
                                details={"explanation": explanation, "response": resp},
                            )
                        )

            # 2. 偏离表与响应文本矛盾冲突核验
            if normalized_type == "negative":
                if any(w in resp for w in ("完全满足", "无偏离", "100%满足", "全部满足")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R37",
                            code="DEVIATION_CONFLICT",
                            severity="blocker",
                            message="偏离表登记为负偏离，但条款响应文本声称完全满足/无偏离，前后自相矛盾",
                            requirement_id=req_id,
                            details={"deviation_type": "negative", "response": resp},
                        )
                    )
            elif normalized_type == "none":
                if any(w in resp for w in ("负偏离", "无法满足", "不满足")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R37",
                            code="DEVIATION_CONFLICT",
                            severity="blocker",
                            message="偏离表登记为无偏离，但条款响应文本表述存在负偏离或无法满足",
                            requirement_id=req_id,
                            details={"deviation_type": "none", "response": resp},
                        )
                    )

            # 3. 正偏离充分性校验
            if normalized_type == "positive":
                positive_deviations += 1
                explanation = req.get("deviation_reason") or req.get("reason") or resp
                if len(explanation.strip()) < 6:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R37",
                            code="DEVIATION_POSITIVE_UNEXPLAINED",
                            severity="warning",
                            message=f"正偏离条款未详细阐述优于招标要求的具体参数或技术指标：{text[:50]}",
                            requirement_id=req_id,
                            details={"explanation": explanation},
                        )
                    )

        passed = len(issues) == 0
        overall_severity: Literal["blocker", "blocking", "warning", "info"] = (
            "blocker"
            if any(i.severity == "blocker" for i in issues)
            else ("blocking" if any(i.severity == "blocking" for i in issues) else ("warning" if issues else "info"))
        )

        if passed:
            summary = f"共核验 {total_checked} 条偏离表与条款矩阵，响应与偏离声明严格一致，无关键负偏离。"
            suggestion = "偏离表一致性核验通过，符合投标偏离管理规范。"
        else:
            summary = f"共核验 {total_checked} 条偏离表与条款矩阵，发现 {len(issues)} 处偏离表矛盾或关键负偏离（负偏离 {negative_deviations} 项，正偏离 {positive_deviations} 项）。"
            suggestion = "关键条款禁止负偏离；请消减负偏离项，修正矛盾偏离表述，并为正偏离项补充实质优越性说明。"

        return ComplianceRuleResult(
            rule_id="R37",
            title="技术/商务偏离表一致性核验",
            severity=overall_severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={
                "total_checked": total_checked,
                "negative_deviations": negative_deviations,
                "positive_deviations": positive_deviations,
            },
        )

    @classmethod
    def check_r07(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        """
        R07：原厂授权覆盖与多级授权链核验。
        招标明确要求原厂授权时，核验原厂授权书是否覆盖招标涉及的产品、授权链是否逐级有效；缺失原厂授权书判定为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        today = (
            datetime.fromtimestamp(now_ts, SHANGHAI).date()
            if now_ts
            else datetime.now(SHANGHAI).date()
        )
        deadline_str = getattr(project, "deadline", "") or ""

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            requires_auth = bool(
                req.get("requires_original_authorization")
                or req.get("requires_authorization")
                or any(w in text for w in ("原厂授权", "原厂商授权", "制造商授权", "原厂服务承诺", "原厂售后", "原厂技术支持", "代理授权书", "原厂盖章授权"))
            )
            if not requires_auth:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()

            # 1. 响应文本明确声称无授权
            if any(w in resp for w in ("无原厂授权", "无法提供原厂授权", "未获得原厂授权", "缺少原厂授权")):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R07",
                        code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                        severity="blocker",
                        message=f"条款要求原厂授权，但响应声明无法提供或未获得原厂授权：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 2. 证据材料挂接核验
            evidence_ids = req.get("evidence_ids") or []
            if not evidence_ids:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R07",
                        code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                        severity="blocker",
                        message=f"招标明确要求原厂授权，但未挂接已确认的原厂授权证明材料：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            # 3. 证据有效性、跨租户、有效期及产品覆盖核验
            for eid in evidence_ids:
                evidence = state.library.get(eid)
                if evidence is None or evidence.get("company_id") != project.company_id:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R07",
                            code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                            severity="blocker",
                            message=f"挂接的原厂授权材料不存在或属于其他公司空间：{eid}",
                            requirement_id=req_id,
                            evidence_id=eid,
                            details={"reason": "cross_company_or_missing"},
                        )
                    )
                    continue

                if evidence.get("status") != "confirmed":
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R07",
                            code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                            severity="blocker",
                            message=f"挂接的原厂授权书【{evidence.get('name', eid)}】尚未审核确认",
                            requirement_id=req_id,
                            evidence_id=eid,
                            details={"status": evidence.get("status")},
                        )
                    )
                    continue

                if evidence_expired(evidence, deadline_str, today=today):
                    valid_to = evidence.get("valid_to") or evidence.get("valid_until") or "已过期"
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R07",
                            code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                            severity="blocker",
                            message=f"原厂授权书【{evidence.get('name')}】有效截止期为 {valid_to}，无法覆盖投标截止时间（{deadline_str[:10] or '未设定'}）",
                            requirement_id=req_id,
                            evidence_id=eid,
                            details={"valid_to": valid_to, "deadline": deadline_str},
                        )
                    )

                # 产品/品牌覆盖核验
                req_product = req.get("product_name") or req.get("product") or ""
                if not req_product:
                    for prod_candidate in ("Oracle数据库", "MySQL数据库", "达梦数据库", "人大金仓", "openGauss", "华为交换机", "思科路由器"):
                        if prod_candidate in text:
                            req_product = prod_candidate
                            break

                ev_name = str(evidence.get("name", ""))
                ev_content = str(evidence.get("content", ""))
                if req_product:
                    covered = evidence.get("covered_products") or evidence.get("products") or []
                    is_covered = (
                        (covered and req_product in covered)
                        or (req_product in ev_name or req_product in ev_content)
                    ) and not ("未覆盖" in ev_content or "不覆盖" in ev_content or "未覆盖" in ev_name)
                    if not is_covered:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R07",
                                code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                                severity="blocker",
                                message=f"原厂授权书【{ev_name}】未覆盖招标文件指定产品【{req_product}】",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"required_product": req_product, "covered_products": covered},
                            )
                        )

                # 4. 多级授权链核验
                is_multilevel = bool(
                    evidence.get("auth_type") in ("agent", "transfer", "multilevel")
                    or evidence.get("is_agent_authorization")
                    or evidence.get("chain_depth", 1) > 1
                    or evidence.get("upstream_authorization_id")
                    or evidence.get("requires_chain")
                    or any(w in ev_name + ev_content for w in ("转授权", "代理授权", "二级代理", "多级授权"))
                )
                if is_multilevel:
                    upstream_id = evidence.get("upstream_authorization_id")
                    chain_broken = bool(
                        evidence.get("chain_broken") is True
                        or evidence.get("is_chain_valid") is False
                        or any(w in ev_name + ev_content for w in ("授权链断裂", "链条断裂", "多级授权链断裂", "缺失上级授权", "缺失上游", "上游未登记"))
                        or (not upstream_id and not evidence.get("authorization_chain") and not ("原厂" in ev_content and "一级" in ev_content) and any(w in ev_name + ev_content for w in ("断裂", "未登记")))
                    )
                    if chain_broken:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R07",
                                code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                                severity="blocker",
                                message=f"原厂多级转授权链条不完整或已断裂，缺失上游原厂一级授权：【{evidence.get('name')}】",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"chain_broken": True},
                            )
                        )
                    elif upstream_id:
                        upstream = state.library.get(upstream_id)
                        if upstream is None or upstream.get("company_id") != project.company_id:
                            issues.append(
                                ComplianceRuleIssue(
                                    id=new_id("issue"),
                                    rule_id="R07",
                                    code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                                    severity="blocker",
                                    message=f"上游原厂授权文件【{upstream_id}】不存在或非本公司材料，多级授权链断裂",
                                    requirement_id=req_id,
                                    evidence_id=eid,
                                )
                            )
                        elif evidence_expired(upstream, deadline_str, today=today):
                            issues.append(
                                ComplianceRuleIssue(
                                    id=new_id("issue"),
                                    rule_id="R07",
                                    code="ORIGINAL_MANUFACTURER_AUTHORIZATION_MISSING",
                                    severity="blocker",
                                    message=f"上级原厂授权文件已过期失效，导致多级转授权链无效",
                                    requirement_id=req_id,
                                    evidence_id=eid,
                                )
                            )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked_count} 条原厂授权要求，全部挂接有效且覆盖完整的多级原厂授权书。"
            if passed and checked_count > 0
            else (
                "本项目无需原厂授权，自动放行。"
                if passed
                else f"共核验 {checked_count} 条原厂授权要求，发现 {len(issues)} 处原厂授权缺失或授权链失效阻断红线。"
            )
        )
        suggestion = "核验通过" if passed else "请补充挂接真实有效覆盖招标产品的原厂授权书，并确保多级转授权链条完整有效。"

        return ComplianceRuleResult(
            rule_id="R07",
            title="原厂授权覆盖与多级授权链核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count},
        )

    @classmethod
    def check_r11(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        """
        R11：本单位人员与社保缴纳核验。
        招标要求拟派团队为本单位人员时，核验拟派人员归属单位与社保缴纳单位是否与投标主体一致、劳动合同在投标截止时间是否有效；人员归属不一致或社保未连续缴纳判定为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        today = (
            datetime.fromtimestamp(now_ts, SHANGHAI).date()
            if now_ts
            else datetime.now(SHANGHAI).date()
        )
        deadline_str = getattr(project, "deadline", "") or ""

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_personnel_req = bool(
                req.get("category") in ("personnel", "team")
                or any(w in text for w in ("本单位人员", "本单位在职", "社保", "社会保险", "社保证明", "连续缴纳", "劳动合同", "拟派人员", "拟派团队", "项目经理社保", "项目负责人社保"))
            )
            if not is_personnel_req:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()

            # 1. 响应文本中人员借调或社保不一致排查
            mismatch_phrases = ("非本单位", "挂靠", "借调人员", "第三方代缴", "社保不在本单位", "未缴纳社保", "社保中断", "社保不一致", "劳务派遣未合规")
            if any(p in resp for p in mismatch_phrases):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R11",
                        code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                        severity="blocker",
                        message=f"拟派人员归属单位或社保缴纳单位与投标主体不一致，存在违规借调或挂靠风险：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 2. 证明材料挂接核验（社保证明、劳动合同）
            evidence_ids = req.get("evidence_ids") or []
            own_staff_words = ("本单位人员",) if _project_rule_override(workflow, "require_own_staff") is not False else ()
            needs_evidence = any(w in text for w in ("社保证明", "社保缴纳", "连续缴纳", "劳动合同", "证明材料", *own_staff_words))
            if needs_evidence and not evidence_ids:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R11",
                        code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                        severity="blocker",
                        message=f"条款要求提供本单位人员社保证明或劳动合同，但未挂接证明材料：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            for eid in evidence_ids:
                evidence = state.library.get(eid)
                if evidence is None or evidence.get("company_id") != project.company_id:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R11",
                            code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                            severity="blocker",
                            message=f"挂接的人员社保证明或劳动合同不存在或属于其他公司空间：{eid}",
                            requirement_id=req_id,
                            evidence_id=eid,
                        )
                    )
                    continue

                if evidence.get("status") != "confirmed":
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R11",
                            code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                            severity="blocker",
                            message=f"挂接的人员材料【{evidence.get('name', eid)}】尚未审核确认",
                            requirement_id=req_id,
                            evidence_id=eid,
                        )
                    )
                    continue

                # 社保缴纳单位不一致校验
                ev_name = str(evidence.get("name", ""))
                ev_content = str(evidence.get("content", ""))
                mismatch = bool(
                    evidence.get("social_security_mismatch")
                    or (
                        evidence.get("social_security_company")
                        and evidence.get("social_security_company") != project.company_id
                    )
                    or any(w in ev_name + ev_content for w in ("社保不一致", "社保不在本单位", "第三方劳务派遣", "第三方代缴", "劳务派遣社保", "代缴社保"))
                )
                if mismatch:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R11",
                            code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                            severity="blocker",
                            message=f"人员证明材料【{evidence.get('name')}】显示的社保缴纳单位与投标主体不一致",
                            requirement_id=req_id,
                            evidence_id=eid,
                            details={"evidence_company": evidence.get("social_security_company"), "project_company": project.company_id},
                        )
                    )

                # 项目覆盖的连续缴纳月数。未设置时仍按原文里的断缴说法判断。
                override_months = (workflow.get("rule_overrides") or {}).get("social_insurance_months") or {}
                required_months = override_months.get("value")
                paid_months = evidence.get("social_insurance_months")
                for override_key, override_entry in (workflow.get("rule_overrides") or {}).items():
                    if not str(override_key).startswith("proof_valid_days.") or not isinstance(override_entry, dict):
                        continue
                    material = str(override_key).split(".", 1)[1]
                    allowed_days = override_entry.get("value")
                    age_days = evidence.get("age_days")
                    if material and material in str(evidence.get("name") or "") and isinstance(allowed_days, int) and isinstance(age_days, int) and age_days > allowed_days:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R11",
                                code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                                severity="blocker",
                                message=f"人员材料【{evidence.get('name')}】已开具 {age_days} 天，超过本项目允许的 {allowed_days} 天",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"material": material, "allowed_days": allowed_days, "age_days": age_days},
                            )
                        )

                if isinstance(required_months, int) and isinstance(paid_months, int) and paid_months < required_months:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R11",
                            code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                            severity="blocker",
                            message=f"人员社保证明【{evidence.get('name')}】连续缴纳 {paid_months} 个月，少于本项目要求的 {required_months} 个月",
                            requirement_id=req_id,
                            evidence_id=eid,
                            details={"required_months": required_months, "paid_months": paid_months},
                        )
                    )

                # 社保未连续缴纳校验
                interrupted = bool(
                    evidence.get("continuous_payment") is False
                    or evidence.get("is_continuous_payment") is False
                    or evidence.get("interrupted") is True
                    or any(w in ev_name + ev_content for w in ("未连续缴纳", "存在断缴", "社保中断", "断缴", "补缴未连续"))
                )
                if interrupted:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R11",
                            code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                            severity="blocker",
                            message=f"人员社保证明【{evidence.get('name')}】未满足连续缴纳要求（存在断缴或不足月）",
                            requirement_id=req_id,
                            evidence_id=eid,
                        )
                    )

                # 劳动合同有效期校验
                if "劳动合同" in str(evidence.get("name", "")) or evidence.get("type") == "contract":
                    if evidence_expired(evidence, deadline_str, today=today):
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R11",
                                code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                                severity="blocker",
                                message=f"拟派人员劳动合同【{evidence.get('name')}】在投标截止时间已过期失效",
                                requirement_id=req_id,
                                evidence_id=eid,
                                details={"deadline": deadline_str},
                            )
                        )

        # 3. 结构化拟派团队人员核验
        team_members = workflow.get("team", []) or workflow.get("personnel", [])
        if isinstance(team_members, dict):
            team_members = list(team_members.values())
        for member in team_members:
            if not isinstance(member, dict):
                continue
            m_name = member.get("name") or member.get("personnel_id")
            if member.get("social_security_status") in ("mismatch", "unpaid", "interrupted", "third_party"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R11",
                        code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                        severity="blocker",
                        message=f"拟派团队人员【{m_name}】社保状态异常（{member.get('social_security_status')}），未在投标主体正常连续缴纳",
                        details={"member": m_name, "status": member.get("social_security_status")},
                    )
                )
            if member.get("company") and member.get("company") != project.company_id and not member.get("is_branch"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R11",
                        code="PERSONNEL_SOCIAL_SECURITY_MISMATCH",
                        severity="blocker",
                        message=f"拟派人员【{m_name}】劳动归属单位（{member.get('company')}）与投标主体不一致",
                        details={"member": m_name, "company": member.get("company")},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked_count} 条拟派人员与社保要求，人员归属及社保连续缴纳证明完备合规。"
            if passed and checked_count > 0
            else (
                "本项目未要求特定拟派团队本单位社保，自动放行。"
                if passed
                else f"共核验拟派团队与社保要求，发现 {len(issues)} 处人员归属或社保缴纳不一致阻断红线。"
            )
        )
        suggestion = "核验通过" if passed else "请确保拟派人员劳动合同覆盖截止时间，并补充在投标主体连续缴纳社保的有效证明。"

        return ComplianceRuleResult(
            rule_id="R11",
            title="本单位人员与社保缴纳核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count},
        )

    @classmethod
    def check_r14(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R14：必备附件齐全性核验。
        核验招标文件强制要求的必备附件（开标一览表、法定代表人身份证明与授权委托书、投标保证金证明或电子保函、承诺函、资质证书附件）是否全部上传；缺失任一必备附件判定为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []

        MANDATORY_ATTACHMENTS = [
            {
                "key": "quotation_sheet",
                "name": "开标一览表",
                "keywords": ["开标一览表", "报价一览表", "投标报价表", "开标一览", "投标一览表", "开标报价表", "投标报价一览表"],
            },
            {
                "key": "legal_auth",
                "name": "法定代表人身份证明与授权委托书",
                "keywords": ["法定代表人身份证明", "授权委托书", "法定代表人授权书", "法人代表授权委托书", "法人代表证明", "法定代表人证明", "法定代表人授权委托书"],
            },
            {
                "key": "bid_bond",
                "name": "投标保证金证明或电子保函",
                "keywords": ["投标保证金", "电子保函", "投标保函", "保证金凭证", "保函", "保证金缴纳", "保证金收据", "银行保函"],
            },
            {
                "key": "commitment_letter",
                "name": "承诺函",
                "keywords": ["承诺函", "投标承诺函", "诚信承诺书", "廉洁承诺书", "中小企业声明函", "投标声明书", "合规承诺函", "无重大违法记录承诺"],
            },
            {
                "key": "qualification_cert",
                "name": "资质证书附件",
                "keywords": ["资质证书", "营业执照", "资质证明", "体系认证", "许可证书", "资格证书", "企业证照", "资质文件"],
            },
        ]

        uploaded_files = workflow.get("files", {})
        if isinstance(uploaded_files, dict):
            file_names = [str(f.get("name", "") or f.get("filename", "") or f.get("title", "")) for f in uploaded_files.values()]
        elif isinstance(uploaded_files, list):
            file_names = [str(f.get("name", "") or f.get("filename", "") or f.get("title", "")) for f in uploaded_files]
        else:
            file_names = []

        company_libs = [item for item in state.library.values() if item.get("company_id") == project.company_id]
        lib_names = [str(item.get("name", "")) for item in company_libs]
        has_lib_qual = any(
            item.get("status") == "confirmed" and (
                item.get("type") in ("qualification", "license", "certificate")
                or any(k in str(item.get("name", "")) for k in ("资质", "执照", "证书", "许可"))
            )
            for item in company_libs
        )

        chapters = [c for c in state.chapters.values() if c.project_id == project.id]
        chapter_titles = [c.title for c in chapters]

        mandatory_dict = workflow.get("mandatory_attachments", {}) or {}
        requirements = workflow.get("requirements", {})

        all_pool = " | ".join(file_names + lib_names + chapter_titles)

        global_check = bool(
            workflow.get("mandatory_attachments_required") is True
            or workflow.get("check_mandatory_attachments") is True
            or getattr(project, "requires_mandatory_attachments", False)
        )

        checked_count = 0
        for item in MANDATORY_ATTACHMENTS:
            key = item["key"]
            name = item["name"]
            keywords = item["keywords"]

            is_required_by_clause = any(
                any(kw in str(r.get("text", "") or "") for kw in keywords)
                or r.get("attachment_type") == key
                or (r.get("is_mandatory_attachment") and key in str(r.get("text", "") or ""))
                for r in requirements.values()
            )
            is_required_by_config = (
                global_check
                or (isinstance(workflow.get("required_attachments"), (list, set)) and key in workflow["required_attachments"])
                or (isinstance(workflow.get("mandatory_attachments"), dict) and key in workflow["mandatory_attachments"])
            )

            if not (is_required_by_clause or is_required_by_config):
                continue

            checked_count += 1

            if mandatory_dict.get(key) is True:
                continue

            matched = any(kw in all_pool for kw in keywords)
            if not matched and key == "qualification_cert":
                # 若企业资料库存在已确认的资质证照，或资质条款已挂接有效企业材料，认定资质证书附件已具备
                if has_lib_qual:
                    matched = True
                else:
                    for r in requirements.values():
                        if any(kw in str(r.get("text", "") or "") for kw in keywords):
                            for eid in (r.get("evidence_ids") or []):
                                ev = state.library.get(eid)
                                if ev and ev.get("company_id") == project.company_id and ev.get("status") == "confirmed":
                                    matched = True
                                    break
                        if matched:
                            break

            if not matched:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R14",
                        code="MANDATORY_ATTACHMENT_MISSING",
                        severity="blocker",
                        message=f"缺失招标文件强制要求的必备附件：【{name}】（未在已上传文件、企业资料库或章节中检测到）",
                        details={"attachment_key": key, "attachment_name": name},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            f"共核验 {checked_count} 项招标文件强制必备附件，全部上传齐全完备。"
            if passed and checked_count > 0
            else (
                "招标文件未声明强制性必备附件清单，自动放行。"
                if passed
                else f"必备附件齐全性核验未通过，缺失 {len(issues)} 项强制附件，构成阻断红线。"
            )
        )
        suggestion = "核验通过" if passed else "请在已上传文件、企业资料库或章节中补齐缺失的必备附件（如开标一览表、法人授权委托书、保函凭证等）。"

        return ComplianceRuleResult(
            rule_id="R14",
            title="必备附件齐全性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "missing_count": len(issues)},
        )

    @classmethod
    def check_r25(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R25：其他公司/旧项目名称与文档残留排查。
        扫描正文文本，排查是否存在复制旧标书遗留的其他公司全称/简称、其他招标人或旧项目名称残留；存在残留时判定为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []

        chapters = [
            c for c in state.chapters.values()
            if c.project_id == project.id and (volume == "all" or c.volume == volume)
        ]

        RESIDUAL_PATTERNS = [
            re.compile(r"【(?:旧项目|历史项目|其他公司|原客户|前任公司|旧标书|旧标残留|复制模板)[^】]*】"),
            re.compile(r"某某(?:公司|科技|银行|医院|集团|项目|系统|分行|支行)"),
            re.compile(r"XXX(?:公司|科技|银行|医院|集团|项目)"),
            re.compile(r"（(?:旧标残留|旧项目残留)）"),
            re.compile(r"\((?:旧标残留|旧项目残留)\)"),
            re.compile(r"(?:原项目名称|旧项目名称|参考上期项目|旧标书残留)[：:\s]*([^\n，。；]+)"),
        ]

        legacy_entities = (
            workflow.get("legacy_entities", [])
            or workflow.get("forbidden_entities", [])
            or workflow.get("legacy_keywords", [])
        )

        for chapter in chapters:
            content = chapter.content or ""
            if not content.strip():
                continue

            for pattern in RESIDUAL_PATTERNS:
                match = pattern.search(content)
                if match:
                    matched_str = match.group(0)
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R25",
                            code="ENTITY_NAME_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"章节《{chapter.title}》正文检测到复制旧标书遗留的旧项目或占位公司名称残留：'{matched_str}'",
                            chapter_id=chapter.id,
                            details={"residual": matched_str, "volume": chapter.volume},
                        )
                    )
                    break

            for entity in legacy_entities:
                if entity and entity in content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R25",
                            code="ENTITY_NAME_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"章节《{chapter.title}》正文检测到指定的其他公司/旧项目名称残留：'{entity}'",
                            chapter_id=chapter.id,
                            details={"residual": entity, "volume": chapter.volume},
                        )
                    )
                    break

        requirements = workflow.get("requirements", {})
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue
            resp = str(req.get("response", "") or "")
            if not resp:
                continue

            for pattern in RESIDUAL_PATTERNS:
                match = pattern.search(resp)
                if match:
                    matched_str = match.group(0)
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R25",
                            code="ENTITY_NAME_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"条款响应文本检测到复制旧标书遗留的其他公司或旧项目名称残留：'{matched_str}'",
                            requirement_id=req_id,
                            details={"residual": matched_str},
                        )
                    )
                    break

            for entity in legacy_entities:
                if entity and entity in resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R25",
                            code="ENTITY_NAME_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"条款响应文本检测到指定的其他公司/旧项目名称残留：'{entity}'",
                            requirement_id=req_id,
                            details={"residual": entity},
                        )
                    )
                    break

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "全册正文与条款响应中未发现其他公司、其他招标人或旧项目名称残留。"
            if passed
            else f"在正文或响应中检测到 {len(issues)} 处复制旧标书遗留的其他公司或旧项目名称残留，存在严重串标或错漏风险。"
        )
        suggestion = "核验通过" if passed else "请彻底清除正文中复制旧标书遗留的'某某公司/旧项目/占位符'等其他实体名称残留。"

        return ComplianceRuleResult(
            rule_id="R25",
            title="其他公司/旧项目名称与文档残留排查",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"residual_count": len(issues)},
        )

    @classmethod
    def check_r31(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R31：真实巡检报告与敏感信息残留排查。
        扫描正文文本，排查是否出现明文身份证号（18位）、银行卡号、数据库明文口令（password=...）、或整段真实客户现场巡检报告特征；违规暴露高敏信息判定为 blocker。
        """
        issues: list[ComplianceRuleIssue] = []

        chapters = [
            c for c in state.chapters.values()
            if c.project_id == project.id and (volume == "all" or c.volume == volume)
        ]

        ID_CARD_PATTERN = re.compile(r"(?<![0-9*])([1-9][0-9]{5}(?:19|20)[0-9]{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12][0-9]|3[01])[0-9]{3}[0-9Xx])(?![0-9*])")
        BANK_CARD_PATTERN = re.compile(r"(?:银行卡号|收款账号|银行账号|对公账户|银行卡|卡号)[：:\s]*([1-9][0-9]{15,18})")
        STANDALONE_BANK_PATTERN = re.compile(r"(?<![0-9a-zA-Z*])(62[0-9]{14,17}|4[0-9]{15}|5[1-5][0-9]{14})(?![0-9a-zA-Z*])")
        PASSWORD_PATTERN = re.compile(r"(?i)\b(?:password|passwd|pwd|db_password|secret_key|root_password)\s*[:=]\s*['\"]?([a-zA-Z0-9@#$%^&*_+~-]{4,})['\"]?")
        REPORT_KEYWORDS = ["现场巡检报告", "机房巡检记录", "设备运行巡检表", "漏洞扫描报告", "内网渗透测试报告", "数据库巡检记录"]

        def scan_text(text: str, location_desc: str, chapter_id: str | None = None, req_id: str | None = None):
            id_matches = ID_CARD_PATTERN.findall(text)
            for m in id_matches:
                if "*" not in m:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R31",
                            code="SENSITIVE_DATA_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"{location_desc}检测到未脱敏的 18 位明文身份证号暴露：'{m[:4]}**********{m[-4:]}'",
                            chapter_id=chapter_id,
                            requirement_id=req_id,
                            details={"type": "id_card", "masked": f"{m[:4]}**********{m[-4:]}"},
                        )
                    )
                    break

            bc_matches = BANK_CARD_PATTERN.findall(text) or STANDALONE_BANK_PATTERN.findall(text)
            for bm in bc_matches:
                if "*" not in bm:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R31",
                            code="SENSITIVE_DATA_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"{location_desc}检测到未脱敏的银行卡号明文暴露：'{bm[:4]}********{bm[-4:]}'",
                            chapter_id=chapter_id,
                            requirement_id=req_id,
                            details={"type": "bank_card", "masked": f"{bm[:4]}********{bm[-4:]}"},
                        )
                    )
                    break

            pwd_matches = PASSWORD_PATTERN.findall(text)
            for pwd in pwd_matches:
                if not any(x in pwd.lower() for x in ("***", "xxx", "待补", "placeholder", "${")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R31",
                            code="SENSITIVE_DATA_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"{location_desc}检测到数据库或系统明文口令暴露：'password=***'",
                            chapter_id=chapter_id,
                            requirement_id=req_id,
                            details={"type": "password"},
                        )
                    )
                    break

            for kw in REPORT_KEYWORDS:
                if kw in text and any(
                    re.search(r"(?:\d{4}年\d{1,2}月|\d{4}[-/]\d{1,2}[-/]\d{1,2})", part)
                    and re.search(r"(?:巡检人员|检测人员|巡检日期|客户名称|设备编号|序列号|温度|现场记录|检测结果|实测|已完成|已发现)", part)
                    or re.search(r"(?:客户名称|项目名称|设备编号|序列号)\s*[：:]\s*\S+", part)
                    and re.search(r"(?:巡检人员|检测人员|实测|检测结果|运行状态|已完成|已发现)", part)
                    for match in re.finditer(re.escape(kw), text)
                    for part in [text[max(0, match.start()-100):match.end()+300]]
                ):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R31",
                            code="SENSITIVE_DATA_RESIDUAL_DETECTED",
                            severity="blocker",
                            message=f"{location_desc}检测到套用真实客户现场巡检报告特征：'{kw}'（PRD §5.8 禁止直接套用真实巡检报告）",
                            chapter_id=chapter_id,
                            requirement_id=req_id,
                            details={"type": "inspection_report", "keyword": kw},
                        )
                    )
                    break

        for chapter in chapters:
            if chapter.content:
                scan_text(chapter.content, f"章节《{chapter.title}》正文", chapter_id=chapter.id)

        requirements = workflow.get("requirements", {})
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue
            resp = str(req.get("response", "") or "")
            if resp:
                scan_text(resp, "条款响应说明中", req_id=req_id)

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "全册正文未检测到身份证号、银行卡号、数据库口令及真实巡检报告高敏信息暴露。"
            if passed
            else f"检测到 {len(issues)} 处明文高敏数据或真实巡检报告暴露，违反信息安全红线，严禁导出正式递交版。"
        )
        suggestion = "核验通过" if passed else "请对正文中的身份证号、银行卡号执行脱敏遮蔽，清除数据库口令，并重构现场巡检方案段落（严禁直接套用客户现成巡检报告）。"

        return ComplianceRuleResult(
            rule_id="R31",
            title="真实巡检报告与敏感信息残留排查",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"sensitive_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r05(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R05：财务指标核验（资产负债率、净利润连续性）。
        核验企业审计报告中资产负债率是否低于招标最高限额要求（如不超过 70%）、近三年净利润是否为正；严重资不抵债或亏损判定为 blocker (FINANCIAL_METRICS_NON_COMPLIANT)。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_financial = bool(
                req.get("category") in ("financial", "finance")
                or any(w in text for w in ("财务", "资产负债率", "净利润", "审计报告", "财务状况", "财务指标", "负债率", "资不抵债", "连续盈利"))
            )
            if not is_financial:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R05",
                        code="FINANCIAL_METRICS_NON_COMPLIANT",
                        severity="blocker",
                        message=f"财务指标与审计报告要求未作响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            # 实质性负偏离
            if dev_type in ("negative", "负偏离"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R05",
                        code="FINANCIAL_METRICS_NON_COMPLIANT",
                        severity="blocker",
                        message=f"财务指标响应存在实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )
                continue

            # 资不抵债或亏损明确标识
            loss_triggers = (
                "资不抵债", "净利润为负", "严重亏损", "连续亏损", "出现亏损", "存在亏损",
                "未连续盈利", "资产负债率超标", "负债率过高", "资产负债率过高", "无法提供审计报告",
                "财务指标不达标", "资产负债率超出", "净利润亏损"
            )
            has_explicit_loss = False
            for trig in loss_triggers:
                if trig in resp:
                    idx = resp.find(trig)
                    prefix = resp[max(0, idx - 6):idx]
                    if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除", "防止")):
                        has_explicit_loss = True
                        break

            if has_explicit_loss:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R05",
                        code="FINANCIAL_METRICS_NON_COMPLIANT",
                        severity="blocker",
                        message=f"企业财务指标不达标（出现亏损、资不抵债或负债率超标）：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 资产负债率上限数值核验
            max_ratio = 70.0
            ratio_limit_match = re.search(r"(?:资产负债率|负债率)(?:不超过|不高于|低于|<=|≤|小于)\s*(\d+(?:\.\d+)?)\s*%", text)
            if ratio_limit_match:
                max_ratio = float(ratio_limit_match.group(1))

            # 从响应与挂接材料提取资产负债率
            bidder_ratio: float | None = None
            ratio_match = re.search(r"(?:资产负债率|负债率)(?:为|达到|约|约为|是|：|:)?\s*(\d+(?:\.\d+)?)\s*%", resp)
            if ratio_match:
                bidder_ratio = float(ratio_match.group(1))
            else:
                for ev_id in req.get("evidence_ids", []):
                    ev = state.library.get(ev_id)
                    if ev:
                        ev_name = ev.get("name", "") if isinstance(ev, dict) else getattr(ev, "name", "")
                        ev_content = ev.get("content", "") if isinstance(ev, dict) else getattr(ev, "content", "")
                        ev_text = f"{ev_name} {ev_content}"
                        ev_ratio = re.search(r"(?:资产负债率|负债率)(?:为|达到|约|约为|是|：|:)?\s*(\d+(?:\.\d+)?)\s*%", ev_text)
                        if ev_ratio:
                            bidder_ratio = float(ev_ratio.group(1))
                            break

            if bidder_ratio is not None and bidder_ratio > max_ratio:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R05",
                        code="FINANCIAL_METRICS_NON_COMPLIANT",
                        severity="blocker",
                        message=f"企业资产负债率（{bidder_ratio}%）超出招标文件最高限额要求（{max_ratio}%）：{text[:50]}",
                        requirement_id=req_id,
                        details={"bidder_ratio": bidder_ratio, "max_ratio": max_ratio},
                    )
                )
                continue

            # 近三年净利润核验
            profit_req = any(w in text for w in ("近三年净利润", "近3年净利润", "净利润连续", "净利润为正", "连续盈利", "无亏损"))
            if profit_req:
                combined_text = resp
                for ev_id in req.get("evidence_ids", []):
                    ev = state.library.get(ev_id)
                    if ev:
                        ev_name = ev.get("name", "") if isinstance(ev, dict) else getattr(ev, "name", "")
                        ev_content = ev.get("content", "") if isinstance(ev, dict) else getattr(ev, "content", "")
                        combined_text += f" {ev_name} {ev_content}"
                if any(k in combined_text for k in ("净利润为负", "年度亏损", "出现亏损")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R05",
                            code="FINANCIAL_METRICS_NON_COMPLIANT",
                            severity="blocker",
                            message=f"近三年净利润存在负值或年度亏损，不满足连续盈利要求：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text},
                        )
                    )

        # 扫描正文文本（商务分册）是否存在资不抵债或财务亏损违规描述
        chapters = [ch for ch in state.chapters.values() if ch.project_id == project.id]
        if volume != "all":
            chapters = [ch for ch in chapters if ch.volume == volume]
        for ch in chapters:
            if not ch.content:
                continue
            if "严重资不抵债" in ch.content or "企业发生重大连续亏损" in ch.content:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R05",
                        code="FINANCIAL_METRICS_NON_COMPLIANT",
                        severity="blocker",
                        message=f"章节《{ch.title}》正文包含严重资不抵债或重大连续亏损描述，违反财务合格底线",
                        chapter_id=ch.id,
                        details={"chapter_title": ch.title},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "财务指标核验通过，资产负债率与近三年净利润指标均满足招标文件合规要求。"
            if passed
            else f"检测到 {len(issues)} 处财务指标不合规项（资产负债率超标、净利润亏损或承诺缺失），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请核对审计报告中资产负债率是否低于招标限额（如70%），确保近三年净利润持续为正，并补充合法合规的财务审计报告。"

        return ComplianceRuleResult(
            rule_id="R05",
            title="财务指标核验（资产负债率、净利润连续性）",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "financial_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r06(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        """
        R06：业绩案例核验（合同金额、类似项目与签字盖章页）。
        核验提供的业绩案例合同金额是否达到招标门槛金额、签订时间是否在有效年限内（如近3年）、是否附带双方签字盖章页及验收证明；业绩金额不足或缺少盖章页判定为 blocker (PERFORMANCE_CASE_INSUFFICIENT)。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        today = (
            datetime.fromtimestamp(now_ts, SHANGHAI).date()
            if now_ts
            else datetime.now(SHANGHAI).date()
        )
        current_year = today.year

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_perf = bool(
                req.get("category") in ("performance", "case")
                or any(w in text for w in ("业绩", "同类项目", "类似项目", "案例", "合同业绩", "实施案例", "成功案例"))
            )
            if not is_perf:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R06",
                        code="PERFORMANCE_CASE_INSUFFICIENT",
                        severity="blocker",
                        message=f"业绩案例条款未填写响应说明与案例承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            if dev_type in ("negative", "负偏离"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R06",
                        code="PERFORMANCE_CASE_INSUFFICIENT",
                        severity="blocker",
                        message=f"业绩案例响应存在实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )
                continue

            # 明显声明业绩不足或缺失
            missing_perf_triggers = (
                "无类似业绩", "无同类业绩", "无类似项目", "无业绩案例", "无法提供合同",
                "业绩不足", "业绩金额不足", "未达门槛金额", "缺少盖章页", "未盖章",
                "缺少签字盖章", "无验收证明", "缺失验收证明", "合同超出3年", "非近3年业绩",
                "无法提供验收报告", "缺少双方盖章"
            )
            has_explicit_perf_issue = False
            for trig in missing_perf_triggers:
                if trig in resp:
                    idx = resp.find(trig)
                    prefix = resp[max(0, idx - 6):idx]
                    if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除", "防止")):
                        has_explicit_perf_issue = True
                        break

            if has_explicit_perf_issue:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R06",
                        code="PERFORMANCE_CASE_INSUFFICIENT",
                        severity="blocker",
                        message=f"业绩案例不满足招标要求（缺少盖章/金额不足/无验收证明）：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 合同金额门槛提取与核验
            threshold_amount: float | None = None
            th_m = re.search(r"(?:合同金额|单项合同|金额)(?:不少于|不低于|达到|大于等于|≥|>=)\s*(\d+(?:\.\d+)?)\s*(?:万元|万)", text)
            if not th_m:
                th_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:万元|万)(?:以上|及以上)", text)
            if th_m:
                threshold_amount = float(th_m.group(1))

            # 从响应及挂接材料提取业绩案例金额
            case_amount: float | None = None
            resp_amt_m = re.search(r"(?:合同金额|业绩金额|金额)(?:为|达到|：|:)?\s*(\d+(?:\.\d+)?)\s*(?:万元|万)", resp)
            if resp_amt_m:
                case_amount = float(resp_amt_m.group(1))

            evidence_ids = req.get("evidence_ids") or []
            ev_texts = []
            for ev_id in evidence_ids:
                ev = state.library.get(ev_id)
                if ev:
                    ev_name = ev.get("name", "") if isinstance(ev, dict) else getattr(ev, "name", "")
                    ev_content = ev.get("content", "") if isinstance(ev, dict) else getattr(ev, "content", "")
                    ev_texts.append(f"{ev_name} {ev_content}")
                    if case_amount is None:
                        ev_amt_m = re.search(r"(?:合同金额|业绩金额|金额)(?:为|达到|：|:)?\s*(\d+(?:\.\d+)?)\s*(?:万元|万)", f"{ev_name} {ev_content}")
                        if ev_amt_m:
                            case_amount = float(ev_amt_m.group(1))

            all_perf_text = resp + " " + " ".join(ev_texts)

            if threshold_amount is not None and case_amount is not None:
                if case_amount < threshold_amount:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R06",
                            code="PERFORMANCE_CASE_INSUFFICIENT",
                            severity="blocker",
                            message=f"业绩案例合同金额（{case_amount}万元）未达到招标文件门槛要求（{threshold_amount}万元）：{text[:50]}",
                            requirement_id=req_id,
                            details={"case_amount": case_amount, "threshold_amount": threshold_amount},
                        )
                    )
                    continue

            # 签字盖章页与验收证明核验
            needs_stamp = any(w in text for w in ("签字盖章", "双方盖章", "盖章页", "合同关键页"))
            needs_acceptance = any(w in text for w in ("验收证明", "验收报告", "竣工证明", "用户证明", "验收合格"))
            
            if needs_stamp:
                if any(w in all_perf_text for w in ("缺少盖章页", "未盖章", "无公章", "无签字盖章", "缺盖章")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R06",
                            code="PERFORMANCE_CASE_INSUFFICIENT",
                            severity="blocker",
                            message=f"业绩案例缺少双方签字盖章页证明材料：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text},
                        )
                    )
                    continue
            
            if needs_acceptance:
                if any(w in all_perf_text for w in ("缺少验收证明", "无验收证明", "未附验收报告", "无验收报告", "缺失验收证明")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R06",
                            code="PERFORMANCE_CASE_INSUFFICIENT",
                            severity="blocker",
                            message=f"业绩案例缺少项目验收证明或竣工验收报告：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text},
                        )
                    )
                    continue

            # 近三年签订时间有效性核验
            needs_three_years = any(w in text for w in ("近三年", "近3年", "三年内", "3年内"))
            if needs_three_years:
                if any(w in all_perf_text for w in ("超过3年", "非近3年", "超出三年", "合同已超期", "签订时间早于近3年")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R06",
                            code="PERFORMANCE_CASE_INSUFFICIENT",
                            severity="blocker",
                            message=f"业绩案例合同签订时间超出近三年有效期限：{text[:50]}",
                            requirement_id=req_id,
                            details={"text": text},
                        )
                    )
                    continue
                year_matches = re.findall(r"(\b20[12][0-9]\b)年?合同", all_perf_text)
                for ym in year_matches:
                    y = int(ym)
                    if current_year - y > 3:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R06",
                                code="PERFORMANCE_CASE_INSUFFICIENT",
                                severity="blocker",
                                message=f"业绩案例合同年份（{y}年）超出近三年有效期限（{current_year-3}至{current_year}年）：{text[:50]}",
                                requirement_id=req_id,
                                details={"contract_year": y, "current_year": current_year},
                            )
                        )
                        break

            needs_contract_evidence = any(w in text for w in ("提供合同", "附合同", "合同扫描件", "业绩证明材料"))
            if needs_contract_evidence and not evidence_ids and not any(w in resp for w in ("已提供", "已上传", "见附件", "附合同")):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R06",
                        code="PERFORMANCE_CASE_INSUFFICIENT",
                        severity="blocker",
                        message=f"业绩案例条款要求上传合同证明材料，但未挂接有效材料：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "业绩案例核验通过，业绩合同金额、签约年限、签字盖章页与验收证明均符合要求。"
            if passed
            else f"检测到 {len(issues)} 处业绩案例不合规项（金额不足、缺少盖章页/验收证明或超出年限），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请补充符合招标文件门槛金额（如500万以上）、近三年内签署且具备完整双方签字盖章页与验收证明的有效业绩案例材料。"

        return ComplianceRuleResult(
            rule_id="R06",
            title="业绩案例核验（合同金额、类似项目与签字盖章页）",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "performance_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r08(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R08：交付周期与进度计划偏离核验。
        招标明确要求交付天数上限（如 60 日历天），投标响应承诺交付周期若超过招标上限，判定为负偏离重大违规 blocker (DELIVERY_TIMELINE_NEGATIVE_DEVIATION)。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_delivery = any(
                w in text for w in ("交付周期", "交付天数", "交货期", "交付时限", "完工时限", "实施周期", "工期要求", "日历天", "进度计划", "交付时间")
            )
            if not is_delivery:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R08",
                        code="DELIVERY_TIMELINE_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"交付周期与进度计划未填写明确响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            if dev_type in ("negative", "负偏离"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R08",
                        code="DELIVERY_TIMELINE_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"交付周期与进度计划响应存在实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )
                continue

            deviation_triggers = (
                "超出交付周期", "无法按期完成", "交期超出", "延迟交付", "延长工期",
                "超出招标上限", "无法在要求时限内", "超期", "负偏离", "工期无法满足", "延长交付天数"
            )
            has_explicit_dev = False
            for trig in deviation_triggers:
                if trig in resp:
                    idx = resp.find(trig)
                    prefix = resp[max(0, idx - 6):idx]
                    if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除", "防止")):
                        has_explicit_dev = True
                        break

            if has_explicit_dev:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R08",
                        code="DELIVERY_TIMELINE_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"交付周期响应劣于招标文件上限要求，构成实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 提取招标上限天数与投标承诺天数
            req_days: int | None = None
            m_req = re.search(r"(?:交付周期|交货期|工期)?(?:不超过|不高于|低于|<=|≤|内)?\s*(\d+)\s*(?:个?日历天|天|日)(?:内完成|交付|完工)?", text)
            if not m_req:
                m_req = re.search(r"(\d+)\s*(?:个?日历天|天|日)内", text)
            if m_req:
                req_days = int(m_req.group(1))

            prom_days: int | None = None
            m_prom = re.search(r"(?:承诺|交付周期|工期|交货期|需|需要|用时|时间为)\s*(\d+)\s*(?:个?日历天|天|日)", resp)
            if not m_prom:
                m_prom = re.search(r"(\d+)\s*(?:个?日历天|天|日)内完成", resp)
            if not m_prom:
                m_prom = re.search(r"(\d+)\s*(?:个?日历天|天|日)", resp)
            if m_prom:
                prom_days = int(m_prom.group(1))

            if req_days is not None and prom_days is not None:
                if prom_days > req_days:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R08",
                            code="DELIVERY_TIMELINE_NEGATIVE_DEVIATION",
                            severity="blocker",
                            message=f"投标承诺交付周期（{prom_days}日历天）超出招标文件规定的最高限额（{req_days}日历天），构成负偏离重大违规：{text[:50]}",
                            requirement_id=req_id,
                            details={"prom_days": prom_days, "req_days": req_days},
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "交付周期与进度计划核验通过，承诺交付工期与各节点完全满足招标文件上限要求。"
            if passed
            else f"检测到 {len(issues)} 处交付周期负偏离缺陷（承诺天数超出招标上限或无明确承诺），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请修正投标响应与进度计划，确保承诺交付天数不超过招标文件限定的上限（如60日历天）。"

        return ComplianceRuleResult(
            rule_id="R08",
            title="交付周期与进度计划偏离核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "delivery_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r12(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R12：服务响应 SLA 与质保期偏离核验。
        招标要求质保期最低年限（如 3 年）及现场到达响应时间（如 2 小时），响应若低于质保期要求或超出到达响应时间，判定为 blocker (SLA_WARRANTY_NEGATIVE_DEVIATION)。
        """
        issues: list[ComplianceRuleIssue] = []
        requirements = workflow.get("requirements", {})
        checked_count = 0

        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue

            text = str(req.get("text", "") or "")
            is_sla_warranty = any(
                w in text for w in ("质保期", "维保期", "保修期", "免费质保", "免费维保", "响应时间", "到达现场", "现场响应", "赶赴现场", "SLA")
            )
            if not is_sla_warranty:
                continue

            checked_count += 1
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            dev_type = str(req.get("deviation_type", "")).lower()

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R12",
                        code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"服务响应 SLA 与质保期未填写明确响应承诺：{text[:50]}",
                        requirement_id=req_id,
                        details={"text": text},
                    )
                )
                continue

            if dev_type in ("negative", "负偏离"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R12",
                        code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"服务响应 SLA 或质保期承诺存在实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp, "deviation_type": "negative"},
                    )
                )
                continue

            dev_triggers = (
                "低于质保期", "缩短质保期", "少于招标文件要求", "不提供免费质保",
                "超出到达响应时间", "响应超时", "无法在要求时间内到达", "无法在2小时内到达",
                "响应时间负偏离", "超出到达时限", "负偏离", "延长现场到达时间"
            )
            has_explicit_dev = False
            for trig in dev_triggers:
                if trig in resp:
                    idx = resp.find(trig)
                    prefix = resp[max(0, idx - 6):idx]
                    if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除", "防止")):
                        has_explicit_dev = True
                        break

            if has_explicit_dev:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R12",
                        code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"服务响应 SLA 或质保期劣于招标文件最低基线，构成实质性负偏离：{text[:50]}",
                        requirement_id=req_id,
                        details={"response": resp},
                    )
                )
                continue

            # 1. 质保期年限对比核验
            is_warranty = any(w in text for w in ("质保期", "维保期", "保修期", "免费质保", "免费维保"))
            if is_warranty:
                req_years: int | None = None
                m_w_req = re.search(r"(?:不少于|不低于|提供|至少|>=|≥)?\s*(\d+)\s*年(?:免费)?(?:质保|维保|保修)", text)
                if m_w_req:
                    req_years = int(m_w_req.group(1))

                prom_years: int | None = None
                m_w_prom = re.search(r"(?:提供|承诺|质保期为|质保期|维保期|免费质保)?\s*(\d+)\s*年(?:免费)?(?:质保|维保|保修)", resp)
                if m_w_prom:
                    prom_years = int(m_w_prom.group(1))

                if req_years is not None and prom_years is not None:
                    if prom_years < req_years:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R12",
                                code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                                severity="blocker",
                                message=f"承诺质保期（{prom_years}年）低于招标文件最低要求（{req_years}年）：{text[:50]}",
                                requirement_id=req_id,
                                details={"prom_years": prom_years, "req_years": req_years},
                            )
                        )
                        continue

            # 2. 现场到达响应时间对比核验
            is_arrival = any(w in text for w in ("到达现场", "现场响应", "现场到达", "赶赴现场"))
            if is_arrival:
                req_hours: float | None = None
                m_h_req = re.search(r"(?:不超过|内|<=|≤)?\s*(\d+(?:\.\d+)?)\s*小时(?:内)?(?:到达现场|到达|赶赴现场)", text)
                if not m_h_req:
                    m_h_req = re.search(r"(\d+(?:\.\d+)?)\s*小时内到达", text)
                if m_h_req:
                    req_hours = float(m_h_req.group(1))

                prom_hours: float | None = None
                m_h_prom = re.search(r"(?:承诺|需|将在)?\s*(\d+(?:\.\d+)?)\s*小时(?:内)?(?:到达现场|到达|赶赴现场)", resp)
                if not m_h_prom:
                    m_h_prom = re.search(r"(\d+(?:\.\d+)?)\s*小时内到达", resp)
                if m_h_prom:
                    prom_hours = float(m_h_prom.group(1))

                if req_hours is not None and prom_hours is not None:
                    if prom_hours > req_hours:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R12",
                                code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                                severity="blocker",
                                message=f"承诺现场到达响应时间（{prom_hours}小时）超出招标文件限定时限（{req_hours}小时）：{text[:50]}",
                                requirement_id=req_id,
                                details={"prom_hours": prom_hours, "req_hours": req_hours},
                            )
                        )
                        continue

        # 检查 workflow['sla'] 指标负偏离
        sla = workflow.get("sla") or {}
        sla_values = sla.get("values") or {}
        if isinstance(sla_values, dict):
            for k, item in sla_values.items():
                if not isinstance(item, dict):
                    continue
                dev = str(item.get("deviation") or "").lower()
                name = item.get("name") or k
                if dev in ("negative", "负偏离"):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R12",
                            code="SLA_WARRANTY_NEGATIVE_DEVIATION",
                            severity="blocker",
                            message=f"SLA 核心服务指标【{name}】标记为实质性负偏离",
                            details={"variable_key": k, "deviation": dev},
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "服务响应 SLA 与质保期核验通过，质保年限与现场到达响应时间均符合或优于招标文件要求。"
            if passed
            else f"检测到 {len(issues)} 处质保期或 SLA 服务响应负偏离缺陷，阻断正式递交导出。"
        )
        suggestion = "核验通过" if passed else "请修正质保承诺（不少于招标年限）并缩短现场到达响应时间（不超过限定时限）。"

        return ComplianceRuleResult(
            rule_id="R12",
            title="服务响应 SLA 与质保期偏离核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "sla_warranty_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r20(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R20：报价雷同排查（分项报价比例与异常一致性排查）。
        排查分项报价清单是否存在异常数字规律、或明显复制其他投标主体的报价结构，排查违规串通投标风险；识别重大异常判定为 blocker (BID_PRICE_COLLUSION_RISK_DETECTED)。
        """
        issues: list[ComplianceRuleIssue] = []
        checked_count = 0

        # 1. 扫描正文文本（重点在商务分册 business 与报价相关章节）
        chapters = [ch for ch in state.chapters.values() if ch.project_id == project.id]
        if volume != "all":
            chapters = [ch for ch in chapters if ch.volume == volume]

        collusion_patterns = [
            "分项报价比例异常一致",
            "报价雷同",
            "复制其他投标主体报价",
            "复制其他投标人报价",
            "串通投标风险",
            "串标嫌疑",
            "存在串标",
            "分项报价呈固定比例成倍递增",
            "分项报价比例完全一致",
            "与其他投标人报价规律异常一致",
            "报价结构完全雷同",
            "多份投标文件分项报价比例相同",
            "报价规律高度一致",
        ]

        for ch in chapters:
            if not ch.content:
                continue
            checked_count += 1
            for pat in collusion_patterns:
                if pat in ch.content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R20",
                            code="BID_PRICE_COLLUSION_RISK_DETECTED",
                            severity="blocker",
                            message=f"章节《{ch.title}》正文排查到报价雷同或串通投标风险特征：'{pat}'（违反招投标反串标合规红线）",
                            chapter_id=ch.id,
                            details={"chapter_title": ch.title, "pattern": pat},
                        )
                    )
                    break

        # 2. 扫描条款响应
        requirements = workflow.get("requirements", {})
        for req_id, req in requirements.items():
            if volume != "all" and req.get("volume") != volume:
                continue
            resp = str(req.get("response", "") or req.get("confirmed_response", "") or "").strip()
            if not resp:
                continue
            checked_count += 1
            for pat in collusion_patterns:
                if pat in resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R20",
                            code="BID_PRICE_COLLUSION_RISK_DETECTED",
                            severity="blocker",
                            message=f"条款响应中排查到报价雷同或串通投标风险特征：'{pat}'",
                            requirement_id=req_id,
                            details={"pattern": pat},
                        )
                    )
                    break

        # 3. 排查结构化报价数据 workflow.get("quotation") / workflow.get("pricing")
        quotation = workflow.get("quotation") or workflow.get("pricing") or {}
        if isinstance(quotation, dict):
            checked_count += 1
            if (
                quotation.get("collusion_risk") is True
                or quotation.get("identical_breakdown_ratio") is True
                or quotation.get("is_collusive") is True
                or quotation.get("abnormal_consistency") is True
            ):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R20",
                        code="BID_PRICE_COLLUSION_RISK_DETECTED",
                        severity="blocker",
                        message="报价清单数据分析检测到分项报价比例异常一致，存在串通投标雷同风险",
                        details={"quotation": quotation},
                    )
                )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "报价清单排查通过，未检测到分项报价比例异常一致、规律性雷同或串通投标风险。"
            if passed
            else f"排查到 {len(issues)} 处报价雷同或串标高危特征，违反招投标公平竞争红线，阻断正式递交导出。"
        )
        suggestion = "排查通过" if passed else "请核查分项报价测算明细，消除与其他投标主体分项比例异常一致或报价雷同嫌疑，确保报价独立编制。"

        return ComplianceRuleResult(
            rule_id="R20",
            title="报价雷同排查（分项报价比例与异常一致性排查）",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "collusion_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r13(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R13：团队人员配置核验（项目经理执业资格、持证人数门槛）。
        核验拟派项目经理是否具备招标文件要求的执业证书（如一级建造师、PMP等）、
        社保证明连续性及团队专业技术人员配置门槛；项目经理资质缺失或证书不满足判定为 blocker (TEAM_PROJECT_MANAGER_QUALIFICATION_MISSING)。
        团队人员数量不足或未达门槛判定为 blocker (TEAM_STAFFING_THRESHOLD_UNMET)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        pm_keywords = ("项目经理", "项目负责人", "建造师", "PMP", "总监", "技术负责人")
        staffing_keywords = ("人员配置", "团队配置", "持证人数", "专业技术人员", "技术人员配备", "团队人员")

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            is_pm_clause = any(k in text for k in pm_keywords)
            is_staffing_clause = any(k in text for k in staffing_keywords)

            if not (is_pm_clause or is_staffing_clause):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R13",
                        code="TEAM_PROJECT_MANAGER_QUALIFICATION_MISSING",
                        severity="blocker",
                        message=f"拟派团队人员/项目经理资质条款未填写响应内容：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                if is_critical_requirement(req) or is_pm_clause:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R13",
                            code="TEAM_PROJECT_MANAGER_QUALIFICATION_MISSING",
                            severity="blocker",
                            message=f"招标文件要求的项目经理执业资格/团队配置条款被忽略或未响应：{text[:50]}",
                            requirement_id=req_id,
                        )
                    )
                continue

            negative_pm_triggers = (
                "无证书", "不具备执业资格", "执业资格缺失", "未取得建造师", "未取得一级建造师",
                "未取得二级建造师", "未取得PMP", "未取得注册执业证书", "暂未取得", "暂无证书", "证书正在考取",
                "证书过期", "无法提供建造师", "无法提供PMP", "社保未缴纳", "社保证明缺失",
                "社保断缴", "社保不连续", "无法提供社保证明", "社保缺失", "暂无项目经理"
            )
            found_neg = False
            for neg in negative_pm_triggers:
                if neg in resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R13",
                            code="TEAM_PROJECT_MANAGER_QUALIFICATION_MISSING",
                            severity="blocker",
                            message=f"拟派项目经理资质或社保响应存在实质性缺陷（{neg}）：{text[:50]}",
                            requirement_id=req_id,
                            details={"response": resp, "negative_trigger": neg},
                        )
                    )
                    found_neg = True
                    break

            if found_neg:
                continue

            need_cert = any(c in text for c in ("执业资格", "注册证书", "建造师", "PMP", "证书扫描件", "社保证明"))
            if need_cert:
                evidence_ids = req.get("evidence_ids", [])
                has_valid_cert = False
                for eid in evidence_ids:
                    ev = state.library.get(eid)
                    if ev and ev.get("company_id") == project.company_id and ev.get("status") == "confirmed":
                        ev_name = ev.get("name", "")
                        ev_type = ev.get("type", "")
                        if (
                            ev_type in ("certificate", "personnel", "qualification", "evidence")
                            or any(k in ev_name for k in ("建造师", "PMP", "证书", "执业", "资格", "社保", "人员"))
                        ):
                            has_valid_cert = True
                            break

                if not has_valid_cert:
                    cid = req.get("chapter_id")
                    chap = state.chapters.get(cid) if cid else None
                    if chap and any(k in chap.content for k in ("[证", "证书编号", "建造师", "PMP", "执业资格")):
                        has_valid_cert = True

                if not has_valid_cert and ("必须" in text or "★" in text or "证明" in text or "提供" in text):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R13",
                            code="TEAM_PROJECT_MANAGER_QUALIFICATION_MISSING",
                            severity="blocker",
                            message=f"拟派项目经理执业资格证书或社保证明材料缺失，未挂接有效资质凭据：{text[:50]}",
                            requirement_id=req_id,
                        )
                    )
                    continue

            if is_staffing_clause:
                m_req_cnt = re.search(r"(?:不少于|至少|必须达到)\s*(\d+)\s*(?:人|名|位)", text)
                m_resp_cnt = re.search(r"(?:配备|配置|派驻|投入|具有|拥有|共有)\s*(\d+)\s*(?:人|名|位)", resp)
                if m_req_cnt and m_resp_cnt:
                    req_cnt = int(m_req_cnt.group(1))
                    resp_cnt = int(m_resp_cnt.group(1))
                    if resp_cnt < req_cnt:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R13",
                                code="TEAM_STAFFING_THRESHOLD_UNMET",
                                severity="blocker",
                                message=f"拟派团队技术人员数量（{resp_cnt}人）低于招标文件要求的最低门槛（{req_cnt}人）：{text[:50]}",
                                requirement_id=req_id,
                                details={"resp_count": resp_cnt, "req_count": req_cnt},
                            )
                        )
                elif any(w in resp for w in ("人数不足", "无法达到人数", "人员暂缺", "无法满足配备人数")):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R13",
                            code="TEAM_STAFFING_THRESHOLD_UNMET",
                            severity="blocker",
                            message=f"拟派团队人员数量响应表明无法满足招标文件人员配置门槛：{text[:50]}",
                            requirement_id=req_id,
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "团队人员配置核验通过，拟派项目经理执业资格、注册证书、社保证明及团队专业人员配置门槛完全合规。"
            if passed
            else f"排查到 {len(issues)} 处团队人员配置缺陷（项目经理资质不符或团队人数未达标），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请核验并补全拟派项目经理注册证书、执业资格与连续社保证明，确保团队人员数量满足招标文件强制门槛。"

        return ComplianceRuleResult(
            rule_id="R13",
            title="团队人员配置核验（项目经理执业资格、持证人数门槛）",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "personnel_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r16(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R16：投标保证金与保函有效性核验。
        核验投标保证金金额是否满足招标文件金额或比例要求、保函有效期是否覆盖投标有效期、
        出账单位是否与投标主体完全一致；保证金不足或开具单位不一致判定为 blocker (BID_SECURITY_DEPOSIT_NON_COMPLIANT)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        deposit_keywords = ("保证金", "投标保证金", "投标保函", "保函", "投标担保")

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if not any(k in text for k in deposit_keywords):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R16",
                        code="BID_SECURITY_DEPOSIT_NON_COMPLIANT",
                        severity="blocker",
                        message=f"投标保证金/保函条款未填写响应内容：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R16",
                        code="BID_SECURITY_DEPOSIT_NON_COMPLIANT",
                        severity="blocker",
                        message=f"招标文件强制要求的投标保证金/保函条款被忽略：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            deposit_triggers = {
                "出账单位不符": "投标保证金出账单位与投标主体不一致，严禁第三方代缴代开",
                "第三方代缴": "投标保证金出账单位与投标主体不一致，严禁第三方代缴代开",
                "其他单位代开": "投标保证金由非本投标主体出账或开立，违反法定要求",
                "非本单位账户": "投标保证金出账账户与投标主体账户不一致",
                "金额不足": "投标保证金缴纳金额低于招标文件要求金额",
                "未足额缴纳": "投标保证金未足额缴纳，存在保证金差额风险",
                "保证金差额": "投标保证金未足额缴纳，存在保证金差额风险",
                "保函提前到期": "投标保函有效期短于招标文件要求的投标有效期",
                "有效期不足": "投标保函有效期未完全覆盖投标有效期",
                "不可撤销保函缺失": "缺少不可撤销见索即付银行保函或担保文件",
                "未缴纳": "未按招标文件规定缴纳投标保证金或提供有效保函",
                "免交保证金申请被拒": "投标保证金未缴纳且免交依据不成立",
            }
            has_trigger = False
            for trig, trig_msg in deposit_triggers.items():
                if trig in resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R16",
                            code="BID_SECURITY_DEPOSIT_NON_COMPLIANT",
                            severity="blocker",
                            message=f"{trig_msg}：{text[:50]}",
                            requirement_id=req_id,
                            details={"response": resp, "trigger": trig},
                        )
                    )
                    has_trigger = True
                    break

            if has_trigger:
                continue

            def extract_amount(s: str) -> float | None:
                m_wan = re.search(r"(\d+(?:\.\d+)?)\s*万(?:元|RMB|人民币)?", s)
                if m_wan:
                    return float(m_wan.group(1)) * 10000.0
                m_yuan = re.search(r"(\d{4,10}(?:\.\d+)?)\s*(?:元|RMB|人民币)", s)
                if m_yuan:
                    return float(m_yuan.group(1))
                return None

            req_amt = extract_amount(text)
            resp_amt = extract_amount(resp)
            if req_amt is not None and resp_amt is not None:
                if resp_amt < req_amt:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R16",
                            code="BID_SECURITY_DEPOSIT_NON_COMPLIANT",
                            severity="blocker",
                            message=f"投标保证金响应缴纳金额（{resp_amt:.0f}元）低于招标文件要求金额（{req_amt:.0f}元）：{text[:50]}",
                            requirement_id=req_id,
                            details={"resp_amount": resp_amt, "req_amount": req_amt},
                        )
                    )
                    continue

            need_voucher = any(v in text for v in ("凭证", "保函", "回单", "汇款单", "电汇凭证", "收据"))
            if need_voucher:
                evidence_ids = req.get("evidence_ids", [])
                has_voucher = False
                for eid in evidence_ids:
                    ev = state.library.get(eid)
                    if ev and ev.get("status") == "confirmed":
                        ev_name = ev.get("name", "")
                        if any(v in ev_name for v in ("保函", "保证金", "凭证", "回单", "汇款", "收据")):
                            has_voucher = True
                            break

                cid = req.get("chapter_id")
                chap = state.chapters.get(cid) if cid else None
                if chap and any(v in chap.content for v in ("保函", "保证金", "电汇凭据", "转账回单", "[证")):
                    has_voucher = True

                if not has_voucher and ("必须" in text or "★" in text or "原件" in text):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R16",
                            code="BID_SECURITY_DEPOSIT_NON_COMPLIANT",
                            severity="blocker",
                            message=f"投标保证金条款缺少缴纳转账凭单或银行保函证明附件：{text[:50]}",
                            requirement_id=req_id,
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "投标保证金与保函有效性核验通过，保证金金额足额、出账主体一致且保函在有效期内。"
            if passed
            else f"排查到 {len(issues)} 处投标保证金合规缺陷（金额不足、出账单位不一致或保函有效期缺陷），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请核查投标保证金银行回单或保函原件，确保出账主体为投标主体自身、金额足额且有效期覆盖投标有效期。"

        return ComplianceRuleResult(
            rule_id="R16",
            title="投标保证金与保函有效性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "deposit_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r18(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R18：联合体投标协议与资质认定核验。
        若声明联合体投标，核验是否签署正式有效的联合体协议书、牵头人授权及各成员资质分工；
        非联合体投标放行；若联合体协议缺失或资质不符判定为 blocker (CONSORTIUM_AGREEMENT_INVALID)。
        """
        issues: list[ComplianceRuleIssue] = []

        partners = state.project_partners.get(project.id, [])
        facts = workflow.get("facts", {})
        is_consortium_declared = False

        for fact in facts.values():
            key = fact.get("key", "")
            val = fact.get("value", "")
            if any(k in key for k in ("联合体", "是否联合体", "投标形式")):
                if any(v in val for v in ("是", "联合体", "联合体投标", "由联合体")):
                    is_consortium_declared = True
                elif any(v in val for v in ("否", "非联合体", "独立投标", "单独投标")):
                    is_consortium_declared = False
                    break

        if partners:
            is_consortium_declared = True

        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            if "联合体" in text or "联合体" in resp:
                if any(v in resp for v in ("非联合体", "独立投标", "单独投标", "不采用联合体", "不以联合体", "独立投标人")):
                    continue
                if any(k in resp for k in ("联合体", "成员", "牵头", "协议", "分工")):
                    is_consortium_declared = True

        if not is_consortium_declared:
            return ComplianceRuleResult(
                rule_id="R18",
                title="联合体投标协议与资质认定核验",
                severity="info",
                passed=True,
                finding_summary="本项目为独立投标人投标，不适用联合体投标协议与资质分工核验。",
                suggestion="核验通过（非联合体投标放行）",
                issues=[],
                details={"is_consortium": False},
            )

        for idx, partner in enumerate(partners, start=1):
            p_name = partner.get("partner_name") or f"联合体成员{idx}"
            agree_id = partner.get("agreement_attachment_id") or partner.get("agreement_id")
            if not agree_id or not str(agree_id).strip():
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R18",
                        code="CONSORTIUM_AGREEMENT_INVALID",
                        severity="blocker",
                        message=f"联合体成员「{p_name}」缺少正式有效的联合体投标协议书签署附件",
                        details={"partner_index": idx, "partner_name": p_name},
                    )
                )

        has_lead = any(
            partner.get("is_lead") is True or partner.get("role") in ("lead", "牵头人", "牵头方")
            for partner in partners
        )
        if partners and not has_lead:
            issues.append(
                ComplianceRuleIssue(
                    id=new_id("issue"),
                    rule_id="R18",
                    code="CONSORTIUM_AGREEMENT_INVALID",
                    severity="blocker",
                    message="联合体投标各成员未明确牵头人地位或缺少牵头方书面授权证明",
                    details={"partners_count": len(partners)},
                )
            )

        invalid_triggers = (
            "协议缺失", "缺少联合体协议", "尚未正式签署", "未签署完毕", "未签署协议", "未盖章",
            "资质不足", "资质不全", "分工未定", "牵头人未授权", "牵头人不明确", "更换联合体成员", "分包变更"
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            if "联合体" not in text and "联合体" not in resp:
                continue

            for trig in invalid_triggers:
                if trig in resp:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R18",
                            code="CONSORTIUM_AGREEMENT_INVALID",
                            severity="blocker",
                            message=f"联合体协议响应存在重大合规缺陷（{trig}）：{text[:50]}",
                            requirement_id=req.get("id"),
                            details={"response": resp, "trigger": trig},
                        )
                    )
                    break

            # 若声称联合体但未挂接联合体协议材料，且无 partners
            if not partners and not any(trig in resp for trig in invalid_triggers):
                evidence_ids = req.get("evidence_ids", [])
                has_agreement = any(
                    any(k in state.library.get(eid, {}).get("name", "") for k in ("联合体", "协议"))
                    for eid in evidence_ids
                )
                if not has_agreement:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R18",
                            code="CONSORTIUM_AGREEMENT_INVALID",
                            severity="blocker",
                            message=f"联合体投标缺少正式签署盖章的联合体协议书扫描件：{text[:50]}",
                            requirement_id=req.get("id"),
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "联合体投标协议与资质认定核验通过，协议齐全、牵头人授权明确且分工资质符合要求。"
            if passed
            else f"排查到 {len(issues)} 处联合体投标合规缺陷（协议缺失、牵头人未授权或分工资质不足），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请补充上传各方盖章的联合体协议书原件扫描件，明确牵头人法定授权及各成员责任分工与对应资质证明。"

        return ComplianceRuleResult(
            rule_id="R18",
            title="联合体投标协议与资质认定核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"is_consortium": True, "partners_count": len(partners), "issues_count": len(issues)},
        )

    @classmethod
    def check_r24(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R24：响应格式排版与强制表单签名盖章完整性核验。
        核验法定代表人或授权委托人签字盖章页、投标函等关键法定表单的签名盖章完整性；
        缺少签名或盖章占位标记判定为 blocker (MANDATORY_SEAL_SIGNATURE_MISSING)。
        """
        issues: list[ComplianceRuleIssue] = []
        checked_count = 0

        chapters = [c for c in state.chapters.values() if c.project_id == project.id]
        if volume != "all":
            chapters = [c for c in chapters if c.volume == volume]

        form_keywords = ("投标函", "法定代表人身份证明", "授权委托书", "签署页", "签字盖章页", "承诺书", "投标声明")
        valid_seal_markers = (
            "(盖章)", "（盖章）", "[公章]", "【公章】", "[盖章]", "(公章)", "（公章）",
            "(签字)", "（签字）", "[签名]", "[法定代表人签字]", "（法定代表人签字）", "(法定代表人签字)",
            "电子签名", "电子印章", "CA签章", "已盖章", "已签名", "法定代表人签字或盖章"
        )
        missing_seal_triggers = (
            "(未盖章)", "（未盖章）", "未盖公章", "[未签名]", "(未签名)", "（未签名）",
            "未签字", "未附签字", "签名缺失", "印章缺失", "待盖章", "待签字", "印章未齐", "无签字"
        )

        for chap in chapters:
            title = chap.title or ""
            content = chap.content or ""
            is_statutory_form = any(k in title for k in form_keywords)

            if not is_statutory_form:
                continue

            checked_count += 1

            if not content.strip():
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R24",
                        code="MANDATORY_SEAL_SIGNATURE_MISSING",
                        severity="blocker",
                        message=f"法定关键表单「{title}」正文为空，缺少必要签名盖章与承诺声明",
                        chapter_id=chap.id,
                    )
                )
                continue

            has_explicit_missing = False
            for trig in missing_seal_triggers:
                if trig in content:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R24",
                            code="MANDATORY_SEAL_SIGNATURE_MISSING",
                            severity="blocker",
                            message=f"法定关键表单「{title}」存在未盖章或未签字标记（{trig}）",
                            chapter_id=chap.id,
                            details={"trigger": trig},
                        )
                    )
                    has_explicit_missing = True
                    break

            if has_explicit_missing:
                continue

            if any(k in title for k in ("投标函", "授权委托书", "签署页")):
                has_marker = any(m in content for m in valid_seal_markers)
                if not has_marker:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R24",
                            code="MANDATORY_SEAL_SIGNATURE_MISSING",
                            severity="blocker",
                            message=f"法定关键表单「{title}」缺少法定代表人签字或单位公章占位标记",
                            chapter_id=chap.id,
                        )
                    )

        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            if any(k in text for k in ("签字并加盖公章", "法定代表人签字", "法人签字", "加盖单位公章", "签字盖章")):
                checked_count += 1
                if any(m in resp for m in missing_seal_triggers) or (req.get("status") == "confirmed" and not resp):
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R24",
                            code="MANDATORY_SEAL_SIGNATURE_MISSING",
                            severity="blocker",
                            message=f"签名盖章强制条款响应存在缺失标记：{text[:50]}",
                            requirement_id=req.get("id"),
                        )
                    )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "响应格式排版与强制表单签名盖章完整性核验通过，投标函、授权委托书及签署页印章与签名规范齐全。"
            if passed
            else f"排查到 {len(issues)} 处签名盖章完整性缺陷（缺少法人签字、公章标记或存在未盖章占位），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请补全投标函、法定代表人身份证明与授权委托书的法定代表人和授权人签名，并加盖公章标记。"

        return ComplianceRuleResult(
            rule_id="R24",
            title="响应格式排版与强制表单签名盖章完整性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "seal_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r32(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R32：投标有效期与承诺不可撤销性核验。
        核验投标函中承诺的投标有效期是否小于招标文件规定的日历天数（如 90 天）；
        承诺有效期缩水或附带可撤销条件判定为重大负偏离 blocker (BID_VALIDITY_PERIOD_DEFICIENT)。
        """
        issues: list[ComplianceRuleIssue] = []
        checked_count = 0

        facts = workflow.get("facts", {})
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        req_validity_days: int | None = None
        for fact in facts.values():
            key = fact.get("key", "")
            val = fact.get("value", "")
            if "投标有效期" in key:
                m = re.search(r"(\d+)\s*(?:个?日历天|天|日)?", val)
                if m:
                    req_validity_days = int(m.group(1))
                    break

        if req_validity_days is None:
            for req in reqs:
                text = str(req.get("text", "") or "")
                if "投标有效期" in text:
                    m = re.search(r"(\d+)\s*(?:个?日历天|天|日)", text)
                    if m:
                        req_validity_days = int(m.group(1))
                        break

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if "投标有效期" not in text and "不可撤销" not in text:
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R32",
                        code="BID_VALIDITY_PERIOD_DEFICIENT",
                        severity="blocker",
                        message=f"投标有效期条款未填写响应承诺内容：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            revocable_triggers = (
                "可撤销", "可撤回", "有权撤回", "附条件承诺", "附带撤销条件",
                "保留修改权利", "非不可撤销", "有效期不足", "提前失效", "缩短有效期"
            )
            has_revocable = False
            for trig in revocable_triggers:
                if trig in resp:
                    idx = resp.find(trig)
                    prefix = resp[max(0, idx - 6):idx]
                    if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除")):
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R32",
                                code="BID_VALIDITY_PERIOD_DEFICIENT",
                                severity="blocker",
                                message=f"投标有效期响应包含可撤销或违规附条件条款（{trig}），违背承诺不可撤销性红线：{text[:50]}",
                                requirement_id=req_id,
                                details={"response": resp, "trigger": trig},
                            )
                        )
                        has_revocable = True
                        break

            if has_revocable:
                continue

            if req_validity_days is not None:
                m_prom = re.search(r"(\d+)\s*(?:个?日历天|天|日)", resp)
                if m_prom:
                    prom_days = int(m_prom.group(1))
                    if prom_days < req_validity_days:
                        issues.append(
                            ComplianceRuleIssue(
                                id=new_id("issue"),
                                rule_id="R32",
                                code="BID_VALIDITY_PERIOD_DEFICIENT",
                                severity="blocker",
                                message=f"承诺投标有效期（{prom_days}日历天）少于招标文件要求的有效期限（{req_validity_days}日历天），构成重大负偏离阻断项：{text[:50]}",
                                requirement_id=req_id,
                                details={"prom_days": prom_days, "req_validity_days": req_validity_days},
                            )
                        )

        chapters = [c for c in state.chapters.values() if c.project_id == project.id]
        if volume != "all":
            chapters = [c for c in chapters if c.volume == volume]

        for chap in chapters:
            if "投标函" in chap.title:
                content = chap.content or ""
                checked_count += 1
                for trig in ("可撤销", "附带撤回条件", "有效期不足", "可提前终止"):
                    if trig in content:
                        idx = content.find(trig)
                        prefix = content[max(0, idx - 6):idx]
                        if not any(neg in prefix for neg in ("未", "无", "不", "免", "非", "零", "排除")):
                            issues.append(
                                ComplianceRuleIssue(
                                    id=new_id("issue"),
                                    rule_id="R32",
                                    code="BID_VALIDITY_PERIOD_DEFICIENT",
                                    severity="blocker",
                                    message=f"投标函正文中包含可撤销承诺或撤回条款（{trig}）",
                                    chapter_id=chap.id,
                                    details={"trigger": trig},
                                )
                            )

                if req_validity_days is not None:
                    m_chap_days = re.search(r"投标有效期\s*[:：为]?\s*(\d+)\s*(?:个?日历天|天|日)", content)
                    if m_chap_days:
                        chap_days = int(m_chap_days.group(1))
                        if chap_days < req_validity_days:
                            issues.append(
                                ComplianceRuleIssue(
                                    id=new_id("issue"),
                                    rule_id="R32",
                                    code="BID_VALIDITY_PERIOD_DEFICIENT",
                                    severity="blocker",
                                    message=f"投标函正文承诺投标有效期（{chap_days}日历天）少于招标文件要求（{req_validity_days}日历天），构成负偏离重大违规",
                                    chapter_id=chap.id,
                                    details={"chap_days": chap_days, "req_validity_days": req_validity_days},
                                )
                            )

        passed = len(issues) == 0
        severity: Literal["blocker", "blocking", "warning", "info"] = "blocker" if issues else "info"
        summary = (
            "投标有效期与承诺不可撤销性核验通过，承诺投标有效期完全覆盖招标文件规定期限且承诺严格不可撤回。"
            if passed
            else f"排查到 {len(issues)} 处投标有效期违规缺陷（承诺有效期限缩水或附带撤销条件），构成阻断红线。"
        )
        suggestion = "核验通过" if passed else "请修正投标函中关于投标有效期的表述，承诺期限不得低于招标文件要求（如90日历天），并删除可撤销前提声明。"

        return ComplianceRuleResult(
            rule_id="R32",
            title="投标有效期与承诺不可撤销性核验",
            severity=severity,
            passed=passed,
            finding_summary=summary,
            suggestion=suggestion,
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "validity_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r17(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R17 关联交易与利害关系回避核验。
        核验投标人与招标人、招标代理机构是否存在单位负责人为同一人或控股参股等利害关系；
        存在实质性利害关系未回避判定为 blocker (CONFLICT_OF_INTEREST_UNRESOLVED)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        interest_keywords = ("利害关系", "关联交易", "回避", "利益冲突", "单位负责人为同一人", "控股", "参股", "母子公司", "关联方", "存在利害关系")
        negative_conflict_triggers = (
            "存在关联关系", "存在利害关系", "未回避", "存在控股关系", "参股招标代理机构",
            "控股股东为招标人", "单位负责人为同一人", "存在直接利益冲突", "未签署回避声明",
            "构成关联交易未披露", "存在实质性关联", "未满足回避要求", "与招标人存在利害关系",
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if not any(k in text for k in interest_keywords):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R17",
                        code="CONFLICT_OF_INTEREST_UNRESOLVED",
                        severity="blocker",
                        message=f"关联交易或利害关系回避条款未填写响应承诺：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R17",
                        code="CONFLICT_OF_INTEREST_UNRESOLVED",
                        severity="blocker",
                        message=f"关联交易或利害关系条款被标记为拒绝或未回避：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if any(t in resp for t in negative_conflict_triggers):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R17",
                        code="CONFLICT_OF_INTEREST_UNRESOLVED",
                        severity="blocker",
                        message=f"发现未回避的实质性关联交易或利害关系：{resp[:60]}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        finding_summary = (
            "关联交易与利害关系回避核验通过，投标人与招标人/招标代理机构无未回避利害关系。"
            if passed
            else f"存在 {len(issues)} 项未回避的关联交易或利害关系，违反公平竞争回避原则！"
        )
        return ComplianceRuleResult(
            rule_id="R17",
            title="关联交易与利害关系回避核验",
            severity="info" if passed else "blocker",
            passed=passed,
            finding_summary=finding_summary,
            suggestion="若核验失败，请签署正式无利害关系承诺书并排查控股参股关系，按规定执行人员与机构回避。" if not passed else "核验正常。",
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "conflict_issues_count": len(issues)},
        )

    @classmethod
    def check_r19(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """R19 关联投标冲突（PRD §5.1.2、§8.3）：与平台内其他公司同标段立项且未确认说明时警告。"""
        from icg.domain.related_bids import acknowledged, conflicts, public_details
        found = conflicts(state, project)
        ack = acknowledged(workflow, found)
        issues: list[ComplianceRuleIssue] = []
        if found["companies"] and ack is None:
            details = public_details(found)
            issues.append(ComplianceRuleIssue(
                id=new_id("issue"), rule_id="R19", code="RELATED_BID_CONFLICT", severity="warning",
                message=f"{details['message']}涉及：{'、'.join(details['companies'])}。项目负责人须在项目设置中填写说明确认无上述关系。",
                details={"companies": details["companies"], "match": details["match"]},
            ))
        passed = not issues
        summary = ("未发现集团内其他公司对同一标段立项。" if not found["companies"]
                   else f"已由{ack['by_name']}确认无关联关系：{ack['reason']}" if ack else "存在未确认的关联投标冲突。")
        return ComplianceRuleResult(
            rule_id="R19", title="关联投标冲突", severity="info" if passed else "warning", passed=passed,
            finding_summary=summary,
            suggestion="核验正常。" if passed else "在项目设置中查看冲突公司并填写说明；有控股、管理关系时不得投同一标段。",
            issues=[i.to_dict() for i in issues],
            details={"conflict_companies": len(found["companies"]), "acknowledged": bool(ack)},
        )

    @classmethod
    def check_ext_green(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        扩展规则（非 PRD 编号）：环保、节能与绿色采购强制产品认证核验。原先误标为 R19。
        核验设备耗材是否属于国家强制节能品目并附有效证书清单；
        强制品目未提供认证判定为 blocker (MANDATORY_GREEN_CERT_MISSING)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        green_keywords = ("节能产品", "节能认证", "环保标志", "绿色采购", "强制节能", "强制采购节能产品", "能效标识", "低碳认证", "环境标志", "中国节能产品认证")
        negative_green_triggers = (
            "未取得节能认证", "无绿色采购证书", "强制节能产品未认证", "能效未达标",
            "无环保标志认证", "暂未提供节能证书", "节能认证已过期", "未列入节能品目清单",
            "不满足绿色采购要求", "能效指标不合格", "节能证书缺失",
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if not any(k in text for k in green_keywords):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="EXT-GREEN",
                        code="MANDATORY_GREEN_CERT_MISSING",
                        severity="blocker",
                        message=f"环保节能或绿色采购产品要求未填写响应说明：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="EXT-GREEN",
                        code="MANDATORY_GREEN_CERT_MISSING",
                        severity="blocker",
                        message=f"强制节能或环保绿色采购条款被拒绝响应：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if any(t in resp for t in negative_green_triggers):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="EXT-GREEN",
                        code="MANDATORY_GREEN_CERT_MISSING",
                        severity="blocker",
                        message=f"强制节能或环保认证证书缺失或不符合国家要求：{resp[:60]}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        finding_summary = (
            "环保节能与绿色采购产品核验通过，强制品目认证证书与能效指标齐全。"
            if passed
            else f"存在 {len(issues)} 项强制节能或环保产品认证缺失缺陷！"
        )
        return ComplianceRuleResult(
            rule_id="EXT-GREEN",
            title="环保、节能与绿色采购强制产品认证核验",
            severity="info" if passed else "blocker",
            passed=passed,
            finding_summary=finding_summary,
            suggestion="若核验失败，请补充国家认证认可的节能/环保产品认证证书截图及能效标识备案证明。" if not passed else "核验正常。",
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "green_cert_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r26(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R26 知识产权与侵权无争议声明核验。
        核验方案/产品是否声明自主知识产权并提供侵权免责与争议兜底承诺；
        缺少合规声明判定为 blocker (IP_INFRINGEMENT_INDEMNITY_MISSING)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        ip_keywords = ("知识产权", "侵权", "免责", "专利", "软件著作权", "自主知识产权", "侵权责任", "侵权赔偿", "兜底承诺", "无争议声明", "知识产权纠纷")
        negative_ip_triggers = (
            "不承担侵权责任", "无法承诺无知识产权争议", "第三方侵权免责排除",
            "侵权责任由招标人承担", "未声明自主知识产权", "存在知识产权争议",
            "涉嫌专利侵权", "未承诺无争议兜底", "拒绝承担侵权赔偿", "知识产权归属存疑",
            "不提供侵权赔偿承诺",
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if not any(k in text for k in ip_keywords):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R26",
                        code="IP_INFRINGEMENT_INDEMNITY_MISSING",
                        severity="blocker",
                        message=f"知识产权或侵权赔偿要求未作响应声明：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R26",
                        code="IP_INFRINGEMENT_INDEMNITY_MISSING",
                        severity="blocker",
                        message=f"知识产权或侵权无争议声明条款被拒绝：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if any(t in resp for t in negative_ip_triggers):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R26",
                        code="IP_INFRINGEMENT_INDEMNITY_MISSING",
                        severity="blocker",
                        message=f"方案或产品知识产权合规性存在缺陷或缺少侵权兜底承诺：{resp[:60]}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        finding_summary = (
            "知识产权与侵权无争议声明核验通过，已承诺自主知识产权与侵权无条件兜底赔偿。"
            if passed
            else f"存在 {len(issues)} 项知识产权合规或侵权兜底承诺缺陷！"
        )
        return ComplianceRuleResult(
            rule_id="R26",
            title="知识产权与侵权无争议声明核验",
            severity="info" if passed else "blocker",
            passed=passed,
            finding_summary=finding_summary,
            suggestion="若核验失败，请签署知识产权无争议声明，承诺方案完全自主可控且承担全部侵权法律与经济责任。" if not passed else "核验正常。",
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "ip_issues_count": len(issues)},
        )

    @classmethod
    def _legacy_misaligned_r27(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R27 本地化服务网点与常驻技术力量核验。
        核验招标文件强制要求的本地售后网点或驻场机构证明；
        要求本地化而无有效网点判定为 blocker (LOCAL_SERVICE_BRANCH_MISSING)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        local_keywords = ("本地化服务", "售后网点", "分支机构", "驻场机构", "驻点技术人员", "本地售后", "本地分公司", "本地办事处", "本地服务机构", "常驻技术人员")
        negative_local_triggers = (
            "无本地服务机构", "无本地网点", "未设立办事处", "无法驻场",
            "无常驻技术人员", "无本地化支持力量", "不具备本地售后条件", "暂无分支机构",
            "无法提供本地化响应", "未设立本地服务网点", "本地化机构缺失",
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")

            if not any(k in text for k in local_keywords):
                continue

            checked_count += 1

            if not resp:
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R27",
                        code="LOCAL_SERVICE_BRANCH_MISSING",
                        severity="blocker",
                        message=f"本地化服务网点或常驻技术力量要求未响应：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R27",
                        code="LOCAL_SERVICE_BRANCH_MISSING",
                        severity="blocker",
                        message=f"招标文件本地化服务或网点要求被拒绝响应：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            if any(t in resp for t in negative_local_triggers):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R27",
                        code="LOCAL_SERVICE_BRANCH_MISSING",
                        severity="blocker",
                        message=f"缺少招标文件要求的本地服务网点或常驻技术支撑人员：{resp[:60]}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        finding_summary = (
            "本地化服务网点与常驻技术力量核验通过，本地机构证明与人员配备满足要求。"
            if passed
            else f"存在 {len(issues)} 项本地服务网点或人员缺失缺陷！"
        )
        return ComplianceRuleResult(
            rule_id="R27",
            title="本地化服务网点与常驻技术力量核验",
            severity="info" if passed else "blocker",
            passed=passed,
            finding_summary=finding_summary,
            suggestion="若核验失败，请提供项目所在地的分公司执照、网点租赁协议及常驻技术工程师名单与社保证明。" if not passed else "核验正常。",
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "local_branch_issues_count": len(issues)},
        )

    _TIME_VERB_ACTIONS = {
        "响应": "response", "受理": "response",
        "到达现场": "onsite", "到场": "onsite",
        "恢复": "recovery", "修复": "recovery", "解决": "recovery",
    }

    @classmethod
    def _extract_time_commitments(cls, text: str) -> list[tuple[str, str, float, float, str]]:
        """提取时限承诺为 (action, unit_family, value, minutes_factor, unit) 五元组。

        action 归一：response（响应/受理）、onsite（到场/到达现场，兼容「之内到达现场」）、
        recovery（恢复/修复/解决，兼容「内完成恢复」）；其余动词（如交付）按字面自身成组——
        仅同 action 互比，绝不拿恢复时限与响应时限混比。
        unit_family：workday（工作日）与 calendar_time（分钟/小时/自然日/天/日）分族，
        跨族不直接换算等价。
        """
        pattern = re.compile(
            r"(\d+(?:\.\d+)?)\s*(分钟|小时|个工作日|工作日|自然日|天|日)"
            r"\s*(?:之内|以内|内)?\s*(?:完成)?(到达现场|到场|响应|受理|恢复|修复|解决|交付)"
        )
        offers: list[tuple[str, str, float, float, str]] = []
        for num, unit, verb in pattern.findall(text or ""):
            action = cls._TIME_VERB_ACTIONS.get(verb, verb)
            if unit in ("工作日", "个工作日"):
                family, minutes = "workday", 1440.0
            else:
                family = "calendar_time"
                minutes = {"分钟": 1.0, "小时": 60.0, "自然日": 1440.0, "天": 1440.0, "日": 1440.0}[unit]
            offers.append((action, family, float(num), minutes, unit))
        return offers

    @classmethod
    def _time_bound_negative_deviation_impl(cls, clause: str, fragment: str) -> bool:
        """时限类承诺的数值负偏离：条款与正文按同 action、同单位族比较，
        正文给出更大数值（更慢）即构成实质性负偏离。
        招标按自然日而正文写工作日且天数相同/更大时，实际时长必然更久，视为不满足。"""
        if not clause or not fragment:
            return False
        clause_offers = cls._extract_time_commitments(clause)
        fragment_offers = cls._extract_time_commitments(fragment)
        for caction, cfamily, cnum, cfactor, cunit in clause_offers:
            for faction, ffamily, fnum, ffactor, _funit in fragment_offers:
                if caction != faction:
                    continue
                if cfamily == ffamily == "calendar_time":
                    if fnum * ffactor > cnum * cfactor:
                        return True
                elif cfamily == ffamily == "workday":
                    if fnum > cnum:
                        return True
                elif cfamily == "calendar_time" and ffamily == "workday" and cunit in ("自然日", "天", "日"):
                    # 自然日要求 vs 工作日承诺：工作日实际日历时长更久，
                    # 天数相同/更大即不满足，绝不按等价静默放行。
                    if fnum >= cnum:
                        return True
                # 其余跨族组合不换算等价（既不放行也不误拦，留人工核对）。
        return False

    @classmethod
    def _legacy_misaligned_r28(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all"
    ) -> ComplianceRuleResult:
        """
        R28 关键技术规格实质性负偏离排查。
        核验技术规格参数偏离表中是否存在招标文件中声明不得负偏离的关键指标负偏离；
        存在负偏离判定为 blocker (CRITICAL_TECH_SPEC_NEGATIVE_DEVIATION)。
        """
        issues: list[ComplianceRuleIssue] = []
        reqs = list(workflow.get("requirements", {}).values())
        if volume != "all":
            reqs = [r for r in reqs if r.get("volume") == volume]

        checked_count = 0
        tech_keywords = ("技术规格", "关键指标", "关键参数", "实质性要求", "不得负偏离", "参数偏离", "核心技术参数", "关键技术指标", "不可负偏离", "技术参数偏离")
        negative_deviation_triggers = (
            "实质性负偏离", "指标不满足", "参数低于要求",
            "关键指标不满足", "关键参数负偏离", "存在重大负偏离", "无法满足技术规格",
            "指标负偏离", "参数有偏离且低于招标要求",
        )

        for req in reqs:
            text = str(req.get("text", "") or "")
            resp = str(req.get("response", "") or "").strip()
            req_id = req.get("id", "")
            is_critical = is_critical_requirement(req)
            is_tech = any(k in text for k in tech_keywords)

            if not (is_critical or is_tech):
                continue

            checked_count += 1

            # 字段直接标记为负偏离
            deviation_type = str(req.get("deviation_type", "") or "").strip().lower()
            if deviation_type in ("negative", "负偏离", "重大负偏离"):
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R28",
                        code="CRITICAL_TECH_SPEC_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"关键技术参数被明确标定为负偏离：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            # Devin Review 封板修复2：R28 筛出的全部条款（含未标星但带关键技术指标字样）
            # 统一 force_substantive——必须可定位的逐条正文实质匹配，不得以整章非空放行；
            # 无匹配时保留原缺失响应阻断。
            from icg.domain.technical_matrix import effective_response_present, distilled_response_fragment
            r28_chapter = state.chapters.get(req.get("chapter_id") or "") if req.get("chapter_id") else None
            r28_content = r28_chapter.content if r28_chapter is not None else ""
            if not effective_response_present(req, r28_content, force_substantive=True):
                if is_critical or is_tech:
                    issues.append(
                        ComplianceRuleIssue(
                            id=new_id("issue"),
                            rule_id="R28",
                            code="CRITICAL_TECH_SPEC_NEGATIVE_DEVIATION",
                            severity="blocker",
                            message=f"关键技术指标未填写具体响应参数：{text[:50]}",
                            requirement_id=req_id,
                        )
                    )
                continue

            if req.get("status") == "rejected":
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R28",
                        code="CRITICAL_TECH_SPEC_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"不可负偏离的关键技术规格条款被拒绝响应：{text[:50]}",
                        requirement_id=req_id,
                    )
                )
                continue

            # awaiting 态 row.response 本就为空：指标与负偏离校验作用在提炼出的实际正文
            # 片段上（无匹配时上面已按缺失响应阻断，不会走到这里）。
            scan_text = resp
            if not scan_text and req.get("response_origin") == "awaiting_generation" and req.get("technical_clause"):
                scan_text = distilled_response_fragment(req, r28_content)
            time_conflict = cls._time_bound_negative_deviation_impl(text, scan_text)
            # 局部否定保护：「无实质性负偏离」「不存在实质性负偏离」「无负偏离」等
            # 明确否定表述不触发阻断；同句另有明确超时数值承诺仍由上方数值校验拦截。
            scan_guarded = re.sub(r"(?:无|不存在|没有|未|并无|亦无)[^。；;，,]{0,8}?负偏离", "", scan_text)
            if (any(t in scan_guarded for t in negative_deviation_triggers)
                    or bool(re.search(r"(?<!无)(?<!不)负偏离", scan_guarded))
                    or time_conflict):
                evidence = scan_text[:60] if scan_text else text[:60]
                issues.append(
                    ComplianceRuleIssue(
                        id=new_id("issue"),
                        rule_id="R28",
                        code="CRITICAL_TECH_SPEC_NEGATIVE_DEVIATION",
                        severity="blocker",
                        message=f"关键技术指标存在实质性负偏离：{evidence}",
                        requirement_id=req_id,
                    )
                )

        passed = len(issues) == 0
        finding_summary = (
            "关键技术规格实质性负偏离排查通过，所有关键指标与参数均为无负偏离或正偏离。"
            if passed
            else f"排查发现 {len(issues)} 项关键技术规格实质性负偏离，触及废标红线！"
        )
        return ComplianceRuleResult(
            rule_id="R28",
            title="关键技术规格实质性负偏离排查",
            severity="info" if passed else "blocker",
            passed=passed,
            finding_summary=finding_summary,
            suggestion="若核验失败，请调整技术方案与设备选型，确保关键技术指标100%响应或优于招标文件，消除全部负偏离项。" if not passed else "核验正常。",
            issues=[i.to_dict() for i in issues],
            details={"checked_count": checked_count, "negative_deviation_issues_count": len(issues)},
        )


    @classmethod
    def check_r01(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r01
        return prd_check_r01(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_consistency_tender_name(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r01(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-CONSISTENCY-TENDER-NAME", "招标单位与项目名称提取一致性核验")

    @classmethod
    def check_r02(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r02
        return prd_check_r02(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_qualification_original(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r02(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-QUALIFICATION-ORIGINAL", "资质有效性与原件备查承诺核验")

    @classmethod
    def check_r04(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r04
        return prd_check_r04(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_consortium_agreement(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r04(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-CONSORTIUM-AGREEMENT", "联合体投标协议核验")

    @classmethod
    def check_r05(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r05
        return prd_check_r05(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_financial_metrics(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r05(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-FINANCIAL-METRICS", "财务指标核验（资产负债率、净利润连续性）")

    @classmethod
    def check_r06(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r06
        return prd_check_r06(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_performance_case(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r06(state, project, workflow, volume=volume, now_ts=now_ts)
        return remap_ext_result(legacy, "EXT-PERFORMANCE-CASE", "业绩案例核验")

    @classmethod
    def check_r08(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r08
        return prd_check_r08(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_delivery_timeline(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r08(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-DELIVERY-TIMELINE", "交付周期与进度计划偏离核验")

    @classmethod
    def check_r10(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r10
        return prd_check_r10(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_warranty_response_legacy(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r10(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-WARRANTY-RESPONSE-LEGACY", "质保期与服务响应时间核验（旧）")

    @classmethod
    def check_r12(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r12
        return prd_check_r12(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_sla_warranty_deviation(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r12(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-SLA-WARRANTY-DEVIATION", "服务响应 SLA 与质保期偏离核验")

    @classmethod
    def check_r13(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r13
        return prd_check_r13(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_team_staffing(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r13(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-TEAM-STAFFING", "团队人员配置核验")

    @classmethod
    def check_r15(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r15
        return prd_check_r15(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_proof_material(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r15(state, project, workflow, volume=volume, now_ts=now_ts)
        return remap_ext_result(legacy, "EXT-PROOF-MATERIAL", "证明材料齐全性核验")

    @classmethod
    def check_r16(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r16
        return prd_check_r16(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_bid_security(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r16(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-BID-SECURITY", "投标保证金与保函有效性核验")

    @classmethod
    def check_r17(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r17
        return prd_check_r17(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_conflict_interest(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r17(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-CONFLICT-INTEREST", "关联交易与利害关系回避核验")

    @classmethod
    def check_r18(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r18
        return prd_check_r18(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_consortium_qualification(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r18(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-CONSORTIUM-QUALIFICATION", "联合体投标协议与资质认定核验")

    @classmethod
    def check_r20(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r20
        return prd_check_r20(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_quotation_collusion(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r20(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-QUOTATION-COLLUSION", "报价雷同排查")

    @classmethod
    def check_r26(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r26
        return prd_check_r26(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_ip_indemnity(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r26(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-IP-INDEMNITY", "知识产权与侵权无争议声明核验")

    @classmethod
    def check_r27(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r27
        return prd_check_r27(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_local_service(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r27(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-LOCAL-SERVICE", "本地化服务网点与常驻技术力量核验")

    @classmethod
    def check_r28(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r28
        return prd_check_r28(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_critical_tech_deviation(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r28(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-CRITICAL-TECH-DEVIATION", "关键技术规格实质性负偏离排查")

    @classmethod
    def check_r32(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r32
        return prd_check_r32(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_bid_validity(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r32(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-BID-VALIDITY", "投标有效期与承诺不可撤销性核验")

    @classmethod
    def check_r34(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import prd_check_r34
        return prd_check_r34(state, project, workflow, volume=volume, now_ts=now_ts)

    @classmethod
    def check_ext_placeholder_legacy(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> ComplianceRuleResult:
        from icg.domain.compliance_prd_checks import remap_ext_result
        legacy = cls._legacy_misaligned_r34(state, project, workflow, volume=volume)
        return remap_ext_result(legacy, "EXT-PLACEHOLDER-LEGACY", "占位符与待补残留核验（旧合订）")
    @classmethod
    def evaluate_p5_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P5 终批核心合规规则体系（R17, R19, R26, R27, R28）。"""
        return [
            cls.check_r17(state, project, workflow, volume=volume),
            cls.check_ext_conflict_interest(state, project, workflow, volume=volume),
            cls.check_r19(state, project, workflow, volume=volume),
            cls.check_ext_green(state, project, workflow, volume=volume),
            cls.check_r26(state, project, workflow, volume=volume),
            cls.check_ext_ip_indemnity(state, project, workflow, volume=volume),
            cls.check_r27(state, project, workflow, volume=volume),
            cls.check_ext_local_service(state, project, workflow, volume=volume),
            cls.check_r28(state, project, workflow, volume=volume),
            cls.check_ext_critical_tech_deviation(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_p0_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P0 级合规规则体系（R01, R02, R15, R23, R34, R35, R37）。"""
        return [
            cls.check_r01(state, project, workflow, volume=volume),
            cls.check_ext_consistency_tender_name(state, project, workflow, volume=volume),
            cls.check_r02(state, project, workflow, volume=volume),
            cls.check_ext_qualification_original(state, project, workflow, volume=volume),
            cls.check_r15(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_ext_proof_material(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_r23(state, project, workflow, volume=volume),
            cls.check_r34(state, project, workflow, volume=volume),
            cls.check_ext_placeholder_legacy(state, project, workflow, volume=volume),
            cls.check_r35(state, project, workflow, volume=volume),
            cls.check_r37(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_p1_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P1 级核心商务与资质合规规则（R03, R04, R09, R10）。"""
        return [
            cls.check_r03(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_r04(state, project, workflow, volume=volume),
            cls.check_ext_consortium_agreement(state, project, workflow, volume=volume),
            cls.check_r09(state, project, workflow, volume=volume),
            cls.check_r10(state, project, workflow, volume=volume),
            cls.check_ext_warranty_response_legacy(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_p2_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P2 级核心合规规则体系（R07, R11, R14, R25, R31）。"""
        return [
            cls.check_r07(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_r11(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_r14(state, project, workflow, volume=volume),
            cls.check_r25(state, project, workflow, volume=volume),
            cls.check_r31(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_p3_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P3 级核心合规规则体系（R05, R06, R08, R12, R20）。"""
        return [
            cls.check_r05(state, project, workflow, volume=volume),
            cls.check_ext_financial_metrics(state, project, workflow, volume=volume),
            cls.check_r06(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_ext_performance_case(state, project, workflow, volume=volume, now_ts=now_ts),
            cls.check_r08(state, project, workflow, volume=volume),
            cls.check_ext_delivery_timeline(state, project, workflow, volume=volume),
            cls.check_r12(state, project, workflow, volume=volume),
            cls.check_ext_sla_warranty_deviation(state, project, workflow, volume=volume),
            cls.check_r20(state, project, workflow, volume=volume),
            cls.check_ext_quotation_collusion(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_p4_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """按顺序完整执行 PRD P4 级核心合规规则体系（R13, R16, R18, R24, R32）。"""
        return [
            cls.check_r13(state, project, workflow, volume=volume),
            cls.check_ext_team_staffing(state, project, workflow, volume=volume),
            cls.check_r16(state, project, workflow, volume=volume),
            cls.check_ext_bid_security(state, project, workflow, volume=volume),
            cls.check_r18(state, project, workflow, volume=volume),
            cls.check_ext_consortium_qualification(state, project, workflow, volume=volume),
            cls.check_r24(state, project, workflow, volume=volume),
            cls.check_r32(state, project, workflow, volume=volume),
            cls.check_ext_bid_validity(state, project, workflow, volume=volume),
        ]

    @classmethod
    def evaluate_all(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """执行当前系统已落地的全部合规规则体系（P0、P1、P2、P3 与 P4 批次共 26 项规则）。"""
        return (
            cls.evaluate_p0_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p1_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p2_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p3_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p4_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p5_rules(state, project, workflow, volume=volume, now_ts=now_ts)
            + cls.evaluate_p6_rules(state, project, workflow, volume=volume, now_ts=now_ts)
        )

    @classmethod
    def evaluate_p6_rules(
        cls, state: DemoState, project: Any, workflow: dict[str, Any], volume: str = "all", now_ts: float | None = None
    ) -> list[ComplianceRuleResult]:
        """R29 本公司查重（仅全文）与 R30 超范围响应（APP-M2-T235～T237）。"""
        from .content_rules import check_r36, check_r39, check_r40, check_r41, check_r42, check_r43, check_r44
        from .scope_rules import check_r29, check_r30
        from .staff_proof_rules import check_r33, check_r38
        return [
            check_r29(state, project, workflow, volume=volume, now_ts=now_ts),
            check_r30(state, project, workflow, volume=volume),
            *(rule(state, project, workflow, volume=volume)
              for rule in (check_r33, check_r36, check_r38, check_r39, check_r40, check_r41, check_r42, check_r43, check_r44)),
        ]


class ComplianceRulesMixin:
    """混入工作流服务，提供合规规则评估与查询能力。"""

    def evaluate_compliance_rules(
        self, principal: Principal, project_id: str, volume: str = "all"
    ) -> dict[str, Any]:
        state = self.repository.read()
        project = self.demo._project(state, principal, project_id)
        workflow = self._workflow(state, project_id)

        # 跨租户强隔离校验
        if project.company_id != principal.user.company_id and not is_platform_super(principal.user):
            raise DomainError(404, "NOT_FOUND", "项目不存在或不属于当前企业空间。")

        from icg.domain.project_access import in_scope_workflow, rule_scope
        rule_results = ComplianceRulesEngine.evaluate_all(
            state, project, in_scope_workflow(workflow), volume=rule_scope(state, project_id, volume), now_ts=self.demo._now()
        )

        all_issues = []
        for r in rule_results:
            all_issues.extend(r.issues)

        has_blockers = any(i.get("severity") == "blocker" for i in all_issues)
        all_passed = all(r.passed for r in rule_results)

        return {
            "project_id": project_id,
            "volume": volume,
            "passed": all_passed,
            "has_blockers": has_blockers,
            "total_rules": len(rule_results),
            "passed_rules": sum(1 for r in rule_results if r.passed),
            "failed_rules": sum(1 for r in rule_results if not r.passed),
            "rules": [r.to_dict() for r in rule_results],
            "issues": all_issues,
            "evaluated_at": iso_time(self.demo._now()),
        }

    def get_compliance_rules_catalog(self) -> list[dict[str, Any]]:
        return ComplianceRulesEngine.CATALOG
