# 为什么有这个文件：招标条款清洗分流——物理残句补全/丢弃与技术/非技术范围分流（ISSUE-060 / TV-M0-T31）。
# 它解决什么问题：真实招标（重庆中烟 161 条）混入残句碎片与商务/资格/格式条款，
# 进入技术目录挂载与偏离判定后产生大批假「负偏离」阻断导出。清洗结果落盘可审：
# requirement_scope ∈ technical / non_technical / fragment_filtered，
# 残句优先用 quote/所在页原文补全，无法构成有效独立要求的残句被过滤但保留审计样本。

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from icg.domain.metric_slots import _NUM as _METRIC_NUM
from icg.domain.technical_constraint_context import row_is_non_tech
from icg.domain.technical_clause_extract import SERVICE
from icg.domain.text_normalization import collapse_cjk_spaces

SCOPE_TECHNICAL = "technical"
SCOPE_NON_TECHNICAL = "non_technical"
SCOPE_FRAGMENT = "fragment_filtered"
EXCLUDED_SCOPES = frozenset({SCOPE_NON_TECHNICAL, SCOPE_FRAGMENT})

# ---------------------------------------------------------------- 非技术条款分流规则
_INTEGRITY_BEHAVIOR = re.compile(
    r"廉洁|廉政|回扣|商业贿赂|串通谋利|好处费|谋取不正当|"
    r"送礼|宴请|娱乐消费|婚丧嫁娶|红白喜事|亲属.{0,6}(?:参与|任职|经商)|利益输送|"
    r"报销.{0,4}(?:个人|私人)费用|个人.{0,4}费用.{0,4}报销|纪检监察|移交.{0,4}(?:纪检|司法|公安)|报案处理|"
    r"(?:不得|不准|严禁|禁止|不允许).{0,40}(?:受贿|行贿|利益输送|回扣|好处费|礼品|礼金|现金|有价证券|私人便利|宴请|娱乐|婚丧嫁娶|亲属|利害关系人|廉洁纪律)|"
    r"(?:受贿|行贿|利益输送|回扣|好处费|礼品|礼金|现金|有价证券|私人便利|宴请|娱乐|婚丧嫁娶|亲属|利害关系人|廉洁纪律).{0,40}(?:不得|不准|严禁|禁止|不允许)"
)

# 商务/资格/保证金/限价/付款/投标格式/装订签署密封修改类。命中即非技术，不进技术目录、
# 偏离表与负偏离判定。保持保守：服务期/质保/SLA/运维属技术条款，规则不得误伤。
_NON_TECH_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"最高限价|限价不得|低于成本价|投标报价|报价一览|报价不得|合同总金额|年度服务费|服务费为|支付方式"), "pricing"),
    (re.compile(r"基本账户|基本存款账户|账户证明|开户许可证|银行资信"), "qualification"),
    (re.compile(r"(?:投标人|供应商|服务商|承包商).{0,16}(?:清算|破产|重整)|(?:进入|处于|被宣告|申请).{0,4}(?:清算|破产|重整)|失信被执行|信用中国|经营异常|黑名单"), "qualification"),
    (re.compile(r"资格审查|资格条件|资质要求|营业执照|社保缴纳|纳税证明|审计报告|财务报告|财务状况要求|按要求提供财务状况证明|财务状况证明"), "qualification"),
    (re.compile(r"保证金|履约担保|履约金"), "deposit"),
    (re.compile(r"付款方式|付款条件|支付比例|预付款|进度款|发票开具|税率"), "payment"),
    (re.compile(r"投标文件.{0,15}(格式|装订|密封|签署|签字|盖章|份数|编制要求|修改|撤回|澄清)"), "format"),
    (re.compile(r"按第[一二三四五六七八九十\d]+章.{0,6}格式|格式编写|装订成册|密封提交|密封递交"), "format"),
    (re.compile(r"正本.{0,6}副本|电子版.{0,6}纸质|书面形式.{0,8}通知|修改.{0,6}书面通知"), "format"),
    (re.compile(r"投标有效期|开标时间|开标地点|投标截止|递交方式|送达方式"), "procedure"),
    # 资格/合规门槛：不是技术方案要展开响应的服务能力，进非技术查阅区。
    (re.compile(r"独立法人资格|独立承担民事责任|(?:投标人|供应商|服务商).{0,10}(?:专业技术能力|专业资质|从业资格)"), "qualification"),
    (re.compile(r"利害关系|控股关系|重大质量或安全事故|重大违法违规|违法、?违纪|不良纪录|不良记录"), "qualification"),
    # 「不良行为名单」行业前缀泛化（ISSUE-076 T02）：任意行业 2-6 字前缀可选，不再特指烟草。
    (re.compile(r"(?:[一-鿿]{2,6}行业)?不良行为(?:记录)?名单|责令停业|招标代理|相关咨询方|标底编制|取消投标资格|暂停投标资格"), "qualification"),
    # 投标程序与文件组成/备选方案：属于投标形式约束，不进入技术方案目录。
    (re.compile(r"备选技术方案|备选方案|实质性内容响应|投标文件需包含|投标文件须包含"), "format"),
    (re.compile(r"产品质量安全指标检测报告|第三方质量检测机构检测|标的物出现质量问题"), "business_or_packaging"),
    (re.compile(r"签署本合同|甲方的权利义务|乙方的权利义务"), "business_or_packaging"),
    (re.compile(r"不得挂靠|挂靠其他单位|受让或租用"), "business_or_packaging"),
    # 廉洁/反商业贿赂/违约解除：合同廉洁与违约责任条款，不是技术方案响应内容（重庆中烟实证 T-49～T-55/T-99）。
    # ISSUE-079：补齐送礼/宴请娱乐/婚丧嫁娶/亲属参与/利益输送/报销个人费用/移交纪检报案等
    # 廉洁自律细化形态与「廉政合同/廉洁协议」整篇合同体，防止其穿透进技术卷目录与写作正文。
    (re.compile(r"廉洁|廉政|回扣|商业贿赂|串通谋利|好处费|谋取不正当|违约金|解除合同|没收.{0,4}保证金|"
                r"送礼|宴请|娱乐消费|婚丧嫁娶|红白喜事|亲属.{0,6}(?:参与|任职|经商)|利益输送|"
                r"报销.{0,4}(?:个人|私人)费用|个人.{0,4}费用.{0,4}报销|纪检监察|移交.{0,4}(?:纪检|司法|公安)|报案处理|"
                # 通用行为约束句型：禁止性谓语与廉洁风险语义类组合，不依赖单一样本固定措辞。
                r"(?:不得|不准|严禁|禁止|不允许).{0,40}(?:受贿|行贿|利益输送|回扣|好处费|礼品|礼金|现金|有价证券|私人便利|宴请|娱乐|婚丧嫁娶|亲属|利害关系人|廉洁纪律)|"
                r"(?:受贿|行贿|利益输送|回扣|好处费|礼品|礼金|现金|有价证券|私人便利|宴请|娱乐|婚丧嫁娶|亲属|利害关系人|廉洁纪律).{0,40}(?:不得|不准|严禁|禁止|不允许)"), "integrity"),
    # 纯商务/资格程序条款（ISSUE-079）：经营范围匹配核查、行政处罚记录查询、总价包干结算、
    # 委托代理人授权、澄清文件获取下载、投标文件瑕疵处理——程序性事项不是技术方案响应内容。
    (re.compile(r"经营范围.{0,6}(?:匹配|相符|一致|查询)|国家企业信用信息公示系统|行政处罚.{0,4}(?:查询|记录|信息)|"
                r"总价包干|包干结算|包干价|委托代理人|法定代表人授权|授权委托书|"
                r"澄清文件|澄清.{0,4}(?:下载|获取|领取)|投标文件.{0,6}瑕疵|瑕疵.{0,4}(?:处理|补正|澄清)"), "procedure"),
    # 甲方/招标人/采购人义务与责任：纯对方配合义务（提供环境/设施/人员/培训安排/保密义务），
    # 投标人无法在技术方案里替对方响应（实证 T-34～T-45）。
    (re.compile(r"^\s*(?:甲方|招标人|采购人|业主).{0,30}(?:责任|义务|提供|委派|安排|组织|应|须|有权|不得|负责|承担)"), "counterparty_duty"),
    (re.compile(r"(?:甲方|招标人|采购人).{0,12}(?:不得泄漏|不得泄露|保密义务|予以保密)"), "counterparty_duty"),
    # 投标人通用诚信/真实性/履约承诺函：格式承诺而非技术服务要求（实证 T-24～T-29/T-115/T-117/T-118）。
    (re.compile(r"(?:真实性|有效性|诚信|信用|履约|投标文件|合同签订|服务期限|服务履约)承诺|承诺函|^\s*我方承诺|^\s*如果我方中标|我方保证在|不良行为.{0,6}名单|同意.{0,12}纳入"), "commitment"),
]

