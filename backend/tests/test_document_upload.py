import io
import uuid
import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR))

import httpx
from backend.app.main import app
from backend.app.core.database import init_db

async def run_upload_tests():
    print("=== [Document Upload Module Test Suite] ===")
    await init_db()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. 创建真实合法的内存 DOCX 文件 (使用 python-docx 生成标准 OpenXML 结构)
        import docx
        mem_doc = docx.Document()
        mem_doc.add_heading("QA 自动化测试问卷文档", level=1)
        mem_doc.add_paragraph(f"Q1 您对当前系统满意度打几分？({uuid.uuid4().hex[:4]})")
        doc_buf = io.BytesIO()
        mem_doc.save(doc_buf)
        valid_docx_content = doc_buf.getvalue()

        file_name = f"test_doc_{uuid.uuid4().hex[:6]}.docx"
        valid_file = (file_name, io.BytesIO(valid_docx_content), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

        print("1. Testing fresh valid .docx upload...")
        res_upload = await client.post(
            "/api/v1/documents/upload",
            files={"file": valid_file}
        )
        assert res_upload.status_code == 200, f"Upload failed: {res_upload.text}"
        data = res_upload.json()
        doc_id = data["docId"]
        file_hash = data["fileHash"]
        assert data["isDuplicate"] is False
        assert data["status"] == "uploaded"
        print(f"   [PASS] Fresh upload success: docId={doc_id}, hash={file_hash[:12]}..., size={data['fileSizeStr']}")

        # 2. 测试相同文件的秒传（排重测试）
        print("2. Testing instant upload / deduplication for same content...")
        dup_file_name = f"copy_{file_name}"
        res_upload_dup = await client.post(
            "/api/v1/documents/upload",
            files={"file": (dup_file_name, io.BytesIO(valid_docx_content), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
        )
        assert res_upload_dup.status_code == 200
        dup_data = res_upload_dup.json()
        assert dup_data["isDuplicate"] is True
        assert dup_data["fileHash"] == file_hash
        print(f"   [PASS] Instant upload deduplication verified: isDuplicate={dup_data['isDuplicate']}, docId={dup_data['docId']}")

        # 3. 测试非 Word 扩展名拦截
        print("3. Testing invalid extension rejection (.txt, .exe)...")
        res_invalid_ext = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("malicious.exe", io.BytesIO(b"MZ executable content"), "application/octet-stream")}
        )
        assert res_invalid_ext.status_code == 400
        print(f"   [PASS] Invalid extension rejected: {res_invalid_ext.json()['detail']}")

        # 4. 测试伪装扩展名的二进制魔数安全拦截（扩展名为 .docx 但实际内容为普通文本）
        print("4. Testing fake extension magic bytes security inspection...")
        fake_docx_content = b"Fake Word file pretending to be docx"
        res_fake = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("fake.docx", io.BytesIO(fake_docx_content), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
        )
        assert res_fake.status_code == 400
        print(f"   [PASS] Fake magic bytes rejected: {res_fake.json()['detail']}")

        # 5. 测试获取文档详情
        print("5. Testing GET /api/v1/documents/{doc_id}...")
        res_info = await client.get(f"/api/v1/documents/{doc_id}")
        assert res_info.status_code == 200
        info_data = res_info.json()
        assert info_data["id"] == doc_id
        assert info_data["fileHash"] == file_hash
        print(f"   [PASS] Document detail retrieved: {info_data['fileName']}, createdAt={info_data['createdAt']}")

        # 6. 测试文件安全流式下载
        print("6. Testing GET /api/v1/documents/{doc_id}/download...")
        res_dl = await client.get(f"/api/v1/documents/{doc_id}/download")
        assert res_dl.status_code == 200
        assert res_dl.content == valid_docx_content
        print(f"   [PASS] Document download verified: bytes count={len(res_dl.content)}")

        # 7. 测试文档列表分页查询
        print("7. Testing GET /api/v1/documents?limit=10&offset=0...")
        res_list = await client.get("/api/v1/documents?limit=10&offset=0")
        assert res_list.status_code == 200
        list_data = res_list.json()
        assert list_data["total"] >= 2
        print(f"   [PASS] Documents list retrieved: total={list_data['total']}")

        # 8. 测试文档删除 (清理测试文件，确保数据库与磁盘零污染)
        print("8. Testing DELETE /api/v1/documents/{doc_id}...")
        res_del = await client.delete(f"/api/v1/documents/{doc_id}")
        assert res_del.status_code == 200
        del_data = res_del.json()
        assert del_data["success"] is True

        if "docId" in dup_data and dup_data["docId"] != doc_id:
            await client.delete(f"/api/v1/documents/{dup_data['docId']}")
        print(f"   [PASS] Document deleted successfully: {del_data['message']}")

    print("\n[ALL TESTS PASSED] Document Upload Module verified 100% successfully!\n")

if __name__ == "__main__":
    asyncio.run(run_upload_tests())
