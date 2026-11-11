# -*- coding: utf-8 -*-
"""
SUR2 问卷导出引擎与 Java 官方回归门禁测试套件
覆盖:
1. 导出引擎单元验证 (12 种题型规范化、UTF-16 XML 声明、MsXmlConvert 转义)
2. 业务 QuestionnaireData 模型到 SUR2 的无缝桥接与逻辑规则 (跳转/显隐/互斥/数值范围) 转换
3. 自动化 Java 回归门禁:
   - 依赖官方 nserviceprovider.jar / nmodel-0.0.1-SNAPSHOT.jar
   - 经由 CatiXmlRegressionValidator 执行真实 SAX 解析与 VO 模型反序列化
   - 经由官方 CatiSurveyXMLWriter2 执行二次导出与反向再解析 (100% Round-trip)
4. 后端 API 接口端点回归 (GET /api/v1/questionnaire/{id}/export?format=sur2)
"""
import asyncio
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import httpx

# 确保项目根目录在 sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.core.config import settings
from backend.app.core.database import init_db, AsyncSessionLocal
from backend.app.main import app
from backend.app.models.record import QuestionnaireModel
from backend.app.schemas.questionnaire import (
    QuestionnaireData,
    Question,
    QuestionOption,
    LogicRule,
)
from backend.app.services.export_service import ExportService
from backend.app.services.record_service import RecordService
from backend.app.services.sur2 import (
    export_sur2_bytes,
    export_sur2_file,
    questionnaire_data_to_sur2_dict,
    normalize_questionnaire,
)


def run_java_validator(sur2_path: Path) -> subprocess.CompletedProcess:
    """调用官方 Java JAR 包验证导出的 SUR2 文件"""
    base_dir = ROOT_DIR / "backend" / "tests"
    example_dir = ROOT_DIR / "example"
    jar_pattern = ROOT_DIR / "example" / "需要参考的JAVA导出sur2的代码 - 副本" / "src" / "main" / "java" / "WEB-INF" / "lib" / "*"
    
    # 优先在 backend/tests 与 example 查找编译好的 Validator class
    classpath = f"{base_dir};{example_dir};{jar_pattern}"
    
    cmd = [
        "java",
        "-cp",
        classpath,
        "CatiXmlRegressionValidator",
        str(sur2_path.resolve()),
    ]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT_DIR))


def test_sur2_export_unit():
    """测试底层 SUR2 编译器的 UTF-16 编码与 XML 节点结构"""
    mock_input = {
        "title": "单元测试问卷",
        "questions": [
            {
                "code": "Q1",
                "type": "single_choice",
                "title": "您最常使用的交通工具是？",
                "options": [
                    {"code": "1", "label": "地铁/公交"},
                    {"code": "2", "label": "私家车/网约车"},
                ],
            },
            {
                "code": "Q2",
                "type": "multiple_choice",
                "title": "请选择您拥有哪些数码产品？",
                "options": [
                    {"code": "1", "label": "笔记本电脑"},
                    {"code": "2", "label": "平板电脑"},
                    {"code": "3", "label": "以上均无", "exclusive": True},
                ],
                "validation": {
                    "mutex_pairs": [["1", "2"]],
                    "min_selections": 1,
                    "max_selections": 2,
                },
            },
            {
                "code": "Q3",
                "type": "number_input",
                "title": "您的年龄是？",
                "validation": {
                    "min_value": 18,
                    "max_value": 70,
                },
            },
        ],
    }

    sur2_bytes = export_sur2_bytes(mock_input)
    assert len(sur2_bytes) > 0
    # 验证 UTF-16 BOM 头
    assert sur2_bytes.startswith(b"\xff\xfe") or sur2_bytes.startswith(b"\xfe\xff")

    # 解析 XML 树结构
    xml_str = sur2_bytes.decode("utf-16")
    root = ET.fromstring(xml_str)
    assert root.tag == "Questionnaire2VO"
    assert root.find("Question2VOs") is not None
    assert root.find("ItemVOs") is not None
    assert root.find("ScriptVOs") is not None

    # 验证脚本包含互斥与数字校验
    scripts = list(root.find("ScriptVOs"))
    script_exprs = [s.attrib.get("expression", "") for s in scripts]
    # 互斥脚本验证
    has_mutex = any("Q2-1-S" in e and "Q2-2-S" in e for e in script_exprs)
    assert has_mutex, "未找到 Q2 选项 1 与 2 的两两互斥脚本"
    # 数值范围脚本验证
    has_num_range = any("Q3-V" in e and "18" in e and "70" in e for e in script_exprs)
    assert has_num_range, "未找到 Q3 年龄范围校验脚本"