# 技术义务/SLA 语境。它们出现在混合句中时，不能因「合同履行过程中」等合同模板前缀
# 或单个行业词把真实技术能力要求整体误分流；混合句宁可留给技术侧人工响应，也不静默丢弃。
_TECHNICAL_OBLIGATION = re.compile(
    r"SLA|响应时间|响应速度|\d+(?:\.\d+)?\s*(?:小时|分钟|天|日|周|月)|到场|恢复服务|故障|巡检|"
    r"备份|容灾|接口|数据库|中间件|系统性能|可用性|运维|实施|迁移|割接|监控|告警|安全加固|验收测试"
)


# 「系统实施前 / 项目验收前 / 合同履行期间」只是时间背景，不是独立技术义务；
# 先剥离这类状语再识别技术词，避免资格证明被「实施/验收」单字撤销分流。
_TEMPORAL_CONTEXT = re.compile(
    # 只识别明确有界的短时间状语：可选「在/于」+ 可选项目主体 + 动作 + 时间词。
    # 不允许跨前文动作或并列连词的任意字符前缀，也不匹配「实施阶段」这类名词宾语；
    # 后面有无逗号均可生效（「系统实施前投标人须……」与「系统实施前，……」同效）。
    r"(?:在|于)?本?(?:系统|项目|合同|服务)?(?:实施|交付|验收|上线|签订|履行)(?:前|之前|后|之后|期间)"
)


# 时长实际限定服务期/运维期/质保期/工期的绑定模式。付款频率（每三个月支付一次）
# 不构成服务期承诺：时长没有绑定服务期词汇，分流仍以付款条款处理。
_DURATION_NUM = r"(?:\d+(?:\.\d+)?|[一二三四五六七八九十]+)\s*(?:个)?(?:年|个月|月|天|日|日历天)"
_SERVICE_PERIOD_WORD = r"(?:服务期限|服务期|运维期|质保期|保修期|工期|交货期|运维周期|实施周期)"
_SERVICE_DURATION_BIND = re.compile(
    rf"(?:{_SERVICE_PERIOD_WORD}\s*(?:[:：为]|不少于|不低于|为期)?\s*{_DURATION_NUM})"
    rf"|(?:不少于|不低于|为期)\s*{_DURATION_NUM}\s*的?{_SERVICE_PERIOD_WORD}"
    rf"|(?:{_DURATION_NUM})\s*的{_SERVICE_PERIOD_WORD}"
)


def _has_independent_service_duration(text: str) -> bool:
    """条款中的时长是否实际限定服务期/运维期/质保期/工期。

    「提供不少于三年的服务期，进度款按季度支付」→ True（保留技术侧，矩阵响应、R09 核验）；
    「服务期内每三个月支付一次进度款」→ False（仅付款频率，分流非技术）。
    """
    return bool(_SERVICE_DURATION_BIND.search(str(text or "")))


def _has_technical_obligation(text: str) -> bool:
    blob = _TEMPORAL_CONTEXT.sub("", str(text or ""))
    return bool(_TECHNICAL_OBLIGATION.search(blob))


# 程序/报价混合句的独立技术义务判定更严格：必须出现可执行的故障恢复、响应时限、
# 巡检、备份、监控等技术服务动作；仅凭「N日/N小时」等时间数字不得撤销程序分流。
_EXECUTABLE_TECHNICAL_OBLIGATION = re.compile(
    r"故障[^。；，,]{0,12}(?:恢复|修复|响应|处理)|(?:恢复|修复|响应|处理)[^。；，,]{0,12}故障|"
    r"响应(?:时间|时限)|\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?[^。；，,]{0,14}(?:响应|到场|恢复|修复|解决)|"
    r"(?:执行|开展|实施|提供|完成|建立|通过|提交|交付)[^。；，,]{0,18}(?:巡检|备份|容灾|监控|告警|安全加固|应急演练|迁移|割接|部署|安装调试|调优|升级|培训|文档|验收)|"
    r"(?:巡检|备份|容灾|监控|告警|安全加固|应急演练|迁移|割接|部署|安装调试|调优|升级|培训|文档交付|通过验收)"
)


def _has_executable_technical_obligation(text: str) -> bool:
    blob = _TEMPORAL_CONTEXT.sub("", str(text or ""))
    # 「培训费用/部署价款」等结算名词不是独立技术动作，先剔除再判断混合豁免。
    blob = re.sub(r"(?:培训|部署|迁移|升级|割接|安装调试|调优)(?:费用|价款|报价|成本|经费)", "", blob)
    return bool(_EXECUTABLE_TECHNICAL_OBLIGATION.search(blob))


# 投标人侧义务动词：技术义务豁免只对「投标人/乙方须/应/不得……」这类投标人自身义务生效，
# 纯甲方义务、纯违约后果句不因碰巧出现技术词被撤销分流。
_BIDDER_OBLIGATION = re.compile(
    r"(?:投标人|供应商|服务商|承包商|中标人|乙方|我方).{0,8}(?:须|应|应当|必须|需要|不得|承诺|保证)"
)


# ---------------------------------------------------------------- 残句结构信号
_LEADING_BROKEN = re.compile(r"^[)）\]】〉》」』，,、;；:：|]+")
_TRAILING_DANGLING = re.compile(r"[:：,，、;；(（【\[]\s*$")
# 以孤立的否定/连词/介词收尾，语义必然未完（如「……，不」「……未经许可不」「……，提」）。
# ISSUE-079：孤「时」只拦截「……时」残句；「2小时/24小时」等完整时长收尾的合法 SLA 条款
# （一般故障恢复时间不超过2小时）末尾「时」属于时长单位，不得误判为残句。
_TRAILING_INCOMPLETE_WORD = re.compile(r"(?:不|未|和|及|或|且|并|所|按|向|由|对|将|被|使|提)\s*$|(?<![小2两二])时\s*$")
# 以「等」收尾的孤立枚举残尾（如「系统迁移、容灾及应急演练等」），没有动作词承接时不是完整要求。
_DANGLING_ENUMERATION = re.compile(r"等[；;。]?\s*$")
# 表单抬头字段（项目名称：……）与表格脚注（注：……）：表格噪声，不是可响应要求。
_FORM_LABEL = re.compile(r"^\s*(?:项目名称|招标编号|项目编号|标段名称|采购编号|招标人|投标人)\s*[:：]")
_PERSONNEL_TABLE_TITLE = re.compile(r"^\s*拟派往本项目的人员配备情况表\s*[:：]?\s*$")
_PERSONNEL_TABLE_HEADER = re.compile(r"序号(?:\s*[|｜⎮]|\s+).*姓名|姓名\s*[|｜⎮]\s*年龄\s*[|｜⎮]\s*身份证")
_BIDDER_FULL_OBLIGATION = re.compile(r"(?:投标人|供应商|服务商|中标人|乙方).{0,12}(?:须|应|应当|必须|不得|承诺).{6,}")


def _is_personnel_format_fragment(blob: str) -> bool:
    """只拦截独立人员表标题/典型表头碎片，不误滤完整投标义务或评分要求。"""
    text = str(blob or "").strip()
    if not text:
        return False
    if _BIDDER_FULL_OBLIGATION.search(text):
        return False
    if _PERSONNEL_TABLE_TITLE.match(text):
        return True
    normalized = text.translate(str.maketrans({"｜": "|", "⎮": "|"}))
    if _PERSONNEL_TABLE_HEADER.search(normalized) and ("|" in normalized or "人员配备情况表" in text):
        return True
    return False
