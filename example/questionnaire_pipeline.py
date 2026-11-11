"""
证据链驱动的问卷抽取、保真校验与跨块合并流水线 (源自 qav3/questionnaire_pipeline.py)
核心特性:
1. validate_fidelity: 严格的保真度审查，校验 source_coverage 是否 100% 覆盖所有 Bxxxx 证据块。
2. _rewrite_question_references: 核心算法，将跨分块引用的题号进行自动映射改写（解决 Q10 引用 Q9 的跨块问题）。
3. merge_chunk_candidates: 确定性聚合多分块的大模型输出，自动将 JSON Pointer 偏移 (/questions/0 -> /questions/offset)。
4. generate_questionnaire: 闭环重试机制，结合大模型调用、选项重复编号自动修复与独立保真度审计。
"""
import copy
import json
import re
from pathlib import Path

from schema_validator import Sur2ValidationError, normalize_questionnaire, validate_exportable
from option_code_repair import repair_duplicate_option_codes

PROMPTS = Path(__file__).parent / 'prompts'
JSON_MARKER = '\n=== QUESTIONNAIRE_JSON_V1 ===\n'


def _require(condition, message):
    if not condition:
        raise Sur2ValidationError(message)


def _pointer(data, path):
    _require(isinstance(path, str) and path.startswith('/'), '规则绑定必须使用 JSON Pointer')
    value = data
    try:
        for key in path[1:].split('/'):
            key = key.replace('~1', '/').replace('~0', '~')
            value = value[int(key)] if isinstance(value, list) else value[key]
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise Sur2ValidationError(f'规则绑定目标不存在：{path}') from exc
    return value


def validate_fidelity(document, data):
    """保真度审计：确保原文证据块逐一覆盖，规则逐字引自原文，指针精准对应"""
    blocks = {b['id']: b['text'] for b in document['blocks']}
    questions = data['questions']
    codes = {q['code'] for q in questions}
    for q in questions:
        refs = q.get('source_ids')
        _require(isinstance(refs, list) and refs and all(isinstance(r, str) and r in blocks for r in refs), f"{q['code']} 缺少有效原文来源")
        _require(isinstance(q.get('source_code'), str) and q['source_code'].strip(), f"{q['code']} 缺少原题号映射")
        _require(not q.get('needs_confirmation'), f"{q['code']} 的题意或逻辑尚待确认")
    coverage = data.get('source_coverage')
    _require(isinstance(coverage, list), '缺少原文逐块覆盖清单')
    covered = []
    for entry in coverage:
        _require(isinstance(entry, dict), '来源覆盖条目必须是对象')
        source_id = entry.get('source_id')
        _require(isinstance(source_id, str) and source_id in blocks, f'来源覆盖引用不存在：{source_id}')
        covered.append(source_id)
        owners = entry.get('question_codes', [])
        _require(isinstance(owners, list) and all(isinstance(c, str) and c in codes for c in owners), f'{source_id} 引用不存在的题号')
        role = entry.get('role')
        _require(role in {'question', 'rule', 'context', 'metadata'}, f'{source_id} 来源分类无效')
        _require(bool(owners) or bool(entry.get('reason')), f'{source_id} 缺少内容去向说明')
        if role in {'question', 'rule'}:
            _require(bool(owners), f'{source_id} 问题/规则未关联题目')
        for owner in owners:
            q = next(q for q in questions if q['code'] == owner)
            _require(source_id in q['source_ids'], f'{source_id} 与 {owner} 的来源映射不一致')
    _require(len(covered) == len(set(covered)) and set(covered) == set(blocks), '原文覆盖不完整或重复，存在遗漏内容')
    rules = data.get('rules')
    _require(isinstance(rules, list), '缺少规则清单 rules')
    ids = set()
    for rule in rules:
        _require(isinstance(rule, dict), '规则必须是对象')
        rid = rule.get('id')
        _require(isinstance(rid, str) and rid and rid not in ids, '规则编号缺失或重复')
        ids.add(rid)
        kinds = {
            "required": r"/required$",
            "display": r"/logic/\d+/(?:kind|when)(?:/|$)",
            "jump": r"/logic/\d+/(?:kind|when|target)(?:/|$)",
            "terminate": r"/logic/\d+/(?:kind|when|outcome)(?:/|$)",
            "validation": r"/validation/",
            "randomization": r"/randomization/",
            "exclusive": r"/(?:options|rows|columns)/\d+/exclusive$",
            "open": r"/(?:options|rows|columns)/\d+/open$",
            "fixed_position": r"/(?:options|rows|columns)/\d+/fixed_position$",
            "default_selected": r"/(?:options|rows|columns)/\d+/default_selected$",
            "score": r"/(?:options|rows|columns)/\d+/score$",
        }
        _require(isinstance(rule.get("kind"), str) and rule["kind"] in kinds, f'{rid} 规则尚未实现：{rule.get("kind")}')
        refs, quote = rule.get('source_ids'), rule.get('raw_text')
        _require(isinstance(refs, list) and refs and all(isinstance(r, str) and r in blocks for r in refs), f'{rid} 缺少原文来源')
        _require(isinstance(quote, str) and quote.strip() and quote in '\n'.join(blocks[r] for r in refs), f'{rid} 的原文证据不匹配')
        owners = rule.get('question_codes')
        _require(isinstance(owners, list) and owners and all(isinstance(c, str) and c in codes for c in owners), f'{rid} 缺少规则适用题目')
        bindings = rule.get('bindings')
        _require(isinstance(bindings, list) and bindings, f'{rid} 未映射到 JSON 语义字段')
        for binding in bindings:
            _require(isinstance(binding, dict) and 'value' in binding, f'{rid} 规则绑定缺少值')
            path = binding.get('path', '')
            _require(isinstance(path, str) and re.match(r'^/questions/\d+/(?:logic/\d+|required|validation/[^/]+|randomization/[^/]+|options/\d+/(?:exclusive|open|fixed_position|default_selected|score)|rows/\d+/[^/]+|columns/\d+/[^/]+)(?:/|$)', path), f'{rid} 必须绑定到实际语义字段：{path}')
            _require(re.search(kinds[rule["kind"]], path), f'{rid} 规则种类与绑定字段不一致')
            qi = int(path.split('/')[2])
            _require(qi < len(questions) and questions[qi]['code'] in owners, f'{rid} 绑定题目不在适用范围内')
            if rule["kind"] in {"display", "jump", "terminate"}:
                logic_path = "/".join(path.split("/")[:5])
                logic = _pointer(data, logic_path)
                _require(isinstance(logic, dict) and logic.get("kind") == rule["kind"], f'{rid} 规则类型与实际动作不一致')
            actual = _pointer(data, path)
            _require(json.dumps(actual, sort_keys=True) == json.dumps(binding['value'], sort_keys=True), f'{rid} 规则值与 JSON 不一致：{path}')
    rule_sources = {ref for rule in rules for ref in rule['source_ids']}
    for entry in coverage:
        if entry['role'] == 'rule':
            _require(entry['source_id'] in rule_sources, f"{entry['source_id']} 规则块未进入规则清单")
    originals = {q['source_code'].upper().rstrip('.．') for q in questions}
    for block in document['blocks']:
        for code in re.findall(r'(?m)^\s*(Q\d+)[.．、:：\s]', block['text']):
            _require(code.upper() in originals, f'原文题目 {code} 未映射，可能漏题')


