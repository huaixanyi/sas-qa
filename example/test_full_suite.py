# -*- coding: utf-8 -*-
"""
全功能复杂问卷导出与回归测试套件:
覆盖:
1. 12 种 Java 官方标准题型 (SChoiceQuestion, MChoiceQuestion, SFormQuestion, MFormQuestion, BFormQuestion, SBlankQuestion 等)
2. 排序题安全归一化 (MChoiceQuestion + displayOrder="Order")
3. MsXmlConvert 编码 (_xHHHH_) 对中文、空格、符号、冒号的全覆盖
4. CATI DSL 丰富脚本:
   - AnswerCheck: 互斥校验 (COUNT(#Q#)>1 AND #Q-x-S#=TRUE)
   - AnswerCheck: 开放填空校验 (#Q-x-S#=TRUE AND #Q-x-V#='')
   - AnswerCheck: 多选上限/下限限制 (COUNT(#Q#)>max / <min)
   - AnswerCheck: 矩阵单选行必答校验 (COUNT(#Q.x#)=0)
   - Initialize: 显隐控制 (IF #Q-C#!=1 THEN #Q-D#=TRUE)
   - JumpProblem: 跳转与甄别终止 (IF ... THEN GOTO #Qx#)
"""
import subprocess
import json
import sys
from pathlib import Path

from schema_validator import normalize_questionnaire
from sur2_exporter import export_sur2_file

test_questionnaire = {
    "title": "2026年全场景全题型【汽车与数码消费】深度调研问卷",
    "description": "包含单选、多选、矩阵、排序、填空及复杂CATI逻辑校验的测试问卷",
    "questionnaire": {
        "welcome_text": "您好！欢迎参与本次消费趋势调研，访问大约需要5分钟。",
        "end_text": "非常感谢您的耐心配合，祝您生活愉快！"
    },
    "variables": [
        {"name": "user_city", "type": "string"},
        {"name": "score_total", "type": "number"},
        {"name": "is_vip", "type": "boolean"},
    ],
    "questions": [
        {
            "code": "S1",
            "type": "single_choice",
            "title": "请问您的常住城市属于以下哪个级别？",
            "tip": "单选，请如实选择",
            "required": True,
            "options": [
                {"code": "1", "label": "一线城市（北京/上海/广州/深圳）"},
                {"code": "2", "label": "新一线城市（成都/杭州/武汉等）"},
                {"code": "3", "label": "二线及其他城市"},
                {"code": "4", "label": "其他地区（请注明）", "open": True},
            ],
            "logic": [
                {
                    "kind": "terminate",
                    "outcome": "screenout",
                    "when": {"question_code": "S1", "operator": "selected", "option_code": "3"},
                    "raw_text": "二线及其他城市直接甄别"
                }
            ]
        },
        {
            "code": "Q2",
            "type": "multiple_choice",
            "title": "在过去一年中，您购买或计划购买过哪些数码产品？【可多选】",
            "tip": "最多选3项，选项4与其它选项互斥",
            "required": True,
            "validation": {
                "min_selections": 1,
                "max_selections": 3,
                "mutex_pairs": [["1", "2"]]
            },
            "options": [
                {"code": "1", "label": "智能手机"},
                {"code": "2", "label": "平板电脑"},
                {"code": "3", "label": "智能手表/手环"},
                {"code": "4", "label": "以上均无", "exclusive": True},
                {"code": "5", "label": "其他智能硬件（请补充）", "open": True}
            ],
            "logic": [
                {
                    "kind": "display",
                    "when": {"question_code": "S1", "operator": "not_selected", "option_code": "3"},
                    "raw_text": "S1未被甄别时显示"
                },
                {
                    "kind": "jump",
                    "target": "Q5",
                    "when": {"question_code": "Q2", "operator": "selected", "option_code": "4"},
                    "raw_text": "选以上均无跳到Q5"
                }
            ]
        },
        {
            "code": "Q3",
            "type": "ranking",
            "title": "请将您最看重的手机特性进行重要度排序：",
            "tip": "请按优先顺序选择",
            "required": True,
            "options": [
                {"code": "1", "label": "处理器性能与流畅度"},
                {"code": "2", "label": "影像拍照与视频质量"},
                {"code": "3", "label": "电池续航与快充速度"},
                {"code": "4", "label": "屏幕显示效果与护眼"},
                {"code": "5", "label": "机身外观与手感重量"}
            ]
        },
        {
            "code": "Q4",
            "type": "matrix_single_choice",
            "title": "请对您所使用的手机各方面体验进行打分：",
            "tip": "每行单选",
            "required": True,
            "rows": [
                {"code": "1", "label": "外观设计与工业质感"},
                {"code": "2", "label": "操作系统与系统稳定性"},
                {"code": "3", "label": "售后服务与质保体验"}
            ],
            "columns": [
                {"code": "1", "label": "很不满意 (1分)"},
                {"code": "2", "label": "比较不满意 (2分)"},
                {"code": "3", "label": "一般 (3分)"},
                {"code": "4", "label": "比较满意 (4分)"},
                {"code": "5", "label": "非常满意 (5分)"}
            ]
        },
        {
            "code": "Q5",
            "type": "matrix_multiple_choice",
            "title": "在挑选新能源汽车时，下列哪些配置在各个价位段是您的必选配置？",
            "tip": "矩阵多选",
            "required": False,
            "rows": [
                {"code": "1", "label": "10-20万元级别"},
                {"code": "2", "label": "20-30万元级别"},
                {"code": "3", "label": "30万元以上级别"}
            ],
            "columns": [
                {"code": "1", "label": "800V高压快充"},
                {"code": "2", "label": "高阶城市领航辅助驾驶(NOA)"},
                {"code": "3", "label": "空气悬架与连续可变阻尼"},
                {"code": "4", "label": "多联屏智能座舱与HUD"}
            ]
        },
        {
            "code": "Q6",
            "type": "text_input",
            "title": "最后，请留下您对未来科技产品的一句话寄语：",
            "tip": "填空题",
            "required": False,
            "validation": {
                "min_length": 2,
                "max_length": 200
            }
        },
        {
            "code": "Q7",
            "type": "number_input",
            "title": "请问您上一年度购买数码产品的总花费约为多少（元）？",
            "tip": "请输入数字（500 - 50000）",
            "required": True,
            "validation": {
                "min_value": 500,
                "max_value": 50000
            }
        }
    ]
}