_FOOTNOTE = re.compile(r"^\s*注\s*[:：]")
_ORDINAL_HEADING = re.compile(r"^第[0-9一二三四五六七八九十百千]+[条章节篇][、\s]*\S{0,14}$")
_CHINESE_SECTION_HEADING = re.compile(r"^[一二三四五六七八九十]+[、.．]\s*\S{1,14}$")
_GENERIC_HEADINGS = frozenset({"运维服务范围", "运维服务要求"})
_TABLE_NOISE = re.compile(r"^[\s|★\-—–_.…·]*$|^\|")
_MOSTLY_PUNCT = re.compile(r"[\u4e00-\u9fff]")
# ISSUE-076 T02 清洗门禁三信号：目录页码行、无约束动作极短残片、纯表头碎片。
# 目录页码行：点线引导符收尾页码（第一章 招标公告…………3），或多章节名连排的目录压缩行。
_TOC_DOT_PAGE = re.compile(r"(?:(?:[.·]\s*){3,}|…+)\s*\d{0,4}\s*$")
_TOC_CHAPTERS = re.compile(r"第[0-9一二三四五六七八九十百]+[章节篇]")
# 数字+单位是量化承诺特征（如 每年1-2次、5人），短残片带它不按无动作残片过滤。
_NUMBER_UNIT = re.compile(r"\d+(?:\.\d+)?\s*(?:人|名|次|台|套|项|个|年|月|日|天|小时|分钟|%)")
# 表头词表：纯表格栏目名，不是可响应要求。
_TABLE_HEADER_WORDS = (
    "序号", "名称", "内容", "要求", "备注", "数量", "单位", "单价", "金额", "合计", "分值",
    "评分因素", "评审因素", "评分标准", "评审标准", "条款号", "条款名称", "编列内容", "编号",
    "项目", "指标", "说明", "参数", "规格", "型号", "品牌", "产地", "制造商",
)


def _table_header_fragment(blob: str) -> bool:
    """去除 |/空白后全部由表头栏目词组成（如「序号 名称 数量 单位 备注」），即纯表头碎片。"""
    text = re.sub(r"[\s|｜⎮]+", "", str(blob or ""))
    if len(text) < 2 or len(text) > 60:
        return False
    rest = text
    matched = 0
    while rest:
        hit = next((word for word in _TABLE_HEADER_WORDS if rest.startswith(word)), "")
        if not hit:
            return False
        rest = rest[len(hit):]
        matched += 1
    return matched >= 2
_ACTION_WORD = re.compile(
    r"提供|执行|完成|响应|支持|服务|保障|实施|提交|满足|不得|应当|应|须|需|进行|出具|编写|"
    r"配备|部署|培训|巡检|维保|达到|符合|包含|覆盖|采用|具备|建立|制定|承诺"
)
_SENTENCE_END = re.compile(r"[。；;！!？?]")
# 标题序号判定用的强动作动词：不含「服务/应/需」这类弱词，否则「第一条 服务内容与范围」会被误当成有效要求。
_STRONG_ACTION = re.compile(
    r"提供|执行|完成|响应|支持|保障|实施|提交|满足|不得|应当|须|进行|出具|编写|"
    r"配备|部署|培训|巡检|维保|达到|符合|包含|覆盖|采用|具备|建立|制定|承诺"
)


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _balanced(text: str) -> bool:
    blob = str(text or "")
    return blob.count("（") == blob.count("）") and blob.count("(") == blob.count(")")


def fragment_signals(text: str) -> list[str]:
    """返回残句结构信号列表；空列表表示这是一条结构完整的要求。"""
    blob = str(text or "").strip()
    signals: list[str] = []
    if not blob:
        return ["empty"]
    # 硬规则（ISSUE-063 终审热修）：以下两类残块一律算残句，不受动作词白名单豁免——
    # 1. 连接词开头+分号结尾的截断尾（如「或提供咨询服务；」），是枚举行被拦腰截断的残骸；
    # 2. 孤立章节标题残块（如「第六条、乙方服务承诺」），是合同章标题不是服务要求。
    if re.match(r"^[或及与和并、，].*[;；]\s*$", blob) and len(blob) <= 40:
        signals.append("dangling_conjunction_tail")
    if re.match(r"^第[一二三四五六七八九十百千0-9]+[条章节]、?.{0,18}$", blob) and not re.search(r"[。；;]", blob):
        signals.append("bare_clause_heading")
    compact = _compact(blob)
    if len(compact) <= 1:
        signals.append("too_short")
    if _LEADING_BROKEN.match(blob):
        signals.append("leading_broken_punct")
    if _TRAILING_DANGLING.search(blob):
        signals.append("trailing_dangling_punct")
    if _TRAILING_INCOMPLETE_WORD.search(blob):
        signals.append("trailing_incomplete_word")
    if re.match(r"^(?:或|且|以及|并|和)\S{0,10}$", compact):
        signals.append("continuation_orphan")
    if not _balanced(blob):
        signals.append("unbalanced_brackets")
    if _ORDINAL_HEADING.match(blob) and not _STRONG_ACTION.search(re.sub(r"^第\S+[条章节篇]\s*", "", blob)):
        signals.append("ordinal_heading")
    if (_CHINESE_SECTION_HEADING.match(blob) or blob in _GENERIC_HEADINGS) and not _STRONG_ACTION.search(blob):
        signals.append("section_heading")
    if blob.lstrip().startswith("|"):
        signals.append("table_noise")
    if not _MOSTLY_PUNCT.search(blob):
        signals.append("no_cjk_content")
    if _TOC_DOT_PAGE.search(blob):
        compact_body = re.sub(r"[.…·\s\d]+$", "", compact)
        # 目录残行是短标题加省略点/页码；带完整句读的长正文即使以省略号收尾也不按目录行过滤。
        if len(compact_body) <= 30 and not re.search(r"[。；;！!？?]", compact_body):
            signals.append("toc_line")
    if len(_TOC_CHAPTERS.findall(blob)) >= 2 and len(blob) <= 80:
        signals.append("toc_line")
    if _table_header_fragment(blob):
        signals.append("table_header_fragment")
    # ISSUE-076 T02：无约束动作的极短残片升级——紧凑 ≤5（2～5 字纯名词短语，蓝图口径）、
    # 无强动作、无数字+单位量化特征、非★实质性条款；去掉旧 SERVICE 弱词豁免。
    # 评分点/list_point 的独立完整性判定（硬信号白名单）不受影响；
    # 6 字及以上名词短语（如「备份恢复演练」）不按本信号过滤。
    if (
        len(compact) <= 5
        and not _STRONG_ACTION.search(blob)
        and not _NUMBER_UNIT.search(blob)
        and "★" not in blob
    ):
        signals.append("short_no_action")
    if _DANGLING_ENUMERATION.search(blob) and not _STRONG_ACTION.search(blob):
        signals.append("dangling_enumeration")
    if _FORM_LABEL.match(blob):
        signals.append("form_label")
    if _is_personnel_format_fragment(blob):
        signals.append("format_table_fragment")
    if _FOOTNOTE.match(blob):
        signals.append("footnote")
    return signals


def is_fragment_text(text: str) -> bool:
    return bool(fragment_signals(text))


_SENTENCE_BOUNDARY_CHARS = "。；;！!？?|()（）[]【】<>《》 \t\r\n0123456789.．-—–"
# A number at the end of a fragment can be the start of a quantity,
# not a sentence boundary (e.g. "不少于2" -> "不少于2次。").
_TAIL_BOUNDARY_CHARS = "。；;！!？?|()（）[]【】<>《》.．"
_NEW_CLAUSE_START = re.compile(
    r"^(?:[★●○■]|\||第[0-9一二三四五六七八九十百千]+[条章节篇]|"
    r"[一二三四五六七八九十]+[、.．]|[（(][0-9一二三四五六七八九十]+[）)]|"
    r"\d+[、.．](?!\d)|\d+(?:\.\d+)+(?=[^\d.])|"
    r"[^。；;！？?：:|]{1,12}(?:要求|条款|标准|事项|说明|范围|资格|责任|义务|部分)[：:])"
)


# A line wrap is only soft when the text itself provides affirmative
# continuation evidence: an unfinished connective/verb, a following connective,
# or a quantity split from its unit. The absence of sentence punctuation alone
# is not sufficient; PDF tables frequently omit punctuation on complete rows.
_WRAP_OBJECT_TAIL = re.compile(
    r"(?:提供|提交|完成|执行|采用|配备|部署|覆盖|包含|包括|达到|符合|满足|制定|建立|实施|"
    r"出具|编写|确保|保证|承担|负责|支持|进行|需要|不得|必须|应当|须|应|需)$"
)
_WRAP_CONNECTOR_HEAD = re.compile(r"^(?:[，,、]|以及|并且|并|且|或者|或|及|和)")
_INDEPENDENT_ACTION_HEAD = re.compile(
    r"^(?:提供|提交|完成|执行|实施|配备|部署|出具|编写|制定|建立|采用|确保|保证|承担|必须|应当|不得)"
)
_WRAP_DEADLINE_TAIL = re.compile(
    rf"{_METRIC_NUM}(?:个?工作日|秒(?:钟)?|分钟|小时|天|日|周|个月|月|年)(?:以内|之内|内)$"
)
_WRAP_DEADLINE_ACTION_HEAD = re.compile(
    r"^(?:应当?|必须|须|需)?(?:响应|到场|到达|恢复|修复|处置|处理|解决|通知|反馈|登记|记录|确认|完成|提交|"
    r"提供|执行|实施|排除|排查|上报|启动|回访|联系|出具|交付|补齐|更换|落实|开展|进行|采取)"
)
_COMPLETE_DEADLINE_PREDICATE = re.compile(
    r"(?:控制|限制|限定|保持|维持|压缩|缩短|设置|设定)(?:在|为)$"
    r"|(?<!在)(?<!于)(?:不超过|不得超过|不大于|不高于|不长于|不迟于|上限为|最长为|为)$"
    r"|(?:时间|时限|期限|时长|周期|间隔|耗时|用时|工期|延迟)(?:应当?|必须|须|需)?在$"
)


