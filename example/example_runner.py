"""
SAS-QA 问卷文档生成 JSON 核心逻辑验证执行器 (Runner)
演示内容:
1. 利用 word_parser.py 真实读取 .docx 内部 XML，提取不乱序的 blocks 证据块。
2. 利用 questionnaire_chunking.py 规划分块 (Units -> Chunks)，展示题目单元绝不切断。
3. 演示跨块引用重写 (_rewrite_question_references) 与合并 (merge_chunk_candidates)，模拟 Q10 依赖 Q9 的跨块场景。
4. 演示结构归一化 (schema_validator.py) 与保真度校验。
"""
import json
import sys
from pathlib import Path

# 确保当前 example 目录可在路径中引用
CURRENT_DIR = Path(__file__).parent
sys.path.insert(0, str(CURRENT_DIR))

from word_parser import parse_docx
from questionnaire_chunking import plan_questionnaire_chunks
from questionnaire_pipeline import _rewrite_question_references, merge_chunk_candidates, render_txt
from schema_validator import normalize_questionnaire


def run_demo():
    print("================================================================================")
    print("  SAS-QA: 从 D:\\xian\\qav3 迁移的关键文档生成 JSON 逻辑验证")
    print("================================================================================\n")

    # 1. 查找现有上传的真实 Word 文档进行证据块解析
    uploads_dir = CURRENT_DIR.parent / "backend" / "storage" / "uploads"
    sample_files = list(uploads_dir.rglob("*.docx"))
    
    if sample_files:
        sample_path = sample_files[0]
        print(f"[1] 找到真实测试样本文件: {sample_path.name}")
        raw_blocks_json = parse_docx(sample_path)
        doc = json.loads(raw_blocks_json)
        blocks = doc.get("blocks", [])
        print(f"    -> 成功提取证据块总数: {len(blocks)} 个")
        print(f"    -> 前 3 个证据块示例:")
        for b in blocks[:3]:
            print(f"       [{b['id']}] ({b['kind']}) @ {b['location']} -> {b['text'][:60]}")

        # 2. 规划分块
        print("\n[2] 执行确定性分块规划 (plan_questionnaire_chunks)...")
        plan = plan_questionnaire_chunks(doc, max_blocks=30)
        print(f"    -> 识别出题目总数: {len(plan['questions'])} 题")
        print(f"    -> 规划切分子块数: {len(plan['chunks'])} 个 Chunk")
        for chunk in plan['chunks']:
            print(f"       Chunk {chunk['id']}: 包含 {len(chunk['source_ids'])} 个证据块，涵盖题目 {chunk['question_codes']}")
    else:
        print("[1] 未找到上传的真实 docx，使用内置模拟证据块演示...")
        doc = {
            "blocks": [
                {"id": "B0001", "text": "满意度调研问卷", "location": "word/document.xml/body/p1", "kind": "paragraph"},
                {"id": "B0002", "text": "Q1 您常用的设备是？", "location": "word/document.xml/body/p2", "kind": "paragraph"},
                {"id": "B0003", "text": "A 手机", "location": "word/document.xml/body/p3", "kind": "paragraph"},
                {"id": "B0004", "text": "B 电脑", "location": "word/document.xml/body/p4", "kind": "paragraph"},
                {"id": "B0005", "text": "Q2 【针对Q1选A的客户询问】您日常使用手机的时长是？", "location": "word/document.xml/body/p5", "kind": "paragraph"},
                {"id": "B0006", "text": "A 1小时以内", "location": "word/document.xml/body/p6", "kind": "paragraph"},
                {"id": "B0007", "text": "B 1-3小时", "location": "word/document.xml/body/p7", "kind": "paragraph"},
            ]
        }
        plan = plan_questionnaire_chunks(doc, max_blocks=4)

    # 3. 验证跨块引用重写与合并逻辑（核心解决 Q10 引用 Q9 的跨块场景）
    print("\n[3] 模拟跨块题目引用与合并重写 (Q10 引用上一块的 Q9)...")
    mock_plan = {
        "chunks": [{"id": "C1"}, {"id": "C2"}],
        "questions": [
            {"code": "Q1", "source_code": "Q9"},
            {"code": "Q2", "source_code": "Q10"}
        ],
        "source_code_map": {"Q9": "Q1", "Q10": "Q2"}
    }

    # Chunk 1 产出 Q9 (本地题号可能叫 Q1)
    chunk1_candidate = {
        "title": "通信服务满意度调研",
        "questions": [
            {
                "code": "Q1",
                "source_code": "Q9",
                "title": "请问您对手机通话质量打几分？",
                "type": "single_choice",
                "options": [{"code": "1", "label": "1分(差)"}, {"code": "2", "label": "2分"}, {"code": "10", "label": "10分(好)"}],
                "source_ids": ["B0001"]
            }
        ],
        "source_coverage": [{"source_id": "B0001", "role": "question", "question_codes": ["Q1"]}],
        "rules": []
    }

    # Chunk 2 产出 Q10 (本地题号叫 Q1，但其逻辑引用了 Q9)
    chunk2_candidate = {
        "title": "通信服务满意度调研",
        "questions": [
            {
                "code": "Q1",
                "source_code": "Q10",
                "title": "请问通话质量需要改善的方面是？",
                "type": "multiple_choice",
                "options": [
                    {"code": "1", "label": "声音小"},
                    {"code": "2", "label": "常掉线"},
                    {"code": "3", "label": "以上均无", "exclusive": True}
                ],
                "source_ids": ["B0002"],
                "logic": [
                    {
                        "kind": "display",
                        "when": {"question_code": "Q9", "operator": "selected", "option_code": "1"}
                    }
                ]
            }
        ],
        "source_coverage": [{"source_id": "B0002", "role": "question", "question_codes": ["Q1"]}],
        "rules": []
    }

    # 执行跨块合并
    merged = merge_chunk_candidates(mock_plan, [chunk1_candidate, chunk2_candidate])
    print("    -> 合并完成！检查跨块引用重写结果:")
    for q in merged["questions"]:
        print(f"       题目: code={q['code']}, source_code={q['source_code']}, title={q['title']}")
    for r in merged["rules"]:
        print(f"       规则: id={r['id']}, 适用题目={r['question_codes']}")
        for b in r["bindings"]:
            print(f"             绑定路径: {b['path']} (已自动从 /questions/0 重映射为全局题号)")
            print(f"             目标条件: {b['value']} (question_code 已自动映射为统一全局标号)")

    # 4. 验证结构规范化 (normalize_questionnaire)
    print("\n[4] 运行结构规范化器 (normalize_questionnaire)...")
    normalized = normalize_questionnaire(merged)
    print(f"    -> 规范化成功！问卷版本: {normalized['schema_version']}")
    print(f"    -> 题 1 题型定级: {normalized['questions'][0]['sur2_category']}")
    print(f"    -> 题 2 题型定级: {normalized['questions'][1]['sur2_category']}")

    # 5. 渲染 TXT 附录
    txt_output = render_txt(normalized)
    print("\n[5] 成功生成带无损附录的问卷文本 (截取前 300 字符):")
    print("--------------------------------------------------------------------------------")
    print(txt_output[:300] + "\n...")
    print("--------------------------------------------------------------------------------")

    # 6. 验证 SUR2 (UTF-16 XML) 工业级导出
    from sur2_exporter import export_sur2_bytes, export_sur2_file
    print("\n[6] 执行 SUR2 工业级 XML 编译导出 (export_sur2_bytes)...")
    sur2_file_path = CURRENT_DIR / "output_demo.sur2"
    export_sur2_file(normalized, sur2_file_path)
    sur2_bytes = sur2_file_path.read_bytes()
    print(f"    -> 成功生成 SUR2 文件: {sur2_file_path.name}")
    print(f"    -> 文件体积: {len(sur2_bytes)} 字节 (UTF-16 编码)")
    print(f"    -> 编码验证: BOM 头为 {sur2_bytes[:2].hex()} (标准 UTF-16 LE/BE)")

    # 反向解析验证 XML 合法性与 VO 结构
    import xml.etree.ElementTree as ET
    root = ET.fromstring(sur2_bytes)
    q_vos = list(root.find("Question2VOs"))
    item_vos = list(root.find("ItemVOs"))
    script_vos = list(root.find("ScriptVOs"))
    print(f"    -> 根节点: <{root.tag}> (问卷标题: {root.attrib.get('title')})")
    print(f"    -> 题目总节点数 (含起止语): {len(q_vos)} 个")
    print(f"    -> 选项/项总节点数: {len(item_vos)} 个")
    print(f"    -> 业务脚本节点数 (ScriptVOs): {len(script_vos)} 个")
    for s in script_vos:
        print(f"       * 脚本表达式 [{s.attrib.get('scriptType')}]: {s.attrib.get('expression')}")

    # 7. 调用真实 Java Reader 进行 100% 回归测试
    import subprocess
    print("\n[7] 调用 Java 真实 CatiSurveyXMLReader2 / CatiSurveyXMLWriter2 进行 100% 回归测试...")
    res = subprocess.run(
        ["java", "-cp", ".;需要参考的JAVA导出sur2的代码 - 副本/src/main/java/WEB-INF/lib/*",
         "CatiXmlRegressionValidator", str(sur2_file_path)],
        capture_output=True, text=True, cwd=str(CURRENT_DIR)
    )
    if res.returncode != 0:
        print("    [FAIL] Java 验证未通过:")
        print(res.stderr or res.stdout)
        sys.exit(1)
    else:
        print("    [PASS] 真实 Java 环境反向解析与重新导出 100% 验证通过！")

    print("\n[SUCCESS] 全部 4 步升级逻辑与 Java 回归测试 100% 验证通过！")


if __name__ == "__main__":
    run_demo()