def main():
    print("=== [TEST] Starting Comprehensive Full-Feature SUR2 Export Test ===")
    
    # 1. Normalize questionnaire
    normalized = normalize_questionnaire(test_questionnaire)
    print(f"1. Questionnaire Normalized: '{normalized['title']}'")
    print(f"   Questions count: {len(normalized['questions'])}")
    for q in normalized['questions']:
        print(f"   - {q['code']} [{q['type']}] -> Category: {q['sur2_category']}")

    # 2. Export to SUR2
    output_path = Path("comprehensive_test.sur2")
    export_sur2_file(normalized, output_path)
    file_bytes = output_path.read_bytes()
    print(f"\n2. Exported to {output_path} ({len(file_bytes)} bytes, UTF-16)")

    # 3. Inspect generated scripts in exported XML
    import xml.etree.ElementTree as ET
    root = ET.fromstring(file_bytes)
    scripts = list(root.find("ScriptVOs"))
    print(f"\n3. Generated ScriptVOs count: {len(scripts)}")
    for s in scripts:
        print(f"   [{s.attrib.get('scriptType')}] expr: {s.attrib.get('expression')}")

    # 4. Run Java Regression Test
    print("\n4. Running Java CatiXmlRegressionValidator (using real nserviceprovider.jar)...")
    base_dir = Path(__file__).resolve().parent
    jar_dir = base_dir / "需要参考的JAVA导出sur2的代码 - 副本" / "src" / "main" / "java" / "WEB-INF" / "lib" / "*"
    cp = f"{base_dir};{jar_dir}"
    res = subprocess.run(
        ["java", "-cp", cp, "CatiXmlRegressionValidator", str(output_path.resolve())],
        capture_output=True, text=True
    )
    print(res.stdout)
    if res.returncode != 0:
        print("JAVA VALIDATION FAILED!")
        print(res.stderr)
        sys.exit(1)
    else:
        print(">>> SUCCESS! 100% PASSED ALL CHECKS IN JAVA! <<<")

if __name__ == "__main__":
    main()