def _open_deadline(text: str) -> bool:
    """A duration modifier awaits an action; a complete time predicate does not."""
    match = _WRAP_DEADLINE_TAIL.search(text)
    return bool(match and not _COMPLETE_DEADLINE_PREDICATE.search(text[:match.start()]))


def _positive_line_continuation(previous: str, current: str) -> bool:
    # Explicit dangling syntax outranks the next line's independent verb:
    # "完成巡检并\n提交记录" is a genuinely broken phrase.
    if _TRAILING_INCOMPLETE_WORD.search(previous) or _TRAILING_DANGLING.search(previous):
        return True
    # A quantified deadline ending in 内 is an unfinished time adverbial
    # when the following physical line supplies the required action. Do this
    # before the independent-action guard (which may match 提交/完成).
    if _open_deadline(previous) and _WRAP_DEADLINE_ACTION_HEAD.match(current):
        return True
    if _INDEPENDENT_ACTION_HEAD.match(current) or _BIDDER_OBLIGATION.match(current):
        return False
    quantity = re.search(r"\d+(?:\.\d+)?$", previous)
    if quantity and _NUMBER_UNIT.match(quantity.group() + current):
        return True
    return bool(
        _WRAP_OBJECT_TAIL.search(previous) or _WRAP_CONNECTOR_HEAD.match(current)
    )


def _truncation_source(page_text: str) -> str:
    """Preserve physical clause boundaries unless a PDF wrap has positive evidence."""
    source = ""
    previous = ""
    for line in str(page_text or "").splitlines():
        compact = _compact(line)
        if not compact:
            # An empty physical line is an explicit break, not a soft wrap.
            if source and not source.endswith("\n"):
                source += "\n"
            previous = ""
            continue
        if (source and previous and
                (previous[-1] in _TAIL_BOUNDARY_CHARS or previous.endswith(("：", ":"))
                 or _NEW_CLAUSE_START.match(compact)
                 or _ORDINAL_HEADING.match(previous) or _CHINESE_SECTION_HEADING.match(previous)
                 or previous in _GENERIC_HEADINGS
                 or not _positive_line_continuation(previous, compact))):
            source += "\n"
        source += compact
        previous = compact
    return source


def _match_needle(fragment: str) -> str:
    """条款抽取残句开头的编号噪音不参与原文定位，避免锚点落到编号中间。"""
    needle = _compact(fragment)
    if _WRAP_DEADLINE_TAIL.fullmatch(needle):
        # A bare quantified deadline is not a leading list number.
        return needle
    needle = re.sub(r"^[（(]\s*\d+\s*[）)]", "", needle)
    needle = re.sub(r"^\d+(?:\.\d+)*[、.．]?", "", needle)
    return needle.strip("()（）,，、;；:：|\\")


def source_truncation_signals(fragment: str, page_text: str) -> list[str]:
    """用所在页原文判断“缺头少尾”：抽取摘要若是原文长句中段，前后紧邻仍是中文/英文
    字母而非句读、编号或表格边界，就说明它不是独立要求，而是被截断的物理残句。
    该信号只触发回溯补全；补不上时才按残句过滤，避免误丢合法的短名词型技术范围项。
    """
    needle = _match_needle(fragment)
    source = _truncation_source(page_text)
    if not source:
        return []
    if _WRAP_DEADLINE_TAIL.fullmatch(needle):
        # Short deadline-only anchors can be recovered if unambiguous; never
        # use a repeated duration as evidence for an arbitrary action.
        if len(needle) < 4 or source.count(needle) != 1:
            return []
    elif len(needle) < 6:
        return []
    index = source.find(needle)
    if index < 0:
        return []
    before = source[index - 1] if index > 0 else ""
    after_index = index + len(needle)
    after = source[after_index] if after_index < len(source) else ""
    signals: list[str] = []
    if before and before not in _SENTENCE_BOUNDARY_CHARS and ("\u4e00" <= before <= "\u9fff" or before.isalpha()):
        signals.append("truncated_head")
    if (needle[-1] not in _TAIL_BOUNDARY_CHARS and after and after not in _SENTENCE_BOUNDARY_CHARS
            and ("\u4e00" <= after <= "\u9fff" or after.isalpha())):
        signals.append("truncated_tail")
    return signals


def non_tech_category(text: str) -> str:
    """命中非技术条款规则时返回类目；含明确技术义务/SLA 的混合句不被合同模板前缀误伤。"""
    blob = str(text or "")
    if not blob.strip():
        return ""
    if _INTEGRITY_BEHAVIOR.search(blob):
        if not _has_independent_service_duration(blob) and not (_has_technical_obligation(blob) and _BIDDER_OBLIGATION.search(blob)):
            return "integrity"
    for pattern, category in _NON_TECH_RULES:
        if pattern.search(blob):
            if _has_independent_service_duration(blob):
                # 时长实际限定服务期/工期：这是真实服务承诺，保留技术侧，
                # 让矩阵正常生成响应、R09 正常核验服务期承诺与负偏离（单一事实来源）。
                return ""
            if _has_technical_obligation(blob) and category in {"qualification", "business_or_packaging"}:
                return ""
            # 程序/报价混合条款豁免（Devin Review 清零）：同一句话同时承载投标人侧
            # 可执行技术义务时（故障恢复、响应时限、巡检、备份等），不得因「总价包干/程序办理」
            # 词整体吞掉技术义务；纯程序或纯报价句没有这些动作，仍按 procedure 分流。
            if (category == "procedure" and _has_executable_technical_obligation(blob)
                    and _BIDDER_OBLIGATION.search(blob)):
                return ""
            # 独立投标人技术义务豁免（终审复核）：廉洁/甲方义务/承诺类违约措辞若与投标人真实技术义务
            # 同句（如「投标人须在故障发生后30分钟内恢复服务，否则甲方有权解除合同」），
            # 技术义务部分必须进技术清单响应，不能因「解除合同」等违约措辞整体误分流。
            # 豁免前提是句中确有投标人侧义务动词，纯违约句、纯甲方义务句不受影响。
            if (category in {"integrity", "counterparty_duty", "commitment"}
                    and _has_technical_obligation(blob) and _BIDDER_OBLIGATION.search(blob)):
                return ""
            return category
    if "合同履行过程中" in blob and not _has_technical_obligation(blob):
        return "business_or_packaging"
    return ""


def row_non_tech_category(row: dict) -> str:
    """行级非技术判定：先复用 row_is_non_tech 既有标记，再跑分流规则。

    清洗后的 text 与原始 quote 必须同时参与判定：补全/压缩文本若丢失
    「廉政/商务程序」关键词，原始引文仍能兜底分流；反向也兼容只改写摘要的存量行。
    """
    source = row.get("source") or {}
    blob = " ".join(str(part or "") for part in (
        row.get("text"), row.get("extracted_summary"), row.get("quote"), source.get("quote"),
    ))
    if _has_independent_service_duration(blob):
        # 服务期/工期时长承诺优先于一切非技术标记（含存量 row_is_non_tech 付款关键词），
        # 保证清洗、矩阵响应与 R09 消费同一份生效范围判定。
        return ""
    category = non_tech_category(blob)
    if category:
        return category
    if row_is_non_tech(row):
        return "business_or_packaging"
    return ""


def row_excluded_from_technical(row: dict) -> bool:
    """落盘后的硬过滤：非技术或残句过滤条款不得参与技术目录挂载、偏离表与负偏离判定。

    存量项目可能已有旧版 `clause_cleaned` 标记但缺 `requirement_scope`；因此这里消费
    与技术清单一致的行级生效判定，而不是只看新字段是否存在。
    """
    if str(row.get("requirement_scope") or "") in EXCLUDED_SCOPES:
        return True
    if row.get("clause_fragment"):
        return True
    # ISSUE-069 T02：整条豁免（未要求驻场不含本条类）派生条款不参与技术挂载与偏离。
    if row.get("service_conditional_exempted"):
        return True
    return bool(row_non_tech_category(row))


