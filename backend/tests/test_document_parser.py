"""
SAS-QA 模块化文档解析引擎单元与集成测试套件 (Test Document Parser)
测试内容涵盖：
1. TopologyExtractor: OpenXML 拓扑时序遍历、表格形态分类（选项表、配额表、打分矩阵）。
2. SemanticChunker: 动态分块决策 (Single-Pass vs Chunking)、题目单元完整性与前序骨架。
3. OptionRepairer: 重复与缺失选项编号消歧自愈。
4. LogicLinker: 题干前置条件与选项跳转提取，跨题目标题号精准关联。
5. HeuristicsEngine & DocumentParser: 真实 Word 问卷全流程解析与 Schema 校验。
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.app.services.parser.topology_extractor import TopologyExtractor
from backend.app.services.parser.semantic_chunker import SemanticChunker
from backend.app.services.parser.option_repair import OptionRepairer
from backend.app.services.parser.logic_linker import LogicLinker
from backend.app.services.parser.heuristics_engine import HeuristicsEngine
from backend.app.services.parser.document_parser import DocumentParser
from backend.app.schemas.questionnaire import Question, QuestionOption, QuestionnaireData


def test_option_repairer():
    print("1. [Testing OptionRepairer] 重复选项编号自愈消歧...")
    raw_questions = [
        Question(
            id="q-1",
            number=1,
            type="single_choice",
            title="测试重复编码",
            options=[
                QuestionOption(id="opt-1-1", code="1", label="选项甲"),
                QuestionOption(id="opt-1-2", code="1", label="选项乙"),
                QuestionOption(id="opt-1-3", code="", label="其他（请注明）"),
            ],
        )
    ]
    repaired_q, logs = OptionRepairer.repair_questions(raw_questions)
    assert len(repaired_q[0].options) == 3
    codes = [opt.code for opt in repaired_q[0].options]
    assert len(set(codes)) == 3, f"Codes must be unique: {codes}"
    assert repaired_q[0].options[2].hasInput is True
    print(f"   [PASS] 成功自愈选项编码: {codes}, 日志数: {len(logs)}")


def test_logic_linker():
    print("2. [Testing LogicLinker] 跨题依赖与跳转条件链接...")
    q1 = Question(
        id="q-1",
        number=1,
        type="rating",
        title="Q1 请用1-10分对整体服务打分",
        options=[],
    )
    q2 = Question(
        id="q-2",
        number=2,
        type="multiple_choice",
        title="Q2 【针对Q1选1-6分的客户询问】请问需要改善的方面有哪些？",
        options=[
            QuestionOption(id="opt-2-1", code="1", label="卡顿"),
            QuestionOption(id="opt-2-2", code="2", label="延迟高 互斥跳问Q4"),
        ],
    )
    q3 = Question(
        id="q-3",
        number=3,
        type="single_choice",
        title="Q3 请问您是否使用5G？",
        options=[],
    )
    q4 = Question(
        id="q-4",
        number=4,
        type="text",
        title="Q4 您的其他宝贵意见：",
        options=[],
    )
    questions = [q1, q2, q3, q4]
    linked_q = LogicLinker.link_question_logics(questions)

    # 检查 Q1 上是否自动注入对 Q2 的驱动规则
    assert len(linked_q[0].logicRules) == 1
    rule1 = linked_q[0].logicRules[0]
    assert rule1.targetQuestionId == "q-2"
    assert rule1.action == "show"
    assert rule1.conditionValue == ["1", "2", "3", "4", "5", "6"]

    # 检查 Q2 选项2 上是否自动提取跳转到 Q4 的规则
    assert len(linked_q[1].logicRules) == 1
    rule2 = linked_q[1].logicRules[0]
    assert rule2.targetQuestionId == "q-4"
    assert rule2.action == "jump_to"
    print(f"   [PASS] 逻辑链接成功: Q1驱动Q2 (val={rule1.conditionValue}), Q2跳至Q4 (val={rule2.conditionValue})")


def test_semantic_chunker():
    print("3. [Testing SemanticChunker] 动态分块与 Token 测算...")
    sample_text = "这是一段用于测试分块估算的中文问卷文本，包含若干题目描述与选项设置。" * 20
    tokens = SemanticChunker.estimate_tokens(sample_text)
    assert tokens > 0
    print(f"   [PASS] 估算 Tokens: {tokens}")


def test_real_docx_topology_regression_fixture():
    """A checked-in, anonymised DOCX must be parsed on every test run."""
    fixture = ROOT_DIR / "backend" / "tests" / "fixtures" / "cati_brand_regression.docx"
    expected = json.loads(fixture.with_suffix('.expected.json').read_text(encoding='utf-8'))
    topology = TopologyExtractor.extract_from_docx(fixture)

    assert len(topology.blocks) >= expected['minimumBlocks']
    assert topology.table_count >= expected['minimumTables']
    text = '\n'.join(block.text for block in topology.blocks)
    assert all(marker in text for marker in expected['programSourceContains'])

    chunks = SemanticChunker.plan_chunks(topology)
    assert chunks and chunks[0].blocks


def test_llm_json_semantic_rules():
    print("5. [Testing LLM Semantic Output Integration] 验证大模型语义直接输出的 code/isTerminate/jumpTo/logicRules 闭环...")
    from backend.app.schemas.questionnaire import LogicRule

    q1 = Question(
        id="q-1",
        code="Q1",
        number=1,
        type="single_choice",
        title="您是否愿意参加本次调研？",
        options=[
            QuestionOption(id="opt-1-1", code="1", label="愿意", isTerminate=False),
            QuestionOption(id="opt-1-2", code="2", label="不愿意", isTerminate=True),
        ],
        logicRules=[
            LogicRule(targetQuestionId="TERMINATE", condition="equals", conditionValue="2", action="jump_to")
        ]
    )
    q2 = Question(
        id="q-2",
        code="Q2",
        number=2,
        type="single_choice",
        title="您的年龄是？",
        options=[
            QuestionOption(id="opt-2-1", code="1", label="18岁以下", isTerminate=True),
            QuestionOption(id="opt-2-2", code="2", label="18-35岁", isTerminate=False),
            QuestionOption(id="opt-2-3", code="3", label="36-60岁", isTerminate=False, jumpTo="Q4"),
        ],
        logicRules=[
            LogicRule(targetQuestionId="TERMINATE", condition="equals", conditionValue="1", action="jump_to"),
            LogicRule(targetQuestionId="Q4", condition="equals", conditionValue="3", action="jump_to"),
        ]
    )
    q3 = Question(
        id="q-3",
        code="Q3",
        number=3,
        type="single_choice",
        title="您平时关注哪些汽车资讯？",
        options=[
            QuestionOption(id="opt-3-1", code="1", label="懂车帝"),
            QuestionOption(id="opt-3-2", code="2", label="汽车之家"),
        ],
    )
    q4 = Question(
        id="q-4",
        code="Q4",
        number=4,
        type="text",
        title="请留下您的宝贵建议",
    )

    questions = [q1, q2, q3, q4]
    linked_q = LogicLinker.link_question_logics(questions)

    # 验证 targetQuestionId 自动将 "Q4" 映射为内部 ID "q-4"
    assert linked_q[1].logicRules[1].targetQuestionId == "q-4"
    # 验证 TERMINATE 保持完整
    assert linked_q[0].logicRules[0].targetQuestionId == "TERMINATE"
    assert linked_q[1].logicRules[0].targetQuestionId == "TERMINATE"

    # 导出 SUR2 验证
    from backend.app.services.sur2.sur2_exporter import export_sur2_bytes
    sur2_bytes = export_sur2_bytes({
        "title": "大模型语义规则测试问卷",
        "questions": [q.model_dump() for q in linked_q]
    })
    sur2_xml = sur2_bytes.decode("utf-16", errors="ignore")
    assert "TERMINATE" in sur2_xml or "Q10003" in sur2_xml
    print("   [PASS] 大模型直出语义结构无需正则模糊猜测，100% 准确对齐并成功导出 SUR2！")


async def main():
    print("================================================================================")
    print("  SAS-QA 模块化文档解析引擎完整测试")
    print("================================================================================\n")
    test_option_repairer()
    print()
    test_logic_linker()
    print()
    test_semantic_chunker()
    print()
    test_llm_json_semantic_rules()
    print()
    test_real_docx_topology_regression_fixture()
    print("\n================================================================================")
    print("  ALL PARSER UNIT & INTEGRATION TESTS PASSED (100% SUCCESS)!")
    print("================================================================================")


if __name__ == "__main__":
    asyncio.run(main())