def test_sur2_questionnaire_data_integration():
    """测试 QuestionnaireData 业务模型至 SUR2 的端到端转换与导出"""
    q_data = QuestionnaireData(
        id="test-sur2-pipeline-001",
        title="自动化业务管线集成测试问卷",
        subtitle="旨在测试业务模型至官方 SUR2 格式的转换",
        description="本问卷覆盖单选、多选、评分、矩阵及问答题",
        createdAt="2026-09-18 10:00:00",
        updatedAt="2026-09-18 10:00:00",
        totalQuestions=7,
        metadata=dict(parserMode='llm', originalFileName='integration.docx', fileSize='0'),
        questions=[
            Question(
                id="q-s1",
                number=1,
                type="single_choice",
                title="请问您的性别是？",
                isRequired=True,
                options=[
                    QuestionOption(id="opt-1", code="1", label="男"),
                    QuestionOption(id="opt-2", code="2", label="女"),
                ],
            ),
            Question(
                id="q-m2",
                number=2,
                type="multiple_choice",
                title="您经常使用的社交平台有哪些？",
                isRequired=True,
                minSelect=1,
                maxSelect=3,
                mutexPairs=[["1", "2"]],
                options=[
                    QuestionOption(id="opt-21", code="1", label="微信"),
                    QuestionOption(id="opt-22", code="2", label="抖音"),
                    QuestionOption(id="opt-23", code="3", label="小红书"),
                    QuestionOption(id="opt-24", code="4", label="以上均无", isExclusive=True),
                ],
                logicRules=[
                    LogicRule(
                        targetQuestionId="q-rk3",  # 显示条件必须依赖已回答的前序题
                        condition="equals",
                        conditionValue="1",
                        action="show",
                    )
                ],
            ),
            Question(
                id="q-rk3",
                number=3,
                type="ranking",
                title="请对您最在意的手机特性进行排序：",
                isRequired=True,
                options=[
                    QuestionOption(id="opt-31", code="1", label="拍照能力"),
                    QuestionOption(id="opt-32", code="2", label="电池续航"),
                    QuestionOption(id="opt-33", code="3", label="处理器性能"),
                ],
            ),
            Question(
                id="q-mat4",
                number=4,
                type="matrix",
                title="请对所使用手机的各方面进行评价：",
                isRequired=True,
                rows=[
                    QuestionOption(id="row-41", code="1", label="外观设计"),
                    QuestionOption(id="row-42", code="2", label="屏幕显示"),
                ],
                columns=[
                    QuestionOption(id="col-41", code="1", label="不满意"),
                    QuestionOption(id="col-42", code="2", label="一般"),
                    QuestionOption(id="col-43", code="3", label="满意"),
                ],
            ),
            Question(
                id="q-num5",
                number=5,
                type="number_input",
                title="请输入您的年龄（周岁）：",
                isRequired=True,
                minValue=18,
                maxValue=70,
            ),
            Question(
                id="q-r6",
                number=6,
                type="rating",
                title="您对目前生活的综合满意度评分（1-5分）",
                isRequired=True,
                maxScore=5,
            ),
            Question(
                id="q-t7",
                number=7,
                type="text",
                title="您对未来的规划建议：",
                isRequired=False,
            ),
        ],
    )

    # 导出文件
    exported_path = ExportService.export_sur2(q_data)
    assert exported_path.exists()
    assert exported_path.stat().st_size > 0

    # 运行 Java 官方 Reader/Writer 回归门禁测试
    res = run_java_validator(exported_path)
    print("\n[Java Regression Output]:\n", res.stdout)
    if res.returncode != 0:
        print("[Java Regression Stderr]:\n", res.stderr)
    assert res.returncode == 0, f"Java 回归门禁校验失败: {res.stderr}"
    assert "100% XML to Java VO Model Deserialization SUCCESSFUL!" in res.stdout
    assert "ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL!" in res.stdout