# ---------------------------------------------------------------- 残句补全
def _sentence_spans(text: str) -> list[str]:
    """把页原文切成候选完整句/行，供残句回溯。"""
    spans: list[str] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        start = 0
        for match in _SENTENCE_END.finditer(line):
            piece = line[start:match.end()].strip()
            if piece:
                spans.append(piece)
            start = match.end()
        tail = line[start:].strip()
        if tail:
            spans.append(tail)
    return spans


def _number_tokens(text: str) -> list[str]:
    # `.5` 是完整小数字面量，不是数字 `5`；锚点与候选必须使用同一分词口径。
    return re.findall(r"\d+\.\d+|\.\d+|\d+", str(text or ""))


def _number_preserved(number: str, text: str) -> bool:
    # 只有数字之间的点才是小数点；句末英文句号不得让 `TLS 1.2.` 误判缺数字。
    return bool(re.search(r"(?<!\d)(?<!\d\.)" + re.escape(number) + r"(?!\d|\.\d)", str(text or "")))


def _anchor_integrity(candidate: str, fragment: str) -> bool:
    """最终裁剪后的补全句仍要保留原始锚点与锚点内全部数值。

    允许“抽取丢失数字”的模糊补全（锚点本身没有该数字），但锚点里已经出现的
    `0.5`、`2` 等时限/数量一个都不能在编号裁剪中丢失。
    """
    needle = _match_needle(fragment)
    if not needle:
        return True
    compact = _compact(candidate)
    if needle not in compact:
        alpha = re.sub(r"[\d.]+", "", needle)
        if len(alpha) < 4 or alpha not in re.sub(r"[\d.]+", "", compact):
            return False
    return all(_number_preserved(number, compact) for number in _number_tokens(needle))


def _finalize_completion(candidate: str, fragment: str) -> str:
    cleaned = str(candidate or "").strip()
    if not _valid_completion(cleaned, fragment) or not _anchor_integrity(cleaned, fragment):
        return ""
    return cleaned


def _valid_completion(candidate: str, fragment: str) -> bool:
    blob = str(candidate or "").strip()
    if not blob or blob == str(fragment or "").strip():
        return False
    compact = _compact(blob)
    if len(compact) < 6 or len(blob) > 200:
        return False
    if len(compact) < len(_compact(fragment)) + 2 and not _SENTENCE_END.search(blob[-2:]):
        return False
    # 合同模板里的交叉引用/待填空白不是可响应的独立技术要求。
    if "见服务方案" in blob and not _STRONG_ACTION.search(re.sub(r"（[^）]*）|\([^)]*\)", "", blob)):
        return False
    if re.search(r"包括：[，,]?共计\s*个单位", blob):
        return False
    if not _balanced(blob):
        return False
    signals = fragment_signals(blob)
    hard = {"leading_broken_punct", "trailing_dangling_punct", "unbalanced_brackets", "table_noise",
            "form_label", "footnote"}
    sentence_closed = bool(_SENTENCE_END.search(blob[-2:]))
    return not any(
        signal in hard and not (signal == "trailing_dangling_punct" and sentence_closed)
        for signal in signals
    )


def _probes(needle: str) -> list[str]:
    """跨行锚定探针：完整针 + 首尾短针，覆盖碎句被换行截断的场景。"""
    probes = [needle]
    for size in (6, 4):
        if len(needle) > size:
            probes.extend([needle[:size], needle[-size:]])
    return [probe for probe in dict.fromkeys(probes) if len(probe) >= 2]


def _best_span(fragment: str, source_text: str, *, min_needle: int = 2) -> str:
    needle = _compact(fragment).strip("()（）,，、;；:：|")
    if len(needle) < min_needle:
        # 超短残句（如「三年」）只在全页唯一命中时可回溯：多句命中属于歧义，宁丢弃不编造。
        if len(needle) < 2:
            return ""
        hits = [span for span in _sentence_spans(source_text) if needle in _compact(span)]
        hits = [span for span in hits if _valid_completion(span, fragment)]
        if len(hits) != 1:
            return ""
        cleaned = _clean_completion_prefix(hits[0].strip()) or hits[0].strip()
        cleaned = _finalize_completion(cleaned, fragment)
        return "" if not cleaned or _compact(cleaned) == _compact(fragment) else cleaned
    best = ""
    spans = _sentence_spans(source_text)
    lines = str(source_text or "").splitlines()
    for span in spans:
        if needle in _compact(span) and _valid_completion(span, fragment):
            if not best or len(span) < len(best):
                best = span.strip()
    if best:
        cleaned = _clean_completion_prefix(best) or best
        cleaned = _finalize_completion(cleaned, fragment)
        return "" if not cleaned or _compact(cleaned) == _compact(fragment) else cleaned
    # 跨行拼接：残句常因换行/分页被截断（针本身可能跨行断开），
    # 按最小窗口扫描至多 4 行拼接，要求合并后包含完整针且通过完整性校验。
    # 序号标题（「第一条 服务内容与范围」类）本身就是完整一行，不是被截断的句子；
    # 跨行拼接只会把标题与下一条无关内容粘成拼接句——禁止（ISSUE-060）。
    if _ORDINAL_HEADING.match(str(fragment or "").strip()):
        return ""
    stripped = [line.strip() for line in lines if line.strip()]
    alpha = re.sub(r"[\d.]+", "", needle)
    fuzzy = len(needle) >= 6 and len(alpha) >= 4
    for width in range(1, 5):
        for start in range(0, len(stripped)):
            merged = "".join(stripped[start:start + width]).strip()
            if len(merged) > 200:
                continue
            compacted = _compact(merged)
            hit = needle in compacted
            if not hit and fuzzy:
                # 抽取丢失数字/小数点的残句：去数字后按字母针匹配（如 ¥5000元 ↔ ¥元）。
                hit = alpha in re.sub(r"[\d.]+", "", compacted)
            if hit and _valid_completion(merged, fragment):
                cleaned = _finalize_completion(_clean_completion_prefix(merged[:200]), fragment)
                if cleaned and _compact(cleaned) != _compact(fragment):
                    return cleaned
    return ""


_COMPLETION_PREFIX = re.compile(
    r"^\s*(?:\d+\s*\|\s*|\|\s*|（\s*[0-9一二三四五六七八九十]+\s*）\s*|"
    r"\(\s*\d+\s*\)\s*|\d+(?:\.\d+)+[、.．]?\s*|[0-9一二三四五六七八九十]+[、.．]\s*)+\s*[，,、]?\s*"
)


def _clean_completion_prefix(text: str) -> str:
    """补全句首的表格序号/列表编号（`3 |`、`（二）`）剥掉，不带进条款正文。"""
    return _COMPLETION_PREFIX.sub("", str(text or "").strip()).strip()


