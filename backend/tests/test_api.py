import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR))

import httpx
from backend.app.main import app
from backend.app.core.database import init_db, AsyncSessionLocal
from backend.app.services.record_service import RecordService

async def main():
    print("1. 正在初始化测试数据库...")
    await init_db()
    async with AsyncSessionLocal() as session:
        await RecordService.seed_initial_records(session)
    print("2. 初始记录装配成功！")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 测试健康检查接口
        res_health = await client.get("/api/v1/health")
        assert res_health.status_code == 200
        print("[OK] GET /api/v1/health ->", res_health.json())

        # 测试获取历史记录列表
        res_records = await client.get("/api/v1/records")
        assert res_records.status_code == 200
        data = res_records.json()
        print(f"[OK] GET /api/v1/records -> total: {data['total']}")
        for r in data["items"]:
            print(f"   - [{r['status']}] {r['fileName']} ({r['fileSize']})")

        # 测试获取单张问卷详情
        rec_id = next((r["id"] for r in data["items"] if r["status"] == "completed"), data["items"][0]["id"] if data["items"] else "rec-1")
        res_q = await client.get(f"/api/v1/questionnaire/{rec_id}")
        assert res_q.status_code == 200
        q = res_q.json()
        print(f"[OK] GET /api/v1/questionnaire/{rec_id} -> {q['title']} (questions: {len(q['questions'])})")

    print("\nALL BACKEND API TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main())
