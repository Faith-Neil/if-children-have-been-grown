"""Reproducible synthetic editor read benchmark; intentionally not a CI timing gate.

Run from the repository root: python tests/backend/bench_rc5_chapter_issues.py
Uses only an in-memory application and synthetic content; never contacts production.
"""
import os
import sys
import statistics
import time
from pathlib import Path
repo = Path(__file__).resolve().parents[2]
sys.path[0:0] = [str(repo / "tests/backend"), str(repo / "backend/bid-core")]
os.environ["ICG_ALLOW_MEMORY"] = "1"
os.environ["ICG_REQUIRE_MYSQL"] = "0"
for key in ("ICG_RUN_REAL_RAGFLOW_TESTS", "ICG_RUN_REAL_MODEL_TESTS", "ICG_RAGFLOW_BASE_URL", "ICG_RAGFLOW_API_KEY", "ICG_DATABASE_URL", "ICG_RAGFLOW_API_KEY_ENV"):
    os.environ.pop(key, None)
from fastapi.testclient import TestClient
from icg_demo.main import create_app
from test_reference_flow import ProjectFlow
from icg.domain import paragraph_keys, selection_rewrite
from icg.infra.memory_repository import MemoryRepository
from icg.infra.adapters import DemoModelProvider

def main():
    with TestClient(create_app(repository=MemoryRepository(), model_provider=DemoModelProvider())) as client:
        flow = ProjectFlow(client)
        cid = next(ch["id"] for ch in flow.state()["chapters"] if ch["volume"]=="technical")
        endpoint = flow.path + f"/chapters/{cid}/issues"
        def populate(state):
            chapter = state.chapters[cid]
            parts = [f"合成记录第{i}项：每日观察设备运行状态，确认异常记录已归档并交责任人核查。" for i in range(700)]
            target = "提交运维纪要，并安排77人现场核对，项目情况见【待补：记录】。"
            parts.append(target)
            chapter.content = "\n\n".join(parts)
            chapter.revision += 1
            version = {"revision": chapter.revision, "content": chapter.content}
            version["paragraphs"] = paragraph_keys.assign(chapter.id, [], "", chapter.content, version)
            chapter.versions.append(version)
            wf=state.workflows[flow.id]
            wf["requirements"]={str(i):{"id":str(i),"chapter_id":cid,"status":"confirmed",
                "text":f"合成条款：每月{i%12+1}次检查设备，每次{i%5+1}小时，保留{i%20+1}条记录。"} for i in range(300)}
            wf["chapter_edit_operations"]=[
                {"id":f"synthetic-op-{i}","chapter_id":cid,"result_revision":chapter.revision,
                 "written_text":target,"original_text":"每月2次巡检。",
                 "recheck":{"issues":[{"rule_id":"R15","severity":"warning"},{"rule_id":"R30","severity":"warning"}]}}
                for i in range(100)
            ]
        client.app.state.service.repository.transaction(populate)
        calls={"_known_numbers":0,"text_issues":0}
        for name in calls:
            original=getattr(selection_rewrite,name)
            def wrapper(*a,_name=name,_original=original,**kw):
                calls[_name]+=1
                return _original(*a,**kw)
            setattr(selection_rewrite,name,wrapper)
        times=[]
        count=None
        for i in range(6):
            calls={"_known_numbers":0,"text_issues":0}
            start=time.perf_counter()
            result=client.get(endpoint,headers=flow.headers)
            elapsed=(time.perf_counter()-start)*1000
            result.raise_for_status()
            if i:
                times.append(elapsed)
            count=len(result.json()["items"])
        print("items",count,"paragraphs",701,"requirements",300,"editor_records",100)
        print("elapsed_ms", [round(x,2) for x in times], "median",round(statistics.median(times),2))
        print("last_request_calls",calls, "server-timing",result.headers.get("server-timing"))


if __name__ == "__main__":
    main()