def _completion_by_anchor(fragment: str, source_text: str) -> str:
    """按紧凑原文位置补全：优先从残句前最近的条款编号/句读边界起，截取到下一个句末。
    该行式扫描跨不过 PDF 换行（如「维护培\\n训等。」），紧凑锚定可以；只引用原文，不编造。
    """
    needle = _match_needle(fragment)
    source = _compact(source_text)
    if len(needle) < 4 or not source:
        return ""
    candidates: list[str] = []
    start_search = 0
    while True:
        index = source.find(needle, start_search)
        if index < 0:
            break
        start_search = index + 1
        left_boundary = max(0, index - 140)
        prefix = source[left_boundary:index]
        start = left_boundary
        # 最近的条款编号（（6）/6.1/3、）比句读更精确，可避开「第六条 服务承诺」这类章名。
        markers = list(re.finditer(r"(?:（\s*\d+\s*）|\(\s*\d+\s*\)|\d+\.\d+(?:\.\d+)*|\d+[、.．])", prefix))
        if markers:
            start = left_boundary + markers[-1].start()
        else:
            sentence_starts = [left_boundary + match.end() for match in re.finditer(r"[。；;！!？?：:]", prefix)]
            if sentence_starts:
                start = sentence_starts[-1]
        # 编号/句读到残句之间若只是「运维服务范围」「对招标人的纪律要求」这类章名，
        # 从残句本身开始取，不把标题拼进条款正文。
        gap = re.sub(r"[\d.．、\s]+", "", source[start:index])
        if 0 < len(gap) <= 24 and not _STRONG_ACTION.search(gap):
            start = index
        tail_start = index + len(needle)
        # 残句在右括号前被截断时，右括号本身就是原句边界；继续扫到下一个句号会把
        # 下一条编号条款也吃进来，随后被编号清理误裁成无关句（如驻场值守残句误补成故障修复）。
        closing = None
        if str(fragment or "").count("（") > str(fragment or "").count("）"):
            closing = re.search(r"[）)]", source[tail_start:tail_start + 30])
        if closing:
            end = tail_start + closing.end()
        else:
            end_match = re.search(r"[。；;！!？?]", source[tail_start:])
            end = tail_start + end_match.end() if end_match else min(len(source), tail_start + 90)
        candidate = source[start:end]
        cleaned = _clean_completion_prefix(candidate).strip()
        actor = re.search(r"招标人不得|招标人应|投标人不得|投标人应|乙方|甲方|服务方|我方", cleaned)
        if actor and actor.start() > 0:
            prefix = cleaned[:actor.start()]
            # 只剥明确的章名/标题残渣；句首本来就是责任主体时绝不继续向后找「甲方」，
            # 否则会把「乙方须保证遵守」误裁掉并破坏锚点完整性。
            if len(prefix) <= 24 and re.search(r"第|条|章|服务承诺|服务范围|权利|义务|纪律要求", prefix):
                cleaned = cleaned[actor.start():].strip()
        # 条款编号剥离后仍可能带上一级章名（如「第六条乙方服务承诺6.4」），只裁
        # 句首附近、确实处在编号边界的条款号；`0.5小时` 这类正文小数绝不是编号。
        trailing_marker = list(re.finditer(r"\d+\.\d+(?:\.\d+)*", cleaned[:24]))
        clause_markers = []
        for marker in trailing_marker:
            token = marker.group(0)
            previous = cleaned[marker.start() - 1] if marker.start() else ""
            following = cleaned[marker.end():marker.end() + 2]
            numeric_quantity = token.startswith("0.") or previous in "后内约共达超少高低长宽深近仅" or following.startswith(("小时", "分钟", "天", "日", "月", "年", "%", "％"))
            prefix = cleaned[:marker.start()]
            heading_like = not _SENTENCE_END.search(prefix) and any("一" <= char <= "鿿" for char in prefix)
            if not numeric_quantity and marker.start() <= 16 and heading_like:
                clause_markers.append(marker)
        if clause_markers and clause_markers[-1].end() < len(cleaned):
            tail = cleaned[clause_markers[-1].end():].strip()
            if tail:
                cleaned = tail
        finalized = _finalize_completion(cleaned, fragment)
        if finalized and _compact(finalized) != _compact(fragment):
            candidates.append(finalized)
    if not candidates:
        return ""
    return sorted(candidates, key=lambda item: (not bool(_SENTENCE_END.search(item[-2:])), len(item)))[0]


def complete_fragment_text(fragment: str, quote: str, page_text: str) -> str:
    """残句补全：先用 quote 原文（同源行，锚定可靠），再回溯所在页原文（推测性更强，
    要求更长的锚针防止误拼）。取不到完整句返回空串，不编造。

    序号标题类残句（ordinal_heading，如「第一条 服务内容与范围」）的跨行拼接在
    _best_span 内被禁用：它本身就是完整的一行标题而不是被截断的句子，
    拼接下一行只会编出弗兰肯斯坦句——宁过滤不编造（ISSUE-060）。"""
    if _open_deadline(_compact(fragment)):
        # The positive continuation detector establishes hard vs. soft line
        # boundaries. Limit deadline recovery to that logical source line so
        # a neighbouring unpunctuated requirement cannot leak into the result.
        needle = _match_needle(fragment)

        def deadline_completion(source_text: str) -> str:
            candidates = set()
            for logical_line in _truncation_source(source_text).splitlines():
                if needle not in logical_line:
                    continue
                completed = _completion_by_anchor(fragment, logical_line)
                if not completed:
                    continue
                compact = _compact(completed)
                index = compact.find(needle)
                if index >= 0 and _WRAP_DEADLINE_ACTION_HEAD.match(compact[index + len(needle):]):
                    candidates.add(completed)
            return next(iter(candidates)) if len(candidates) == 1 else ""

        return deadline_completion(str(quote or "")) or deadline_completion(str(page_text or ""))

    quote_completed = _best_span(fragment, str(quote or ""), min_needle=2)
    if quote_completed:
        return quote_completed
    anchored = _completion_by_anchor(fragment, str(page_text or ""))
    if anchored:
        return anchored
    needle = _match_needle(fragment)
    if needle and len(needle) >= 4 and needle in _compact(str(page_text or "")):
        # 原文命中但语义校验拒绝（交叉引用/合同空白等）时，不用模糊匹配拼无关句冒充补全。
        return ""
    return _best_span(fragment, str(page_text or ""), min_needle=4)


# ---------------------------------------------------------------- 行级清洗与审计
# 矩阵响应只可能来自系统检索拟写（公开接口不接受手写正文），这些来源的判断在被分流行上
# 属于「本来就不该存在」的假数据：合规检查（R09/R37 等）直接扫 deviation_type/响应文本，
# 不清理会把早已排除的商务/碎片条款继续当负偏离阻断导出（重庆中烟假负偏离根因之一）。
_SYSTEM_JUDGMENT_ORIGINS = frozenset({"history", "retrieval_failed", "draft_failed", "no_evidence", ""})


def clear_stale_judgment_fields(row: dict) -> bool:
    """行被技术分流排除后，就地清掉系统生成的矩阵判断（响应/偏离）；返回是否有改动。

    矩阵响应只可能来自系统检索拟写（公开接口不接受手写正文）。被分流行上的这类判断属于
    「本来就不该存在」的假数据：合规检查（R09/R37 等）直接扫 deviation_type/响应文本，
    不清理会把早已排除的商务/碎片条款继续当负偏离阻断导出（重庆中烟假负偏离根因之一）。
    只清系统来源（response_origin ∈ history/retrieval_failed/draft_failed/no_evidence 或空）；
    人工接管（已编辑/已确认）的行不动，由人工负责。
    """
    if not row_excluded_from_technical(row):
        return False
    if row.get("manually_edited") or row.get("status") == "confirmed":
        return False
    if not any(row.get(key) for key in ("response", "response_type", "deviation_type")):
        return False
    origin = str(row.get("response_origin") or "")
    if origin not in _SYSTEM_JUDGMENT_ORIGINS:
        return False
    row.update(response="", response_type=None, deviation_type=None, deviation_reason="",
               response_origin="", history_filename="", history_quote="")
    return True


def _page_text_for(workflow: dict, row: dict) -> str:
    source = row.get("source") or {}
    file_id = str(source.get("file_id") or "")
    if not file_id:
        return ""
    record = (workflow.get("files") or {}).get(file_id) or {}
    pages = record.get("pages") or []
    try:
        page = int(source.get("page") or row.get("page") or 0)
    except (TypeError, ValueError):
        page = 0
    if 1 <= page <= len(pages):
        # 抽取页锚在跨页/续表边界常漂移一页；补全只读原文，拼接相邻页比单页更稳。
        parts: list[str] = []
        for number in range(max(1, page - 1), min(len(pages), page + 1) + 1):
            entry = pages[number - 1]
            parts.append(entry if isinstance(entry, str) else str(entry.get("text") or ""))
        return "\n".join(part for part in parts if part)
    return "\n".join((page if isinstance(page, str) else str(page.get("text") or "")) for page in pages)


def _heading_has_inline_content(fragment: str, page_text: str) -> bool:
    """序号标题若与正文在同一行（第一条 服务内容与范围：提供……），允许行内补全；
    若标题独占一行，则不能用下一行拼出伪条款。"""
    needle = str(fragment or "").strip()
    if not needle:
        return False
    flexible = re.compile(r"\s*".join(re.escape(ch) for ch in needle)) if needle else None
    for line in str(page_text or "").splitlines():
        index = line.find(needle)
        end = index + len(needle) if index >= 0 else -1
        if index < 0 and flexible is not None:
            matched = flexible.search(line)
            if matched:
                index, end = matched.start(), matched.end()
        if index < 0:
            continue
        raw_tail = line[end:]
        if not raw_tail.lstrip().startswith(("：", ":")):
            continue
        tail = raw_tail.strip(" ：:，,、")
        if len(_compact(tail)) >= 4 and _ACTION_WORD.search(tail):
            return True
    return False


