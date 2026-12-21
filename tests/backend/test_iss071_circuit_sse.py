# 为什么有这个文件：锁定 ISSUE-071 后端修复的回归契约。
# 1. 熔断事件 volume.circuit_open 必须可经 format_section_sse 正常下发（含明确原因），不抛 ValueError；
# 2. 积压重放路径含 volume.circuit_open 时不崩溃（熔断期间任何订阅/重试不再必崩）；
# 3. 发射事件集 ⊆ _SECTION_EVENTS 静态防漂移，杜绝同类 ValueError 流 500 再现。
#
# 事故依据（2026-12-04 真机 project-1ee039e1e3a1405f98ca499603361984）：内网模型硬故障触发熔断，
# 但 volume.circuit_open 未登记白名单，format_section_sse raise ValueError 致 SSE 流 500，
# 用户看不到「请检查模型服务状态后重试」的诚实提示（8710 err.log 两次流式请求均死于此）。
from __future__ import annotations

import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss071_circuit_sse.py", "backend\bid-core").replace("tests/backend/test_iss071_circuit_sse.py", "backend/bid-core"))

import json
import re


def _dead_model_workflow():
    """三连败熔断场景夹具：与 test_iss064 既有熔断回归同形态。"""
    headings = [
        {"level": 1, "number": "1", "title": "总体方案", "task_id": "t1", "requirement_id": "r1"},
        {"level": 1, "number": "2", "title": "巡检服务", "task_id": "t2", "requirement_id": "r1"},
        {"level": 1, "number": "3", "title": "应急响应", "task_id": "t3", "requirement_id": "r1"},
        {"level": 1, "number": "4", "title": "培训服务", "task_id": "t4", "requirement_id": "r1"},
    ]
    clause = "每月巡检数据库并出具报告"
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": headings},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": clause, "status": "confirmed", "section_kind": "scoring"},
        },
        "response_tasks": {
            f"t{i}": {"task_id": f"t{i}", "requirement_ids": ["r1"], "response_points": [clause]} for i in range(1, 5)
        },
        "files": {"f1": {"pages": [f"采购人：某单位。本标要求{clause}。"]}},
    }
    return workflow


def test_circuit_open_formats_through_full_write(monkeypatch):
    """连续传输失败触发熔断：全部事件（含 volume.circuit_open）必须可经 format_section_sse
    下发不抛 ValueError——修复前熔断一触发 SSE 流即 500 崩溃。"""
    from types import SimpleNamespace
    from icg.domain.technical_volume import write_volume, format_section_sse
    from icg.infra.openai_model import ModelCallError, RetryableModelError

    monkeypatch.setenv("ICG_SECTION_CIRCUIT_LIMIT", "2")
    monkeypatch.setenv("ICG_SECTION_CONCURRENCY", "1")

    class DeadModel:
        is_real_model = True
        is_local = True
        base_url = "http://192.168.0.246:11434"

        def stream_suggest(self, *args, **kwargs):
            raise ModelCallError("openai-compatible model call failed (transport: RemoteProtocolError)") from RetryableModelError(
                "transport: RemoteProtocolError")

        def suggest(self, *args, **kwargs):
            return self.stream_suggest(*args, **kwargs)

    workflow = _dead_model_workflow()
    chapter = SimpleNamespace(id="c1", content="", revision=1)
    state = SimpleNamespace(
        chapters={"c1": chapter},
        projects={"p": SimpleNamespace(id="p", name="合成项目", company_id="alpha")},
    )
    events: list[dict] = []
    write_volume(state, "p", workflow, None, DeadModel(), on_event=lambda event: events.append(event))
    assert any(event.get("event") == "volume.circuit_open" for event in events), "熔断事件必须发射"

    # 关键回归：逐事件过格式化层——修复前 volume.circuit_open 触发 ValueError 杀死整条流
    frames = [format_section_sse(event) for event in events]
    circuit_frame = next(frame for frame in frames if frame.startswith("event: volume.circuit_open"))
    payload = json.loads(circuit_frame.split("data: ", 1)[1])
    assert "模型" in payload["message"] and "重" in payload["message"], payload["message"]
    assert payload["event"] == "volume.circuit_open"


def test_backlog_replay_with_circuit_open_does_not_crash():
    """积压重放路径：熔断事件已进入积压后，任何晚到的订阅/重试重放不得崩溃。"""
    from icg.domain.technical_volume_sessions import TechnicalVolumeSessions, _Backlog

    manager = object.__new__(TechnicalVolumeSessions)
    backlog = _Backlog("job-synth")
    backlog.push({"event": "sections.fanout", "concurrency": 1, "section_ids": ["1"]})
    backlog.push({"event": "section.failed", "section_id": "1",
                  "message": "模型服务连接中断或不可用，请检查模型服务状态后重试。", "transport_error": True})
    backlog.push({"event": "volume.circuit_open",
                  "message": "连续 3 节模型连接失败，判定模型服务中断或不可用；剩余章节不再重试，请检查模型服务状态后重新生成失败章节。"})
    backlog.push({"event": "volume.failed", "message": "模型服务连接中断或不可用。"})
    backlog.close()
    manager._backlogs = {"job-synth": backlog}

    frames = list(manager.frames("job-synth"))
    kinds = [frame.split("\n", 1)[0] for frame in frames if frame.startswith("event: ")]
    assert "event: volume.circuit_open" in kinds, f"熔断事件必须随重放下发：{kinds}"
    assert "event: session.started" in kinds and "event: session.live" in kinds


def test_emitted_events_within_whitelist_drift_guard():
    """静态防漂移：技术卷写卷/会话层源码中全部 volume.*/section.*/session.*/task.* 发射事件
    必须 100% 登记于 _SECTION_EVENTS——新增事件漏登记即红，杜绝同类流 500 再现。"""
    import pathlib
    from icg.domain import technical_volume

    namespaced = re.compile(r"^(?:volume|section|sections|session|task)\.")
    literals: set[str] = set()
    base = pathlib.Path(technical_volume.__file__).parent
    for name in ("technical_volume.py", "technical_volume_sessions.py"):
        source = (base / name).read_text(encoding="utf-8")
        for match in re.finditer(r'"event":\s*"([^"]+)"', source):
            kind = match.group(1)
            if namespaced.match(kind):
                literals.add(kind)
    assert literals, "漂移守卫失效：未扫描到任何发射事件字面量"
    missing = literals - set(technical_volume._SECTION_EVENTS)
    assert not missing, f"发射事件未登记进 _SECTION_EVENTS 白名单：{sorted(missing)}"

    # 白名单核心事件完整性：本链路上下文必需事件一个不能少
    required = {
        "session.started", "session.live", "sections.fanout",
        "section.started", "section.delta", "section.done", "section.failed", "section.cancelled",
        "volume.done", "volume.cancelled", "volume.failed", "volume.circuit_open", "task.patched",
    }
    assert required <= set(technical_volume._SECTION_EVENTS), (
        f"白名单缺核心事件：{sorted(required - set(technical_volume._SECTION_EVENTS))}")


def test_every_whitelisted_event_formats():
    """白名单内每个事件名都可正常格式化（防御格式化层自身回归）。"""
    from icg.domain.technical_volume import format_section_sse, _SECTION_EVENTS
    for kind in _SECTION_EVENTS:
        frame = format_section_sse({"event": kind, "message": "x"})
        assert frame.startswith(f"event: {kind}\n"), kind
