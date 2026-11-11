"""Deterministic global review of references after original codes are linked."""
from backend.app.schemas.questionnaire import Question, ReviewIssue
from backend.app.services.survey_conditions import leaves


def dependency_edges(questions: list[Question]) -> list[tuple[str, str, str, list[str]]]:
    """Return every linked cross-question edge in one graph.

    The direction is always *required source → dependent/target*.  Keeping
    data bindings, condition leaves and routes together makes cycles visible
    even when they span different semantic chunks or rule kinds.
    """
    known = {question.id for question in questions}
    edges: list[tuple[str, str, str, list[str]]] = []
    for owner in questions:
        for binding in owner.textBindings:
            if binding.sourceQuestionId in known:
                edges.append((binding.sourceQuestionId, owner.id, 'text_binding', binding.sourceIds))
        for rule in owner.logicRules or []:
            for leaf in leaves(rule.when) if rule.when else []:
                # A rule normally lives on the very question whose answer is
                # tested. That is not a dependency cycle; it is the rule's
                # trigger. Only a distinct condition source is a graph edge.
                if leaf.questionId in known and leaf.questionId != owner.id:
                    edges.append((leaf.questionId, owner.id, 'condition', rule.sourceIds))
            if rule.targetQuestionId in known:
                edges.append((owner.id, rule.targetQuestionId, rule.action, rule.sourceIds))
        for option in [*(owner.options or []), *(owner.rows or []), *(owner.columns or [])]:
            for leaf in leaves(option.visibleWhen) if option.visibleWhen else []:
                if leaf.questionId in known:
                    edges.append((leaf.questionId, owner.id, 'option_visibility', option.sourceIds))
    return edges


def _cyclic_components(questions: list[Question], edges: list[tuple[str, str, str, list[str]]]) -> list[tuple[set[str], list[str]]]:
    """Tarjan SCCs; a component with >1 node is a circular dependency."""
    adjacent = {question.id: [] for question in questions}
    edge_sources: dict[tuple[str, str], list[str]] = {}
    for source, target, _, source_ids in edges:
        adjacent[source].append(target)
        edge_sources.setdefault((source, target), []).extend(source_ids or [])
    counter, stack, active, index, low = 0, [], set(), {}, {}
    components: list[tuple[set[str], list[str]]] = []

    def visit(node: str) -> None:
        nonlocal counter
        index[node] = low[node] = counter
        counter += 1
        stack.append(node)
        active.add(node)
        for target in adjacent[node]:
            if target not in index:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in active:
                low[node] = min(low[node], index[target])
        if low[node] != index[node]:
            return
        component = set()
        while stack:
            target = stack.pop()
            active.remove(target)
            component.add(target)
            if target == node:
                break
        if len(component) > 1 or node in adjacent[node]:
            sources = []
            for source in component:
                for target in adjacent[source]:
                    if target in component:
                        sources.extend(edge_sources[(source, target)])
            components.append((component, list(dict.fromkeys(sources))))

    for question in questions:
        if question.id not in index:
            visit(question.id)
    return components


def review_dependencies(
    questions: list[Question], shared_option_links: list[dict] | None = None,
) -> list[ReviewIssue]:
    """Review the linked graph once every semantic chunk has been merged.

    Cross-chunk edges need no special inference: all source codes have already
    been linked to global IDs. Shared-table edges are checked here as explicit
    artefacts rather than relying on a transient option-repair side effect.
    """
    positions = {question.id: index for index, question in enumerate(questions)}
    by_code = {question.code.strip().upper(): question for question in questions if question.code}
    issues: list[ReviewIssue] = []
    edges = dependency_edges(questions)
    for owner in questions:
        owner_position = positions[owner.id]
        for binding in owner.textBindings:
            if binding.sourceQuestionId not in positions:
                issues.append(ReviewIssue(code='UNRESOLVED_TEXT_BINDING', questionId=owner.id,
                    message=f'答案引用来源未链接：{binding.sourceQuestionId}', sourceIds=binding.sourceIds))
            elif positions[binding.sourceQuestionId] >= owner_position:
                issues.append(ReviewIssue(code='FORWARD_REFERENCE', questionId=owner.id,
                    message='答案引用只能指向当前题之前的题目。', sourceIds=binding.sourceIds))
        for rule in owner.logicRules or []:
            if rule.when:
                for leaf in leaves(rule.when):
                    if leaf.questionId not in positions:
                        issues.append(ReviewIssue(code='UNRESOLVED_RULE_REFERENCE', questionId=owner.id,
                            message=f'逻辑条件来源未链接：{leaf.questionId}', sourceIds=rule.sourceIds))
                    elif positions[leaf.questionId] > owner_position:
                        issues.append(ReviewIssue(code='FORWARD_REFERENCE', questionId=owner.id,
                            message='逻辑条件不能引用后续题目。', sourceIds=rule.sourceIds))
            if rule.action == 'jump_to' and rule.targetQuestionId in positions and positions[rule.targetQuestionId] <= owner_position:
                issues.append(ReviewIssue(code='UNSUPPORTED_BACKWARD_JUMP', questionId=owner.id,
                    message='目标平台未验证回跳或循环跳转，已保留原规则待人工处理。', sourceIds=rule.sourceIds))
    for link in shared_option_links or []:
        code = str(link.get('questionCode') or '').strip().upper()
        question = by_code.get(code)
        table_source = link.get('tableSourceId')
        option_sources = set(link.get('optionSourceIds') or [])
        if not question or not table_source or not option_sources:
            issues.append(ReviewIssue(
                code='INVALID_SHARED_OPTION_LINK',
                questionId=question.id if question else None,
                message='共享选项表关联缺少题号、表格来源或选项来源，无法可靠复核。',
                sourceIds=[item for item in [table_source, *option_sources] if item],
                blocking=True,
            ))
            continue
        actual_sources = {source for option in question.options or [] for source in option.sourceIds}
        if not option_sources.issubset(actual_sources):
            issues.append(ReviewIssue(
                code='INVALID_SHARED_OPTION_LINK', questionId=question.id,
                message='共享选项表关联的选项来源未落入该题的实际选项。',
                sourceIds=[table_source, *sorted(option_sources)], blocking=True,
            ))
    for component, source_ids in _cyclic_components(questions, edges):
        labels = [next(question.code or question.id for question in questions if question.id == item) for item in sorted(component)]
        issues.append(ReviewIssue(
            code='CIRCULAR_DEPENDENCY', questionId=next(iter(component)),
            message=f'跨题引用、条件或跳转形成循环依赖：{" → ".join(labels)}。',
            sourceIds=source_ids, blocking=True,
        ))
    return issues