def _rewrite_question_references(value, code_map):
    """递归遍历并改写跨块引用题号 (核心解耦器：解决跨块引用如 Q10 引用 Q9)"""
    if isinstance(value, list):
        return [_rewrite_question_references(item, code_map) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in {"question_code", "question", "source_question", "target", "target_question", "target_question_code"} and isinstance(item, str):
            result[key] = code_map.get(item.upper().rstrip(".\uFF0E\u3001:\uFF1A"), item)
        else:
            result[key] = _rewrite_question_references(item, code_map)
    return result


def merge_chunk_candidates(plan, candidates):
    """按清单顺序确定性合并多分块的大模型输出，无损保留溯源和跨块引用"""
    chunks = plan.get("chunks") if isinstance(plan, dict) else None
    manifest_questions = plan.get("questions") if isinstance(plan, dict) else None
    source_code_map = plan.get("source_code_map") if isinstance(plan, dict) else None
    _require(isinstance(chunks, list) and isinstance(manifest_questions, list) and isinstance(source_code_map, dict), "分段计划无效")
    _require(len(chunks) == len(candidates), "分段候选与计划数量不一致")

    merged = {
        "title": "",
        "questionnaire": {},
        "variables": [],
        "questions": [],
        "warnings": [],
        "source_coverage": [],
        "rules": [],
    }
    seen_questions, seen_coverage, seen_rule_ids = set(), set(), set()
    for chunk, candidate in zip(chunks, candidates):
        _require(isinstance(candidate, dict), f"{chunk.get('id', '分段')} 候选不是 JSON 对象")
        if not merged["title"]:
            merged["title"] = str(candidate.get("title") or "")
        if not merged["questionnaire"] and isinstance(candidate.get("questionnaire"), dict):
            merged["questionnaire"] = copy.deepcopy(candidate["questionnaire"])
        for variable in candidate.get("variables", []):
            if variable not in merged["variables"]:
                merged["variables"].append(copy.deepcopy(variable))
        for warning in candidate.get("warnings", []):
            if warning not in merged["warnings"]:
                merged["warnings"].append(warning)

        raw_questions = candidate.get("questions")
        _require(isinstance(raw_questions, list), f"{chunk.get('id', '分段')} 缺少 questions")
        local_code_map = {}
        prepared_questions = []
        for raw_question in raw_questions:
            _require(isinstance(raw_question, dict), "分段题目必须是对象")
            source_code = str(raw_question.get("source_code") or "").upper().rstrip(".\uFF0E\u3001:\uFF1A")
            _require(source_code in source_code_map, f"分段题目没有可解析的原题号：{source_code}")
            target_code = source_code_map[source_code]
            _require(target_code not in seen_questions, f"分段重复产生题目：{target_code}")
            local_code = str(raw_question.get("code") or "").upper().rstrip(".\uFF0E\u3001:\uFF1A")
            if local_code:
                local_code_map[local_code] = target_code
            local_code_map[source_code] = target_code
            prepared_questions.append((target_code, raw_question))
            seen_questions.add(target_code)

        local_offset = len(merged["questions"])
        for target_code, raw_question in prepared_questions:
            question = _rewrite_question_references(copy.deepcopy(raw_question), {**source_code_map, **local_code_map})
            question["code"] = target_code
            question["source_code"] = str(raw_question["source_code"]).upper().rstrip(".\uFF0E\u3001:\uFF1A")
            merged["questions"].append(question)

        raw_coverage = candidate.get("source_coverage")
        _require(isinstance(raw_coverage, list), f"{chunk.get('id', '分段')} 缺少 source_coverage")
        for raw_entry in raw_coverage:
            _require(isinstance(raw_entry, dict) and isinstance(raw_entry.get("source_id"), str), "分段来源覆盖条目无效")
            source_id = raw_entry["source_id"]
            _require(source_id not in seen_coverage, f"原文块重复覆盖：{source_id}")
            seen_coverage.add(source_id)
            entry = _rewrite_question_references(copy.deepcopy(raw_entry), {**source_code_map, **local_code_map})
            entry["question_codes"] = [local_code_map.get(str(code).upper(), source_code_map.get(str(code).upper(), code)) for code in entry.get("question_codes", [])]
            merged["source_coverage"].append(entry)

        raw_rules = candidate.get("rules")
        _require(isinstance(raw_rules, list), f"{chunk.get('id', '分段')} 缺少 rules")
        for raw_rule in raw_rules:
            _require(isinstance(raw_rule, dict), "分段规则必须是对象")
            rule = _rewrite_question_references(copy.deepcopy(raw_rule), {**source_code_map, **local_code_map})
            rule["question_codes"] = [local_code_map.get(str(code).upper(), source_code_map.get(str(code).upper(), code)) for code in rule.get("question_codes", [])]
            rule_id = str(rule.get("id") or "")
            if not rule_id or rule_id in seen_rule_ids:
                rule_id = f"R{len(merged['rules']) + 1}"
            rule["id"] = rule_id
            seen_rule_ids.add(rule_id)
            bindings = []
            for binding in rule.get("bindings", []):
                binding = _rewrite_question_references(copy.deepcopy(binding), {**source_code_map, **local_code_map})
                path = binding.get("path")
                if isinstance(path, str):
                    match = re.match(r"^/questions/(\d+)(/.*)?$", path)
                    if match:
                        binding["path"] = f"/questions/{local_offset + int(match.group(1))}{match.group(2) or ''}"
                bindings.append(binding)
            rule["bindings"] = bindings
            merged["rules"].append(rule)

    expected_codes = {entry["code"] for entry in manifest_questions}
    _require({question["code"] for question in merged["questions"]} == expected_codes, "分段合并后仍缺少原题")
    return merged


def _response_json(client, model, instructions, payload):
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}
        ],
        response_format={"type": "json_object"},
        temperature=0.0
    )
    raw = response.choices[0].message.content.strip()
    if raw.startswith('```json') and raw.endswith('```'):
        raw = raw[7:-3].strip()
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise Sur2ValidationError(f'模型返回的 JSON 无法解析：{exc}') from exc
    _require(isinstance(value, dict), '模型返回的 JSON 顶层必须为对象')
    return value