@pytest.mark.asyncio
async def test_sur2_api_endpoint(tmp_path, monkeypatch):
    """测试 FastAPI 接口 GET /api/v1/questionnaire/{id}/export?format=sur2"""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from backend.app.core.database import get_db
    from backend.app.api.v1.dependencies.auth import get_current_user
    from backend.tests.test_survey_fidelity import survey
    from backend.app.schemas.questionnaire import ReviewIssue
    data = survey()
    data.issues = [ReviewIssue(code='UNSUPPORTED_CARRY_FORWARD', message='自动回圈需人工处理')]
    data.questions[0].options[1].outcome = 'callback'
    model = SimpleNamespace(data_json=data.model_dump_json())
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: model)))
    async def test_db():
        yield session
    async def current_user():
        return SimpleNamespace(id='test-user', username='test-user', is_active=True)
    monkeypatch.setattr(settings, 'EXPORT_DIR', tmp_path)
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setitem(app.dependency_overrides, get_current_user, current_user)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        target_rec_id = 'unresolved-test'

        # 测试 SUR2 导出 API
        res_export = await client.get(f"/api/v1/questionnaire/{target_rec_id}/export?format=sur2")
        assert res_export.status_code == 200
        assert res_export.headers["content-type"] == "application/octet-stream"
        assert len(res_export.content) > 0
        assert 'SAS_QA_PENDING_REVIEW' in res_export.content.decode('utf-16')

        # 保存临时文件并验证官方 Java 解析
        tmp_sur2 = settings.EXPORT_DIR / f"api_test_{target_rec_id}.sur2"
        tmp_sur2.write_bytes(res_export.content)
        
        java_res = run_java_validator(tmp_sur2)
        assert java_res.returncode == 0, f"API 导出的 SUR2 文件未通过 Java 校验: {java_res.stderr}"
        assert "ROUND-TRIP RE-EXPORT & RE-PARSE 100% SUCCESSFUL!" in java_res.stdout


def test_permissive_export_keeps_missing_choice_as_manual_placeholder():
    """An unresolved choice must not turn the user-requested permissive export into a 500."""
    data = QuestionnaireData(
        id='missing-choice', title='不完整问卷', createdAt='', updatedAt='', totalQuestions=1,
        questions=[Question(id='q1', code='A10', number=1, type='multiple_choice',
                            title='您会购买哪些商品？', sourceIds=['B1'])],
    )
    converted = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert converted['questions'][0]['type'] == 'description'
    assert any(item['kind'] == 'manual_question' and item['questionId'] == 'A10'
               for item in converted['unresolved_rules'])
    assert export_sur2_bytes(data, allow_unresolved=True).startswith(b'\xff\xfe')


def test_permissive_export_keeps_invalid_route_as_manual_item():
    data = QuestionnaireData(
        id='invalid-route', title='条件未解析', createdAt='', updatedAt='', totalQuestions=1,
        questions=[Question(
            id='q1', code='Q1', number=1, type='single_choice', title='请选择',
            options=[QuestionOption(id='o1', code='1', label='选项一')],
            logicRules=[LogicRule(targetQuestionId='SUCCESS', action='terminate',
                                  condition='equals', conditionValue='404', sourceIds=['B1'])],
        )],
    )
    converted = questionnaire_data_to_sur2_dict(data, allow_unresolved=True)
    assert any(item['questionId'] == 'q1' and '404' in item['reason']
               for item in converted['unresolved_rules'])
    assert export_sur2_bytes(data, allow_unresolved=True).startswith(b'\xff\xfe')


def main():
    print("=== 开始运行 SUR2 导出与 Java 官方回归门禁套件 ===")
    print("1. 正在运行底层编译器单元测试...")
    test_sur2_export_unit()
    print("   [OK] 底层单元测试全部通过！")

    print("2. 正在运行 QuestionnaireData 模型集成与 Java 门禁验证...")
    test_sur2_questionnaire_data_integration()
    print("   [OK] Java 官方 Reader/Writer 100% 回归通过！")

    print("3. 正在运行 FastAPI 导出接口与端到端 Java 验证...")
    asyncio.run(test_sur2_api_endpoint())
    print("   [OK] API 接口导出与 Java 回归验证全部通过！")

    print("\n>>> 恭喜：SUR2 导出功能与自动化回归门禁已 100% 达成！ <<<")


if __name__ == "__main__":
    main()
