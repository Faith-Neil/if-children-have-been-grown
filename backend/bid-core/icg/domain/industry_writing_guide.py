"""离线静态通用行业写作指南（ISSUE-079）。

为什么有这个文件：技术标写作需要按行业给出差异化的工程术语风格、典型交付物
与章节实操要求。生产环境无公网 DNS，严禁外网请求，因此本模块为仓库内纯静态
通用配置——只按关键词形态匹配行业类别，不含任何样本甲方/项目/厂商专名。

它解决什么问题：为分节写作上下文提供行业维度的写作硬抓手（写什么样的工程动作、
交付什么单据、用什么术语层级），替代空泛的 AI 八股表达。
"""
from __future__ import annotations

import re

# 行业类别判定关键词：全部跨行业通用，按招标文本关键词形态匹配。
# ISSUE-080：不再“先命中先采用”，而是按关键词命中数与行业区分度权重计算置信度。
_INDUSTRY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("it_ops", (
        "运维", "巡检", "故障响应", "驻场", "数据库", "中间件", "服务器", "网络设备",
        "系统集成", "机房", "云平台", "虚拟化", "备份恢复", "监控系统", "漏洞扫描",
        "等保", "信息系统", "应用系统", "国产化", "迁移实施",
    )),
    ("software_dev", (
        "软件开发", "系统开发", "平台建设", "功能模块", "接口开发", "需求分析",
        "迭代开发", "代码评审", "单元测试", "版本发布", "微服务", "中台",
    )),
    ("medical", (
        "医院", "医疗", "病区", "门诊", "住院", "临床", "医技", "药事", "护理",
        "患者", "诊疗",
    )),
    ("construction", (
        "施工", "土建", "安装工程", "市政", "路桥", "监理", "竣工验收", "工程量清单",
        "图纸会审", "桩基", "混凝土",
    )),
    ("manufacturing", (
        "生产线", "车间", "工艺", "数控", "装配", "质检", "物料", "精益", "设备点检",
    )),
    ("logistics", (
        "仓储", "配送", "运输", "供应链", "冷链", "分拣", "承运", "干线",
    )),
]

# 每个行业类别的写作指南：术语风格、典型交付物、章节实操要求。
# 所有内容面向"工程动作—量化阈值—岗位责任—交付单据"四要素，供写作 Prompt 引用。
_INDUSTRY_GUIDES: dict[str, dict[str, object]] = {
    "it_ops": {
        "terminology": "使用运维工程术语：巡检项/阈值/告警级别/工单/变更单/值守/割接窗口/回退预案/根因分析",
        "deliverables": [
            "巡检记录表（含巡检项、实测值、阈值、判定结果）",
            "故障工单（含响应时间、到场时间、恢复时间、根因分类）",
            "变更单与割接方案（含回退步骤）",
            "月度/季度服务报告",
            "备份验证记录",
        ],
        "section_practices": [
            "巡检章节必须写清巡检对象、巡检项、执行频率、量化阈值与异常升级路径",
            "故障章节必须按故障级别给出响应/到场/恢复时限矩阵与升级机制",
            "备份章节必须写清备份类型、周期、保留策略与恢复演练频次",
            "安全章节必须落实账号权限、日志留存期限、漏洞修复时限",
        ],
    },
    "software_dev": {
        "terminology": "使用软件工程术语：需求条目化/原型确认/迭代计划/接口契约/联调/验收测试/缺陷分级",
        "deliverables": ["需求规格说明书", "概要/详细设计文档", "测试报告", "部署手册", "用户操作手册"],
        "section_practices": [
            "实施章节必须给出里程碑划分与每期交付物清单",
            "质量章节必须写清代码评审、测试层级与缺陷闭环时限",
        ],
    },
    "medical": {
        "terminology": "使用医疗服务术语：服务对象/服务流程/质控指标/不良事件上报/满意度回访",
        "deliverables": ["服务质控记录", "不良事件报告", "满意度调查报告", "培训记录"],
        "section_practices": ["服务方案必须对齐诊疗流程节点与患者安全目标"],
    },
    "construction": {
        "terminology": "使用工程管理术语：工序/检验批/隐蔽验收/旁站/进度横道图/安全交底",
        "deliverables": ["施工组织设计", "进度计划", "隐蔽验收记录", "安全检查记录"],
        "section_practices": ["进度章节必须给出关键线路与资源配备", "质量章节必须写清检验批划分与验收标准"],
    },
    "manufacturing": {
        "terminology": "使用生产管理术语：节拍/良率/点检/防错/追溯/批次管理",
        "deliverables": ["点检记录", "首件检验报告", "追溯台账"],
        "section_practices": ["方案必须落实到具体产线、设备与质量控制点"],
    },
    "logistics": {
        "terminology": "使用物流术语：时效/妥投率/在途监控/异常件/回单",
        "deliverables": ["运输计划", "在途监控记录", "异常处理记录"],
        "section_practices": ["方案必须写清路由、时效承诺与异常件处理流程"],
    },
    "general": {
        "terminology": "使用项目管理通用术语：里程碑/责任人/时限/验收标准/风险登记册",
        "deliverables": ["服务实施计划", "过程记录", "验收报告"],
        "section_practices": ["每节必须写清做什么、谁来做、何时完成、交付什么凭证"],
    },
}