def generate_questionnaire(client, model, document, *, diagnostics=None):
    """端到端大模型生成问卷与自愈校验流水线"""
    _require(isinstance(document, dict) and isinstance(document.get('blocks'), list) and document['blocks'], '缺少文档证据块')
    _require(not document.get('warnings'), '文档存在未识别内容或修订：' + '；'.join(document.get('warnings', [])))
    structure_prompt = (PROMPTS / 'sur2_structure.md').read_text(encoding='utf-8')
    audit_prompt = (PROMPTS / 'questionnaire_audit.md').read_text(encoding='utf-8')
    previous, errors = None, []
    for attempt in range(2):
        try:
            candidate = _response_json(client, model, structure_prompt,
                {'document': document, 'previous_candidate': previous, 'repair_errors': errors})
            previous = candidate
            if diagnostics is not None:
                diagnostics.append({'attempt': attempt + 1, 'candidate': candidate})
            prepared = repair_duplicate_option_codes(candidate, document)
            previous = prepared
            if diagnostics is not None and prepared != candidate:
                diagnostics[-1]['prepared_candidate'] = prepared
            normalized = normalize_questionnaire(prepared)
            validate_fidelity(document, normalized)
            validate_exportable(normalized)
            audit = _response_json(client, model, audit_prompt, {'document': document, 'questionnaire': normalized})
            if diagnostics is not None:
                diagnostics[-1]['audit'] = audit
            _require(isinstance(audit.get('issues'), list), '独立审查未返回 issues')
            _require(not audit['issues'], '独立审查发现遗漏或语义变化：' + json.dumps(audit['issues'], ensure_ascii=False))
            for key, expected in [('checked_questions', {q['code'] for q in normalized['questions']}), ('checked_rules', {r['id'] for r in normalized['rules']})]:
                values = audit.get(key)
                _require(isinstance(values, list) and all(isinstance(x, str) for x in values) and len(values) == len(set(values)) and set(values) == expected, f'独立审查覆盖不完整：{key}')
            normalized['source_document'] = document
            normalized['fidelity_audit'] = {'status': 'passed', 'attempts': attempt + 1, **audit}
            return normalized
        except Sur2ValidationError as exc:
            errors = [str(exc)]
            if isinstance(previous, dict):
                coverage = previous.get('source_coverage', [])
                covered = {x.get('source_id') for x in coverage if isinstance(x, dict) and isinstance(x.get('source_id'), str)} if isinstance(coverage, list) else set()
                missing = [b['id'] for b in document['blocks'] if b['id'] not in covered]
                if missing:
                    errors.append(f"原文覆盖还缺少 {len(missing)} 个来源块，例如 {', '.join(missing[:8])}；必须返回完整问卷，不能只修正报错题或返回前半部分")
                repaired_codes = [q.get('code') for q in previous.get('questions', []) if isinstance(q, dict) and q.get('option_code_repairs')]
                if repaired_codes:
                    errors.append("以下题目的原文重复编号已由代码分配唯一内部编号：" + ', '.join(repaired_codes) + "。保留 source_code/source_ids/option_code_repairs；重新判断 needs_confirmation，仅在没有其他歧义时清除，禁止改回重复内部编号")
            if diagnostics is not None:
                diagnostics.append({'attempt': attempt + 1, 'error': str(exc)})
    raise Sur2ValidationError('完整性校验未通过（已修复重试一次）：' + '；'.join(errors))


