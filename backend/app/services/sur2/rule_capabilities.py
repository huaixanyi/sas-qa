"""Single compiler capability registry for RuleMap semantics.

The parser may understand more source semantics than SUR2 can safely execute.
Only entries marked ``supported`` may become executable flow/script output.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuleCapability:
    key: str
    status: str
    reason: str

    @property
    def compilable(self) -> bool:
        return self.status == 'supported'


_ACTIONS = {
    'show': RuleCapability('show', 'supported', '编译为 Initialize 显隐脚本'),
    'hide': RuleCapability('hide', 'supported', '编译为 Initialize 显隐脚本'),
    'jump_to': RuleCapability('jump_to', 'supported', '编译为 JumpProblem GOTO 脚本'),
    'terminate': RuleCapability('terminate', 'supported', '编译为目标平台结束节点跳转'),
}
_SEMANTICS = {
    'answer_binding': RuleCapability('answer_binding', 'supported', '编译为题干或选项中的答卷对象引用'),
    'option_visibility': RuleCapability('option_visibility', 'supported', '编译为选项显隐初始化脚本'),
    'loop': RuleCapability('loop', 'manual', '缺少已验证的目标平台循环流程映射'),
    'randomization': RuleCapability('randomization', 'manual', '缺少动态随机流程映射验证'),
    'carry_forward': RuleCapability('carry_forward', 'manual', '选项集合带入不是文本变量，尚无平台映射'),
    'quota': RuleCapability('quota', 'manual', '配额依赖样本池配置，尚无平台映射'),
    'matrix_branch': RuleCapability('matrix_branch', 'manual', '矩阵逐格分支尚无验证脚本映射'),
    'dynamic_binding': RuleCapability('dynamic_binding', 'manual', '组合动态文本尚无确定性变量映射'),
}


def action_capability(action: str) -> RuleCapability:
    return _ACTIONS.get(action, RuleCapability(action, 'manual', '未知规则动作不能编译'))


def semantic_capability(kind: str) -> RuleCapability:
    return _SEMANTICS.get(kind, RuleCapability(kind, 'manual', '未知语义不能编译'))


def all_capabilities() -> list[RuleCapability]:
    return [*_ACTIONS.values(), *_SEMANTICS.values()]