# 行业区分度权重：泛技术词（数据库/系统/接口等）在医疗、建筑、制造标书中也常出现，
# 只能给低权重；行业业务流程词给高权重。未列关键词默认 1 分。
_INDUSTRY_KEYWORD_WEIGHTS: dict[str, dict[str, int]] = {
    "it_ops": {"运维": 3, "巡检": 3, "故障响应": 3, "驻场": 3, "备份恢复": 3, "漏洞扫描": 3, "机房": 2, "数据库": 1, "中间件": 1, "服务器": 1, "信息系统": 1, "应用系统": 1},
    "software_dev": {"软件开发": 3, "系统开发": 3, "需求分析": 3, "迭代开发": 3, "代码评审": 3, "单元测试": 2, "接口开发": 2, "功能模块": 2, "平台建设": 2},
    "medical": {"医院": 3, "医疗": 3, "病区": 3, "门诊": 3, "住院": 3, "临床": 3, "医技": 3, "药事": 3, "护理": 3, "患者": 3, "诊疗": 3},
    "construction": {"施工": 3, "土建": 3, "安装工程": 3, "市政": 3, "路桥": 3, "监理": 3, "竣工验收": 3, "工程量清单": 3, "图纸会审": 3, "桩基": 3, "混凝土": 3},
    "manufacturing": {"生产线": 3, "车间": 3, "工艺": 2, "数控": 3, "装配": 3, "质检": 2, "物料": 2, "精益": 3, "设备点检": 3},
    "logistics": {"仓储": 3, "配送": 3, "运输": 2, "供应链": 2, "冷链": 3, "分拣": 3, "承运": 3, "干线": 3},
}


def industry_confidence(tender_text: str) -> dict[str, dict[str, int]]:
    """返回各行业命中数与加权置信分；纯本地静态、零公网依赖。"""
    text = str(tender_text or "")[:20000]
    scores: dict[str, dict[str, int]] = {}
    for industry, keywords in _INDUSTRY_RULES:
        weights = _INDUSTRY_KEYWORD_WEIGHTS.get(industry, {})
        hits = sum(1 for kw in keywords if kw in text)
        score = sum(int(weights.get(kw, 1)) for kw in keywords if kw in text)
        scores[industry] = {"hits": hits, "score": score}
    return scores


def detect_industry(tender_text: str) -> str:
    """依据关键词命中数/权重判定通用行业类别。

    低区分度技术词单独出现时不得抢占行业；至少累计 3 分才接受非 general 结论。
    平分优先比较命中词数量，再按 _INDUSTRY_RULES 稳定顺序兜底，保证结果可复现。
    """
    scores = industry_confidence(tender_text)
    best, best_hits, best_score = "general", 0, 0
    for industry, _keywords in _INDUSTRY_RULES:
        item = scores.get(industry) or {}
        hits = int(item.get("hits") or 0)
        score = int(item.get("score") or 0)
        if (score, hits) > (best_score, best_hits):
            best, best_hits, best_score = industry, hits, score
    return best if best_score >= 3 else "general"


def industry_guide(industry: str) -> dict[str, object]:
    """取行业写作指南；未知类别回退 general。"""
    return _INDUSTRY_GUIDES.get(industry) or _INDUSTRY_GUIDES["general"]


def _practice_topic_key(practice: str) -> str:
    """实操要求的前缀主题（如「巡检章节必须…」→「巡检」）；无主题前缀返回空串。"""
    text = str(practice or "").strip()
    match = re.match(r"^([一-鿿]{1,10}?)(?:章节|章|节|方案)(?:必须|须|应当|要)", text)
    topic = match.group(1) if match else ""
    # 「每节」「服务方案」这类泛化前缀不算可切片主题。
    if not topic or topic in ("每", "服务", "项目", "本"):
        return ""
    return topic


def _topic_matches(topic: str, section_title: str, section_role: str) -> bool:
    """节标题/角色是否命中实操主题：主题词或其二字子串出现在节标题中即命中。"""
    title = str(section_title or "") + str(section_role or "")
    topic = str(topic or "")
    if not topic:
        return False
    if topic in title:
        return True
    return any(len(part) >= 2 and part in title for part in re.findall(r"[一-鿿]{2,}", topic))


def render_guide_block(industry: str, section_title: str = "", section_role: str = "") -> str:
    """渲染为可注入写作 Prompt 的紧凑文本块。

    ISSUE-082：实操要求与典型交付物按本节主题切片——巡检节只拿巡检实操，
    故障节只拿故障矩阵，人员/报告节不再被塞巡检+故障+备份+安全四件套。
    """
    guide = industry_guide(industry)
    lines = [
        f"【行业写作指南（{industry}）】",
        f"术语风格：{guide['terminology']}",
    ]
    practices = [str(item) for item in guide.get("section_practices") or []]
    if str(section_title or "").strip() or str(section_role or "").strip():
        matched = [
            item for item in practices
            if _topic_matches(_practice_topic_key(item), section_title, section_role)
        ]
        unmatched_topic = [item for item in practices if not _practice_topic_key(item)]
        practices = matched + unmatched_topic
    if practices:
        lines.append("本节实操要求：" + "；".join(practices))
        deliverables = [str(item) for item in guide.get("deliverables") or []]
        if deliverables:
            lines.append("典型交付物：" + "；".join(deliverables))
    else:
        lines.append("本节为非专项章节：仅参考术语风格，不得罗列他节实操要求或交付清单。")
    return "\n".join(lines)
