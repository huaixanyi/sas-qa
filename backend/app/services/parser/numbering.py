"""Resolve Word list labels in document order without guessing unknown formats."""
import re

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def value(node, path, default=None):
    child = node.find('/'.join(W + name for name in path.split('/'))) if node is not None else None
    return child.get(W + 'val', default) if child is not None else default


def format_number(number, fmt):
    if fmt == 'decimal':
        return str(number)
    if fmt == 'decimalZero':
        return str(number).zfill(2)
    if fmt in ('upperLetter', 'lowerLetter') and number > 0:
        text = ''
        while number:
            number, digit = divmod(number - 1, 26)
            text = chr(65 + digit) + text
        return text if fmt == 'upperLetter' else text.lower()
    if fmt in ('upperRoman', 'lowerRoman') and 0 < number < 4000:
        text = ''
        for size, digits in [(1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'),
                             (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'),
                             (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]:
            count, number = divmod(number, size)
            text += digits * count
        return text if fmt == 'upperRoman' else text.lower()
    raise ValueError(f'未支持的编号格式或数值：{fmt}/{number}')


class NumberingResolver:
    def __init__(self, document):
        self.styles = {s.get(W + 'styleId'): s for s in document.styles.element}
        try:
            root = document.part.numbering_part.element
        except KeyError:
            root = []
        self.nums = {n.get(W + 'numId'): n for n in root if n.tag == W + 'num'}
        self.abstracts = {n.get(W + 'abstractNumId'): n for n in root if n.tag == W + 'abstractNum'}
        self.counters = {}

    def properties(self, paragraph):
        pr = paragraph.find(W + 'pPr')
        style_id = value(pr, 'pStyle')
        chain, seen, style = [pr], set(), style_id
        while style and style not in seen:
            seen.add(style)
            node = self.styles.get(style)
            if node is None:
                break
            chain.append(node.find(W + 'pPr'))
            style = value(node, 'basedOn')
        num_id = next((v for p in chain if (v := value(p, 'numPr/numId')) is not None), None)
        level = next((v for p in chain if (v := value(p, 'numPr/ilvl')) is not None), None)
        return style_id, num_id, level

    def resolve(self, paragraph, story='body'):
        style_id, num_id, level = self.properties(paragraph)
        info = {'styleId': style_id} if style_id else {}
        if num_id is None or num_id == '0':
            return '', info
        detail = {'numId': num_id, 'level': level, 'status': 'unresolved'}
        info['numbering'] = detail
        try:
            num = self.nums.get(num_id)
            abstract_id = value(num, 'abstractNumId')
            abstract = self.abstracts.get(abstract_id)
            if abstract is None or abstract.find(W + 'numStyleLink') is not None:
                raise ValueError('编号定义缺失或使用未支持的编号样式链接')
            detail['abstractNumId'] = abstract_id
            definitions = {int(n.get(W + 'ilvl')): n for n in abstract if n.tag == W + 'lvl'}
            # Paragraph styles can select the level without an explicit ilvl.
            if level is None:
                matched = [i for i, n in definitions.items() if style_id and value(n, 'pStyle') == style_id]
                level = matched[0] if len(matched) == 1 else 0
            level = int(level)
            detail['level'] = level
            starts = {}
            for override in num.findall(W + 'lvlOverride'):
                index = int(override.get(W + 'ilvl'))
                replacement = override.find(W + 'lvl')
                if replacement is not None:
                    definitions[index] = replacement
                start = value(override, 'startOverride')
                if start is not None:
                    starts[index] = int(start)
            current = definitions.get(level)
            if current is None:
                raise ValueError('编号层级定义缺失')
            key = (story, num_id)
            counters = self.counters.setdefault(key, {})
            for index, definition in definitions.items():
                if index > level:
                    restart = int(value(definition, 'lvlRestart', str(index)))
                    if restart and level < restart:
                        counters.pop(index, None)
            def start_at(index):
                return starts.get(index, int(value(definitions.get(index), 'start', '0')))
            counters[level] = counters[level] + 1 if level in counters else start_at(level)
            pattern = value(current, 'lvlText')
            fmt = value(current, 'numFmt', 'decimal')
            detail.update(template=pattern, format=fmt)
            if pattern is None:
                raise ValueError('编号模板缺失')
            if fmt == 'none':
                label = ''
            elif fmt == 'bullet':
                # Private-use glyphs cannot be recovered without font rendering.
                if any('\ue000' <= c <= '\uf8ff' for c in pattern):
                    raise ValueError('项目符号使用字体专有字符，无法可靠还原')
                label = pattern
            else:
                def substitute(match):
                    index = int(match[1]) - 1
                    definition = definitions.get(index)
                    if definition is None or index > level:
                        raise ValueError('编号模板引用无效层级')
                    legal = current.find(W + 'isLgl')
                    is_legal = legal is not None and legal.get(W + 'val', '1').lower() not in ('0', 'false', 'off')
                    effective_format = 'decimal' if is_legal else value(definition, 'numFmt', 'decimal')
                    return format_number(counters.get(index, start_at(index)), effective_format)
                label = re.sub(r'%([1-9])', substitute, pattern)
                if '%' in label:
                    raise ValueError('未支持的编号模板')
            detail.update(label=label, status='resolved')
            return label, info
        except (ValueError, TypeError, AttributeError) as error:
            detail['reason'] = str(error)
            return '', info
