"""Bounded condition partition analysis. Never label partial search exhaustive."""
from itertools import combinations, product
from math import prod
from backend.app.schemas.questionnaire import ReviewIssue
from backend.app.services.survey_conditions import leaves, resolve_question, evaluate_condition, numeric, filled
from backend.app.services.survey_flow import effective_rules, outcome_for, rule_condition

LIMIT = 4096


def assignments(nodes, questions, include_missing=False):
    refs = {}
    for node in nodes:
        for leaf in leaves(node):
            q = resolve_question(questions,leaf.questionId)
            refs.setdefault(q.id,(q,[]))[1].append(leaf)
    domains = []
    for q,terms in refs.values():
        values = [v for t in terms for v in (t.value if isinstance(t.value,list) else [t.value]) if v is not None]
        if q.type == 'number_input':
            bounds = sorted({numeric(v) for v in values} | {numeric(v) for v in (q.minValue,q.maxValue) if v is not None})
            points = set(bounds)
            if bounds:
                points.update((bounds[0]-1,bounds[-1]+1))
                points.update((a+b)/2 for a,b in zip(bounds,bounds[1:]))
            else:
                points.add(numeric(0))
            candidates = [p for p in sorted(points) if (q.minValue is None or p>=numeric(q.minValue)) and (q.maxValue is None or p<=numeric(q.maxValue))]
        elif q.type == 'text':
            sentinel = '__other__'
            while sentinel in values:
                sentinel += '_'
            candidates = list(dict.fromkeys([str(v) for v in values]+[sentinel]))
        elif q.type == 'matrix':
            candidates = [{'sample':'answered'}]
        else:
            codes = [o.code for o in q.options or []]
            if q.type in ('rating','nps') and not codes:
                low = q.minScore if q.minScore is not None else (0 if q.type=='nps' else 1)
                high = q.maxScore if q.maxScore is not None else (10 if q.type=='nps' else low)
                if high-low > LIMIT:
                    return None
                codes = [str(i) for i in range(low,high+1)]
            if q.type in ('multiple_choice','ranking'):
                if len(codes)>10:
                    return None
                candidates = []
                for count in range(1,len(codes)+1):
                    if q.minSelect is not None and count<q.minSelect or q.maxSelect is not None and count>q.maxSelect:
                        continue
                    for combo in combinations(codes,count):
                        if count>1 and any(o.code in combo and o.isExclusive for o in q.options or []):
                            continue
                        if any(set(pair)<=set(combo) for pair in q.mutexPairs or []):
                            continue
                        candidates.append(list(combo))
            else:
                candidates = codes
        if include_missing or not q.isRequired:
            candidates = [None]+candidates
        domains.append(candidates)
    if prod(len(d) for d in domains)>LIMIT:
        return None
    return [dict(zip(refs,values)) for values in product(*domains)]


def analyze_conditions(data):
    result=[]
    def issue(code,message,q,blocking=True):
        result.append(ReviewIssue(code=code,message=message,questionId=q.id,sourceIds=q.sourceIds,blocking=blocking))
    display={}
    for q in data.questions:
        routes=[]
        for rule in effective_rules(q):
            node=rule_condition(q,rule)
            if rule.action in ('show','hide'):
                target=resolve_question(data.questions,rule.targetQuestionId)
                display.setdefault(target.id,[]).append((rule.action,node))
            else:
                routes.append((outcome_for(rule) or resolve_question(data.questions,rule.targetQuestionId).id,node))
        for (dest_a,a),(dest_b,b) in combinations(routes,2):
            if dest_a==dest_b:
                continue
            cases=assignments([a,b],data.questions)
            if cases is None:
                issue('FLOW_ANALYSIS_LIMIT','分支组合超过自动检查上限，需拆分规则后再导出，不能假定分支互斥。',q)
            elif any(evaluate_condition(a,data.questions,c) is True and evaluate_condition(b,data.questions,c) is True for c in cases):
                issue('OVERLAPPING_ROUTES','不同跳转／结束规则存在重叠答案，请改为互斥条件。',q)
    for q in data.questions:
        rules=display.get(q.id,[])
        if not rules:
            continue
        # A required source may itself be hidden/skipped; local analysis must
        # over-approximate missing states rather than claim it is always answered.
        cases=assignments([n for _,n in rules],data.questions,include_missing=True)
        if cases is None:
            issue('REACHABILITY_PARTIAL','条件组合较多，未穷尽检查该题是否可达。',q,False)
            continue
        possible=any(all((evaluate_condition(n,data.questions,c) is True) if action=='show'
                         else (evaluate_condition(n,data.questions,c) is not True) for action,n in rules) for c in cases)
        if not possible:
            issue('UNREACHABLE_QUESTION','显示条件互相矛盾或被隐藏条件完全覆盖，该题无法显示。',q)
    all_nodes=[rule_condition(q,r) for q in data.questions for r in effective_rules(q)]
    cases=assignments(all_nodes,data.questions)
    if cases is not None:
        from backend.app.services.survey_flow import evaluate_survey
        reachable=set()
        for case in cases:
            reachable.update(q.id for q in evaluate_survey(data,case)['active'])
        for q in data.questions:
            if q.id not in reachable and not (q.isHidden or q.isSilentRecord or q.audience=='system'):
                if not any(i.code=='UNREACHABLE_QUESTION' and i.questionId==q.id for i in result):
                    issue('UNREACHABLE_QUESTION','在合法条件分区中没有可到达此题的执行路径。',q)
    elif data.questions:
        issue('REACHABILITY_PARTIAL','全流程答案组合超过检查上限，已执行局部检查，未穷尽所有路径。',data.questions[0],False)
    return result
