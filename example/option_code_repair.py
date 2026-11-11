"""
重复选项编号安全修复器 (源自 qav3/option_code_repair.py)
核心特性:
1. 识别 Word 原文表格中选项编号重复的情况 (例如表格同一列中多次出现编号 1、2)。
2. 基于表格单元格的物理位置证据 (location: .../tr/tc/p)，确认每个选项都在独立的真实行中。
3. 检查文档和 candidate 中是否有对重复旧编号的逻辑引用；若存在引用歧义则严正报错，拒绝盲目改号。
4. 在无歧义的前提下，安全为机器内部分配唯一 code，同时以 source_code 忠实保留原文编号，并记录 option_code_repairs。
"""
import copy
import re
from collections import Counter, defaultdict

from schema_validator import Sur2ValidationError


def _text(value):
    return re.sub(r'\s+', '', str(value or ''))


def _references(value, question_codes, code):
    if isinstance(value, dict):
        question = value.get('question_code') or value.get('question') or value.get('source_question')
        option = value.get('option_code', value.get('option'))
        if question in question_codes and str(option).strip() == code:
            return True
        return any(_references(item, question_codes, code) for item in value.values())
    if isinstance(value, list):
        return any(_references(item, question_codes, code) for item in value)
    return False


def repair_duplicate_option_codes(candidate, document):
    if not isinstance(candidate, dict):
        return candidate
    result = copy.deepcopy(candidate)
    blocks = {b['id']: b for b in document.get('blocks', [])}
    for question in result.get('questions', []):
        if not isinstance(question, dict):
            continue
        options = question.get('options')
        if not isinstance(options, list) or not options or not all(isinstance(o, dict) for o in options):
            continue
        codes = [str(o.get('code', '')).strip() for o in options]
        duplicates = {c for c, count in Counter(codes).items() if c and count > 1}
        if not duplicates:
            continue
        rows = defaultdict(list)
        for ref in question.get('source_ids', []):
            block = blocks.get(ref, {})
            match = re.fullmatch(r'(.*/tr\d+)/tc\d+/p\d+', block.get('location', ''))
            if match:
                rows[match[1]].append(block)
        used = set(codes)
        for code in sorted(duplicates):
            indexes = [i for i, c in enumerate(codes) if c == code]
            if len({_text(options[i].get('label')) for i in indexes}) != len(indexes):
                continue
            evidence = {}
            for i in indexes:
                matches = [(row, cells) for row, cells in rows.items()
                           if any(_text(b['text']) == _text(options[i].get('label')) for b in cells)
                           and any(str(b['text']).strip() == code for b in cells)]
                if len(matches) != 1:
                    break
                evidence[i] = matches[0]
            if len(evidence) != len(indexes) or len({v[0] for v in evidence.values()}) != len(indexes):
                continue
            names = {str(question.get('code', '')), str(question.get('source_code', ''))} - {''}
            ambiguous = _references(candidate, names, code)
            for name in names:
                pattern = rf'(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])[^\n]{{0,24}}?(?:选择|选中|选项|选)\s*{re.escape(code)}(?![A-Za-z0-9])|#{re.escape(name)}-{re.escape(code)}(?:-|#)'
                ambiguous = ambiguous or any(re.search(pattern, b['text']) for b in blocks.values())
            if ambiguous:
                labels = '、'.join(str(options[i].get('label')) for i in indexes)
                raise Sur2ValidationError(f"{question.get('code')} 原题 {question.get('source_code')} 的编号 {code} 对应多个选项（{labels}），已有规则引用，存在歧义，不能自动改号")
            for position, i in enumerate(indexes):
                options[i]['source_code'] = code
                options[i]['source_ids'] = [b['id'] for b in evidence[i][1]]
                if position == 0:
                    continue
                number = int(code) + 1 if code.isdecimal() else 2
                replacement = str(number) if code.isdecimal() else f'{code}_{number}'
                while replacement in used:
                    number += 1
                    replacement = str(number) if code.isdecimal() else f'{code}_{number}'
                used.add(replacement)
                options[i]['code'] = replacement
                question.setdefault('option_code_repairs', []).append({
                    'option_index': i, 'source_code': code, 'code': replacement,
                    'label': options[i]['label'], 'source_ids': options[i]['source_ids'],
                    'reason': '原文表格编号重复；无歧义引用；保留选项顺序和原编号，仅分配唯一内部编号',
                })
                warnings = result.setdefault('warnings', [])
                if isinstance(warnings, list):
                    warnings.append(f"{question.get('code')} 选项“{options[i]['label'].strip()}”原编号 {code}，内部编号改为 {replacement}；未改变选项内容与顺序。")
    return result