_SCORING_POINT_HARD_SIGNALS = frozenset({
    "empty", "leading_broken_punct", "trailing_dangling_punct", "trailing_incomplete_word",
    "unbalanced_brackets", "table_noise", "no_cjk_content", "format_table_fragment", "toc_line",
})


def _valid_scoring_point_row(row: dict) -> bool:
    """评分表有效得分要点：来源页/引文与 score_item 元数据齐备。
    总分代表行必须有 score；score_point=True 的无分值业务要点同样豁免。
    这类要点常是「项目组织」等名词短语；短和无动词不是残句证据。"""
    if row.get("section_kind") != "scoring":
        return False
    if not str(row.get("score_item") or "").strip():
        return False
    if not isinstance(row.get("score"), (int, float)) and row.get("score_point") is not True:
        return False
    source = row.get("source") or {}
    return bool(str(source.get("quote") or "").strip() or source.get("page"))


def _scoring_point_signals(row: dict, text: str) -> list[str]:
    if not _valid_scoring_point_row(row):
        return []
    return [signal for signal in fragment_signals(text) if signal in _SCORING_POINT_HARD_SIGNALS]


def _fragment_basis(row: dict) -> str:
    """重洗时优先用首次抽取的原始碎片；已补全 text 不再作为锚点继续二次扩张。"""
    return str(row.get("source_fragment") or row.get("raw_export_text") or row.get("text") or "").strip()


def clean_requirement_row(row: dict, page_text: str = "") -> dict[str, Any]:
    """单条技术条款清洗。幂等；不改动人工已改/已确认条款的正文，只做范围标记。

    返回落盘字段补丁：scope 分流、残句补全结果或过滤原因。
    """
    patch: dict[str, Any] = {"clause_cleaned": True}
    text = collapse_cjk_spaces(str(row.get("text") or "").strip())
    locked = bool(row.get("manually_edited")) or row.get("status") == "confirmed"
    if text != str(row.get("text") or "").strip() and not locked:
        patch["text"] = text
    category = row_non_tech_category({**row, "text": text})
    anchor = (row.get("source") or {}).get("requirement_anchor")
    # A validated full source obligation should not be completed from the
    # following independent PDF row just because the source omitted punctuation.
    # Still apply business/eligibility routing, and never trust stale spans.
    if isinstance(anchor, dict) and page_text and isinstance(anchor.get("start"), int) and isinstance(anchor.get("end"), int):
        start, end = anchor["start"], anchor["end"]
        if 0 <= start < end <= len(page_text) and page_text[start:end] == anchor.get("quote") and text == collapse_cjk_spaces(str(anchor.get("text") or "")):
            if anchor.get("volume") == "business":
                category = category or "business_or_packaging"
            patch.update(requirement_scope=SCOPE_NON_TECHNICAL if category else SCOPE_TECHNICAL,
                         non_tech_category=category, fragment_reason="", clause_fragment=False)
            return patch
    signals = fragment_signals(text)
    source_signals = source_truncation_signals(text, page_text)
    for signal in source_signals:
        if signal not in signals:
            signals.append(signal)
    if "short_no_action" in signals:
        # Validate the original enumeration instead of trusting a stored flag.
        from icg.domain.technical_clause_extract import split_subjective
        quote = str((row.get("source") or {}).get("quote") or "")
        if text in split_subjective(quote):
            signals.remove("short_no_action")
    if _valid_scoring_point_row(row):
        # 评分点采用独立完整性判定：名词短语（如「项目组织」）是合法得分要点，
        # 只有断 punctuation/括号/表格噪声等硬碎片信号才允许进入补全或过滤。
        signals = [signal for signal in signals if signal in _SCORING_POINT_HARD_SIGNALS]
    if len(row.get("sources") or []) > 1 and row.get("extract_source") != "regex_patch":
        # 枚举要点与多处原文互证的独立编号事项原则上是独立响应事项；但 2～5 字纯架构/方式名词或泛动词短语
        # （无数量、无宾语、无评分属性）仍是清单残片，不享受白名单豁免。
        signals = [signal for signal in signals if signal in _SCORING_POINT_HARD_SIGNALS]
    if (row.get("list_point") or len(row.get("sources") or []) > 1) and not _valid_scoring_point_row(row):
        # 弱枚举片段无需强动作白名单，也不能因多源引用而被保留。
        compact_text = _compact(text)
        if 2 <= len(compact_text) <= 5 and re.fullmatch(
            r"(?:采用|支持)?(?:数据库|中间件|现场支持|远程支持|架构|方式|平台)", compact_text,
        ):
            if "short_no_action" not in signals:
                signals.append("short_no_action")
    if category and not signals:
        patch["requirement_scope"] = SCOPE_NON_TECHNICAL
        patch["non_tech_category"] = category
        patch["fragment_reason"] = ""
        return patch
    if not signals:
        patch["requirement_scope"] = SCOPE_TECHNICAL
        patch["non_tech_category"] = ""
        patch["fragment_reason"] = ""
        patch["clause_fragment"] = False
        return patch
    if locked:
        # 人工已经接管正文：不重写不丢弃，只留审计标记，由人工决定取舍。
        patch["requirement_scope"] = row.get("requirement_scope") or SCOPE_TECHNICAL
        patch["fragment_reason"] = ""
        return patch
    quote = str((row.get("source") or {}).get("quote") or "")
    # 章节/标题残句不是被截断的要求句：宁过滤，不用下一行原文拼出伪条款。
    heading_only = any(signal in signals for signal in ("ordinal_heading", "section_heading"))
    if heading_only and _heading_has_inline_content(text, page_text):
        heading_only = False
    completed = "" if heading_only else complete_fragment_text(text, quote, page_text)
    if completed:
        completed_category = non_tech_category(completed) or category
        patch["source_fragment"] = text
        patch["text"] = completed
        summary = str(row.get("extracted_summary") or "").strip()
        if not summary or summary == text:
            patch["extracted_summary"] = completed[:80]
        patch["fragment_completed"] = True
        patch["fragment_reason"] = ""
        patch["clause_fragment"] = False
        if completed_category:
            # 补全后才暴露完整语境：资格/格式/商务条款仍归非技术，不能借补全混回技术清单。
            patch["requirement_scope"] = SCOPE_NON_TECHNICAL
            patch["non_tech_category"] = completed_category
        else:
            patch["requirement_scope"] = SCOPE_TECHNICAL
            patch["non_tech_category"] = ""
        return patch
    if category:
        # 非技术条款即使是残句，也归入非技术查阅区；fragment_reason 保留供审计解释。
        patch["requirement_scope"] = SCOPE_NON_TECHNICAL
        patch["non_tech_category"] = category
        patch["clause_fragment"] = True
        patch["fragment_completed"] = False
        patch["fragment_reason"] = "+".join(signals)
        return patch
    patch["requirement_scope"] = SCOPE_FRAGMENT
    patch["clause_fragment"] = True
    patch["fragment_completed"] = False
    patch["fragment_reason"] = "+".join(signals)
    return patch


def _compact_key(text: str) -> str:
    return re.sub(r"[\s，,、；;。()（）:：|★]+", "", str(text or ""))


def _row_independent_scoring_or_redline(row: dict) -> bool:
    """带独立评分属性或红线属性的条款：即使文本近乎包含，也不许并入其他条款——
    它们的评分点/废标约束必须独立挂载与核验，合并会让评分点或红线凭空消失。"""
    if row.get("score_item") or row.get("section_kind") == "scoring" or isinstance(row.get("score"), (int, float)):
        return True
    return bool(
        row.get("clause_role") == "rejection_constraint"
        or row.get("requirement_type") == "rejection_item"
        or row.get("is_rejection_criterion")
    )


def _merge_position_compatible(short_row: dict, long_row: dict) -> bool:
    """子串合并前核对原文位置：两条都来自带页码的原文且页码不同，
    说明它们出自招标文件不同位置，「文本相似」更可能是两条独立要求而非同句衍生，不得合并。
    任一方缺页码时不据此拦截（残句补全链路可能缺页），交由长度比与包含关系把关。"""
    short_anchor = (short_row.get("source") or {}).get("requirement_anchor")
    long_anchor = (long_row.get("source") or {}).get("requirement_anchor")
    if short_anchor or long_anchor:
        # Independent explicit source rows cannot be collapsed into nearby
        # clauses by a semantic substring heuristic.
        return bool(short_anchor and long_anchor and short_anchor.get("id") == long_anchor.get("id"))
    short_page = (short_row.get("source") or {}).get("page") or short_row.get("page")
    long_page = (long_row.get("source") or {}).get("page") or long_row.get("page")
    if short_page and long_page and short_page != long_page:
        return False
    return True