def render_txt(data):
    """将标准问卷渲染为人类可读文本，文末附带无损 JSON 附录"""
    lines = [data.get('title', ''), '说明：正文供阅读，文末 JSON 附录保留全部结构与来源，不应删去。']
    for q in data['questions']:
        lines += ['', f"{q['code']}.（{q.get('type_label', q['type'])}）【{q.get('category', '')}】", f"原题号：{q.get('source_code', q['code'])}", q['title']]
        for field, label in [('options', '选项'), ('rows', '矩阵行'), ('columns', '矩阵列')]:
            if q.get(field):
                lines.append(label + '：')
                for item in q[field]:
                    original = item.get('source_code')
                    suffix = f"（原编号 {original}）" if original is not None and str(original) != str(item['code']) else ""
                    lines.append(f"{item['code']}. {item['label']}{suffix}")
        lines += ['备注：', q.get('note', ''), '必答：' + ('是' if q.get('required') else '否')]
        for rule in data.get('rules', []):
            if q['code'] in rule.get('question_codes', []):
                lines.append(f"[{rule['id']}] {rule.get('raw_text', '')}")
        for key in ('logic', 'validation', 'randomization'):
            if q.get(key):
                lines.append(key + '：' + json.dumps(q[key], ensure_ascii=False))
    return '\n'.join(lines) + JSON_MARKER + json.dumps(data, ensure_ascii=False, indent=2)


def read_txt_json(text):
    """从 TXT 的 JSON 附录中无损读取原始问卷数据"""
    _require(JSON_MARKER in text, 'TXT 不含完整 JSON 附录，不能宣称无损恢复')
    try:
        data = json.loads(text.split(JSON_MARKER, 1)[1])
    except json.JSONDecodeError as exc:
        raise Sur2ValidationError('TXT 的 JSON 附录损坏') from exc
    _require(isinstance(data, dict), 'TXT 的 JSON 附录必须是对象')
    return data
