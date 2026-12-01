# 为什么有这个文件：用真实 MySQL 验证会话续期的行级原子合并（ISSUE-067 第二轮 Review 封板）。
# 它解决什么问题：重启后空内存的进程只为甲续期时，乙的会话时间戳绝不能从库里被抹掉；
# 乱序/回拨的续期绝不能回退时间戳。内存仓库覆盖不了这个场景，必须真实 MySQL 双实例回放。

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.mysql

ROOT = Path(__file__).resolve().parents[2]


def _upgrade() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/bid-core/alembic.ini", "upgrade", "head"],
        cwd=ROOT, env=os.environ.copy(), capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def _read_tokens(engine) -> dict:
    from icg.infra.repositories.state_entries import loads
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT body FROM demo_state_entry WHERE scope = 'service_store' AND entry_id = 'session_times'"
        )).one_or_none()
    if row is None:
        return {}
    raw = row[0]
    stored = loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw) or {}
    return dict(stored.get("tokens") or {})


def _reset_session_times_row(engine) -> None:
    """测试隔离：icg_test 是共享测试库，清掉本测试专用的 session_times 行，保证起点确定。"""
    with engine.begin() as connection:
        connection.execute(text(
            "DELETE FROM demo_state_entry WHERE scope = 'service_store' AND entry_id = 'session_times'"
        ))


def test_touch_session_row_merge_survives_restart_and_never_regresses():
    _upgrade()
    from icg_demo.main import create_app

    # 实例一：甲乙两个活跃会话先后续期
    app_one = create_app()
    repo_one = app_one.state.service.repository
    assert repo_one.mode == "mysql"
    _reset_session_times_row(repo_one.engine)
    repo_one.touch_session("token-alpha", 1000.0)
    repo_one.touch_session("token-beta", 2000.0)
    tokens = _read_tokens(repo_one.engine)
    assert tokens.get("token-alpha") == 1000.0
    assert tokens.get("token-beta") == 2000.0

    # 模拟服务重启：全新应用实例 = 全新 Repository + 空内存，只有甲触发续期
    app_two = create_app()
    repo_two = app_two.state.service.repository
    assert repo_two is not repo_one
    repo_two.touch_session("token-alpha", 1500.0)

    tokens = _read_tokens(repo_two.engine)
    assert tokens.get("token-alpha") == 1500.0, tokens
    # 关键断言：乙的会话依然留在库中未被抹掉（不会被强制登出）
    assert tokens.get("token-beta") == 2000.0, tokens

    # 单调不回退：旧时间戳的迟到的续期不得覆盖更新的值
    repo_two.touch_session("token-alpha", 900.0)
    tokens = _read_tokens(repo_two.engine)
    assert tokens.get("token-alpha") == 1500.0, tokens
    assert tokens.get("token-beta") == 2000.0, tokens


def test_session_times_concurrent_touch_merge_retry_keeps_all_sessions():
    """交错并发：登录事务的缓存 rev 定格后，touch_session 并发递增该行 rev——
    save 必须先乐观更新失败、再基于库内最新行合并重试成功，
    登录正常完成且并发双方与本事务的会话时间戳均不丢失。"""
    _upgrade()
    from icg_demo.main import create_app
    from icg.infra.repositories.state_entries import dumps, loads

    app = create_app()
    repo = app.state.service.repository
    assert repo.mode == "mysql"
    store = repo._entries
    engine = repo.engine
    key = ("service_store", "session_times")

    # 清零该行与缓存，确定起点
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM demo_state_entry WHERE scope = 'service_store' AND entry_id = 'session_times'"))
    store.cache.pop(key, None)

    # 事务一：写入乙的会话（缓存 rev 定格为 1）
    before = {}
    after = {key: dumps({"tokens": {"token-beta": 2000.0}})}
    with engine.begin() as connection:
        updates = store.save(connection, before, after)
    store.commit(updates)

    # 并发 touch：rev 1→2，库内新增甲的会话时间戳
    repo.touch_session("token-alpha", 1000.0)

    # 事务二（登录）：基于已定格的旧缓存 rev=1 写入丙的会话——修复前在此抛 409 VERSION_CONFLICT
    before2 = {key: after[key]}
    gamma = loads(after[key])
    gamma["tokens"]["token-gamma"] = 3000.0
    after2 = {key: dumps(gamma)}
    with engine.begin() as connection:
        updates2 = store.save(connection, before2, after2)
    store.commit(updates2)

    # 三方会话时间戳全部在库中：并发 touch（甲）不丢、本事务既有（乙）不丢、本事务新增（丙）不丢
    tokens = _read_tokens(engine)
    assert tokens.get("token-alpha") == 1000.0, tokens
    assert tokens.get("token-beta") == 2000.0, tokens
    assert tokens.get("token-gamma") == 3000.0, tokens