def _ensure_merge_primary(primary: dict) -> None:
    """近重复清洗合并与正式 merge 通道使用同一主条目契约。"""
    primary["merge_status"] = "primary"
    primary.setdefault("merged_ids", [])
    sources = primary.setdefault("sources", [])
    if not any(str(item.get("requirement_id") or "") == str(primary.get("id") or "") for item in sources):
        sources.insert(0, {**(primary.get("source") or {}), "requirement_id": primary.get("id"), "own": True})


def _attach_near_duplicate(primary: dict, member: dict, now: str) -> None:
    _ensure_merge_primary(primary)
    member["pre_merge"] = member.get("pre_merge") or {
        "status": member.get("status") or "pending",
        "reason": member.get("reason") or "",
    }
    member.update(
        merge_status="merged",
        merged_into=primary["id"],
        status="rejected",
        reason=f"已并入「{str(primary.get('text') or '')[:40]}」（近似重复抽取，来源已挂到主条目）。",
        merged_at=now,
    )
    if member["id"] not in primary["merged_ids"]:
        primary["merged_ids"].append(member["id"])
    sources = primary.setdefault("sources", [])
    if not any(str(item.get("requirement_id") or "") == str(member.get("id") or "") for item in sources):
        sources.append({**(member.get("source") or {}), "requirement_id": member.get("id"), "own": False,
                        "text": member.get("text", "")})


def merge_near_duplicates(workflow: dict, audit: dict[str, Any]) -> int:
    """合并同一原文句衍生的近重复对（实证 T-61/T-62、T-80/T-81、T-07/T-56）：
    同一文件内一条条款的紧凑文本完整包含另一条（且短条长度 ≥8、长度比 ≥0.4，防止
    「中间件」类合法短项被误并），短条标记 merged_into 指向完整句，保留长条。
    合并前核对原文位置、评分属性与红线属性：不同来源页或带独立评分/红线的条款绝不误并。"""
    rows = [
        row for row in (workflow.get("requirements") or {}).values()
        if isinstance(row, dict) and row.get("technical_clause") and not row.get("merged_into")
        and not row.get("manually_edited") and row.get("status") != "rejected"
    ]
    by_file: dict[str, list[dict]] = {}
    for row in rows:
        file_id = str((row.get("source") or {}).get("file_id") or "")
        by_file.setdefault(file_id, []).append(row)
    merged_count = 0
    for file_rows in by_file.values():
        keyed = []
        for row in file_rows:
            key = _compact_key(row.get("text") or "")
            if len(key) >= 8:
                keyed.append((key, row))
        keyed.sort(key=lambda item: len(item[0]))
        for index, (short_key, short_row) in enumerate(keyed):
            if short_row.get("merged_into"):
                continue
            for long_key, long_row in keyed[index + 1:]:
                if long_row is short_row or long_row.get("merged_into"):
                    continue
                if short_key == long_key or len(short_key) / max(1, len(long_key)) < 0.4:
                    continue
                if _row_independent_scoring_or_redline(short_row) or _row_independent_scoring_or_redline(long_row):
                    continue
                if not _merge_position_compatible(short_row, long_row):
                    continue
                if short_key in long_key:
                    _attach_near_duplicate(long_row, short_row, datetime.now(timezone.utc).isoformat())
                    short_row["merge_reason"] = "near_duplicate_substring"
                    merged_count += 1
                    audit.setdefault("near_duplicates", []).append({
                        "merged": short_row.get("id"), "kept": long_row.get("id"),
                        "text": str(short_row.get("text") or "")[:80],
                    })
                    break
    return merged_count


def _format_zone_pages_map(workflow: dict) -> dict[str, tuple[list[str], list]]:
    """按文件计算格式/样表区精确区间缓存，供清洗时重分流存量条款（ISSUE-079）。"""
    from icg.domain.technical_clause_extract import format_zone_offsets
    out: dict[str, tuple[list[str], list]] = {}
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        pages: list[str] = []
        for page in record.get("pages") or []:
            pages.append(page if isinstance(page, str) else str((page or {}).get("text") or ""))
        if not pages:
            continue
        offsets = format_zone_offsets(pages)
        if any(offsets):
            out[str(record.get("id") or "")] = (pages, offsets)
    return out


def _row_in_format_zone(row: dict, zone_map: dict) -> bool:
    if not zone_map:
        return False
    from icg.domain.technical_clause_extract import quote_in_format_zone
    source = row.get("source") or {}
    file_id = str(source.get("file_id") or "")
    if file_id not in zone_map:
        return False
    pages, offsets = zone_map[file_id]
    try:
        page = int(source.get("page") or row.get("page") or 0)
    except (TypeError, ValueError):
        return False
    quote = str(source.get("quote") or row.get("source_fragment") or row.get("text") or "")
    return quote_in_format_zone(pages, page, quote, offsets)


def clean_technical_requirements(workflow: dict) -> dict[str, Any]:
    """工作流级清洗：技术条款逐条分流。audit 落盘 workflow['technical_clause_cleaning'] 供查阅。

    已清洗（clause_cleaned）且未人工变更的行跳过；幂等可重跑。
    """
    requirements = workflow.get("requirements") or {}
    audit: dict[str, Any] = {"checked": 0, "completed": [], "filtered": [], "non_technical": []}
    zone_map = _format_zone_pages_map(workflow)
    for row in requirements.values():
        if not isinstance(row, dict) or not row.get("technical_clause") or row.get("merged_into"):
            continue
        if row.get("clause_cleaned") and not row.get("manually_edited"):
            # 已清洗行也要补做系统判断清理：覆盖旧版本清洗（无清理逻辑）留下的假负偏离。
            # 但早期目录重跑快照漏带 files 原文页时，碎片可能在“无原文可补”的环境下被永久过滤；
            # 现在若能取到原文页，允许用首次碎片重新清洗一次。无法补全仍保持过滤，绝不编造。
            page_text = _page_text_for(workflow, row)
            if row.get("clause_fragment") and not row.get("fragment_completed") and page_text:
                basis = _fragment_basis(row)
                probe = dict(row)
                probe["text"] = basis
                patch = clean_requirement_row(probe, page_text)
                if patch.get("fragment_completed") or patch.get("requirement_scope") != row.get("requirement_scope"):
                    row.update(patch)
                    clear_stale_judgment_fields(row)
                    audit["checked"] += 1
            else:
                clear_stale_judgment_fields(row)
            _collect_audit(audit, row)
            continue
        page_text = _page_text_for(workflow, row)
        patch = clean_requirement_row(row, page_text)
        row.update(patch)
        # ISSUE-079：存量条款引文落在格式/样表区时重分流为非技术（format_sample），
        # 样表占位数值不是正式需求，不得留在技术卷参与挂载与写作。人工接管行不动。
        if (
            not row.get("manually_edited") and row.get("status") != "confirmed"
            and not row.get("merged_into") and _row_in_format_zone(row, zone_map)
            and str(row.get("requirement_scope") or "") not in EXCLUDED_SCOPES
        ):
            row["requirement_scope"] = SCOPE_NON_TECHNICAL
            row["non_tech_category"] = "format_sample"
            row["clause_cleaned"] = True
        # 分流排除落定后立刻清掉遗留系统矩阵判断，假负偏离不得存活到合规扫描。
        clear_stale_judgment_fields(row)
        audit["checked"] += 1
        _collect_audit(audit, row)
    merge_near_duplicates(workflow, audit)
    workflow["technical_clause_cleaning"] = audit
    return audit


def _audit_sample(row: dict) -> dict[str, Any]:
    source = row.get("source") or {}
    return {
        "requirement_id": row.get("id"),
        "text": str(row.get("text") or "")[:120],
        "page": source.get("page") or row.get("page"),
    }


def _collect_audit(audit: dict[str, Any], row: dict) -> None:
    scope = str(row.get("requirement_scope") or "")
    sample = _audit_sample(row)
    if row.get("fragment_completed"):
        if sample not in audit["completed"]:
            audit["completed"].append(sample)
    if scope == SCOPE_NON_TECHNICAL:
        entry = {**sample, "category": row.get("non_tech_category") or ""}
        if entry not in audit["non_technical"]:
            audit["non_technical"].append(entry)
    elif scope == SCOPE_FRAGMENT:
        entry = {**sample, "reason": row.get("fragment_reason") or ""}
        if entry not in audit["filtered"]:
            audit["filtered"].append(entry)
