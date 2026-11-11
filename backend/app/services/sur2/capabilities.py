"""Verified format mappings; a Java round-trip is not an execution guarantee."""
from .rule_capabilities import semantic_capability

CAPABILITY_VERSION = 'sur2-docx-v2'
VERIFICATION_SCOPE = '依据本地格式文档、Java 类型与离线回归验证；不代表已经在目标调查平台完成脚本端到端执行验收。'


def capabilities():
    specs = [
        ('docx_text','DOCX 文本与表格','supported','正文、嵌套表格、文本框按文档顺序读取；页眉页脚单独核对。图片不在处理范围。','TopologyExtractor; test_docx_scope'),
        ('basic_questions','常见题型','supported','单选、多选、文本、数值、评分、NPS、排序与说明节点。','TYPE_MAP; Java EnumQuestionCategory'),
        ('matrix','三种矩阵','supported','每行单选、每行多选、逐格文本；保留行列编码。矩阵逐格分支需人工处理。','SFormQuestion/MFormQuestion/BFormQuestion; script.pdf 逐格引用'),
        ('conditions','复合条件与数值比较','supported','AND/OR/NOT、选择条件与数值比较；无答案采用未知语义；不支持回跳。','script.pdf 运算符、IF、GOTO'),
        ('answer_piping','前题答案插入文本','supported','单选、多选、填空、数值、评分、NPS答案，指定选项标题／开放项内容，单选矩阵行答案；字面“插入/引用/代入/带入 XX 题答案”标记会自动补齐变量引用，并按实际题目和选项位置编译。开放矩阵行及嵌套动态标题需人工处理。','script.pdf 第3、4、10页；textBindings；答案引用与 Java 往返回归'),
        ('option_visibility','按前题条件筛选选项','supported','普通单选／多选可按前题复合条件显示选项；未答条件不成立，隐藏时清除失效选择和开放项内容。矩阵行列条件、缺失附件型号数据需人工处理。','script.pdf 第3、4页 -D/-S/-V 与初始化；visibleWhen；运行时与 Java 往返测试'),
        ('hidden','静态隐藏','supported','QuestionSettingVO.showStrategy=Hidden；不等同静默记录或后台赋值。','Java EnumShowStrategy.Show/Hidden'),
        ('outcomes','成功／甄别／满额','supported','沿用现有三种结束状态映射；区分结束原因。','已有 SUR2 导出样例与 Java 格式回归'),
        ('interviewer','访员专用可见性','manual','tip 仅证实为普通提示，尚未确认访员与受访者的访问隔离。','Question2VO.tip 不提供受众属性证据'),
        ('visit_status','拒访／回访结束状态','supported','依据现有平台样例映射拒访53（End）、回访54（Callback）并生成独立结束节点；预约时间与外部回拨调度仍需在目标平台配置。','example/其他案例导出问卷.sur2 SampleStatusVO; Java 类型与往返测试'),
        ('silent','静默记录及后台赋值','manual','dumbQuestion 字段存在，但自动记录语义未验证。','Java QuestionSettingVO.dumbQuestion'),
        ('loop','循环／回圈','manual','script.pdf 说明了循环表达式，但没有可验证的问卷流程节点映射或目标平台导入执行结果；保留为 source-linked 人工处理项。','script.pdf 第10–13页；UnresolvedSemantic.loop；真实问卷验收集'),
        ('randomization','随机','manual','没有得到目标平台随机顺序的流程节点和导入执行验证；保留原文与来源。','UnresolvedSemantic.randomization；真实问卷验收集'),
        ('carry_forward','选项集合带入','manual','不等同于已支持的文本答案插入；缺少目标平台选项集合映射验证，保留为人工处理项。','UnresolvedSemantic.carry_forward；真实问卷验收集'),
        ('quota','配额','manual','没有可验证的样本池/配额节点映射，满额结束与配额控制分开保留。','UnresolvedSemantic.quota；真实问卷验收集'),
        ('text_conditions','文本比较和矩阵逐格分支','manual','保留条件，文本转义及矩阵条件执行尚未完成验证。','script.pdf 有引用语法，当前适配器未完成'),
    ]
    # Keep UI capability disclosure and the compiler's execution gate on the
    # same source of truth.  A semantic marked manual here can never quietly
    # become an executable SUR2 script in ``flow_adapter``.
    registry_keys = {
        'answer_piping': 'answer_binding',
        'option_visibility': 'option_visibility',
        'loop': 'loop',
        'randomization': 'randomization',
        'carry_forward': 'carry_forward',
        'quota': 'quota',
    }
    result = []
    for key, label, status, description, evidence in specs:
        semantic = registry_keys.get(key)
        if semantic:
            capability = semantic_capability(semantic)
            status = capability.status
            evidence = f'{evidence}; compiler registry: {capability.reason}'
        result.append(dict(key=key, label=label, status=status, description=description, evidence=evidence))
    return result
