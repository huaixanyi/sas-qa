"""
Word 文档无损物理证据提取器 (源自 qav3/word_parser.py)
核心特性:
1. 直接解析 docx 内部 XML，从底层保证时序不乱（保留段落、表格单元格的物理位置）。
2. 保留每个文本块的全局唯一编号 (B0001, B0002...) 及层级路径 (location)。
3. 提取表格合并信息 (gridSpan, vMerge) 与 Wingdings 符号 (如右箭头 →)。
4. 绝不随意压缩或改写原文，作为下游大模型与规则提取的“唯一事实证据源”。
"""
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

PARSER_VERSION = 'word-evidence-v3'
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

# Wingdings 符号映射字典 (如右指向箭头)
SYMBOLS = {("wingdings", "F0E0"): "→"}


def symbol_text(node):
    key = (node.get(W + "font", "").lower(), node.get(W + "char", "").upper())
    return SYMBOLS.get(key)


def clean_text(value: str) -> str:
    return re.sub(r'[ \t]+', ' ', value.replace('\x00', '')).strip()


def parse_docx(path: Path) -> str:
    """
    无损解析 .docx 文件，输出结构化证据块 JSON 字符串
    包含: blocks (id, text, location, kind, metadata), warnings
    """
    blocks, warnings = [], []

    def emit(text, location, kind='paragraph', **metadata):
        if text.strip():
            blocks.append({'id': f'B{len(blocks) + 1:04d}', 'text': text,
                           'location': location, 'kind': kind, **metadata})

    def inline(node):
        parts = []
        for child in node:
            tag = child.tag
            if tag == W + 'p':
                continue
            if tag in {W + 't', W + 'delText', W + 'instrText'}:
                parts.append(child.text or '')
            elif tag == W + 'sym':
                parts.append(symbol_text(child) or f'[SYMBOL font={child.get(W + "font")} char={child.get(W + "char")}]')
            elif tag == W + 'tab':
                parts.append('\t')
            elif tag in {W + 'br', W + 'cr'}:
                parts.append('\n')
            elif tag in {W + 'footnoteReference', W + 'endnoteReference', W + 'commentReference'}:
                parts.append(f'[{tag.split("}")[-1]}:{child.get(W + "id", "")}]')
            else:
                parts.append(inline(child))
        return ''.join(parts)

    def visit(node, location):
        local = node.tag.split('}')[-1]
        if local in {'drawing', 'pict', 'object', 'altChunk'} or (local == 'sym' and symbol_text(node) is None):
            warnings.append(f'{location}: 含未识别的图片/图形/嵌入对象/符号，需人工核对')
        if local in {'ins', 'del', 'moveFrom', 'moveTo'}:
            warnings.append(f'{location}: 存在未接受的修订，需先确认最终版本')
        if node.tag == W + 'p':
            metadata = {}
            symbols = [{k.split("}")[-1]: v for k, v in n.attrib.items()} for n in node.iter(W + "sym")]
            if symbols:
                metadata["symbols"] = symbols
            num = node.find(f'{W}pPr/{W}numPr')
            if num is not None:
                metadata['numbering'] = {c.tag.split('}')[-1]: c.get(W + 'val') for c in num}
            style = node.find(f'{W}pPr/{W}pStyle')
            if style is not None:
                metadata['style'] = style.get(W + 'val')
            emit(inline(node), location, **metadata)
        if node.tag == W + 'tc':
            props = node.find(W + 'tcPr')
            if props is not None:
                metadata = {c.tag.split('}')[-1]: c.get(W + 'val', 'continue') for c in props
                            if c.tag in {W + 'gridSpan', W + 'vMerge'}}
                if metadata:
                    emit(json.dumps(metadata, ensure_ascii=False), location + '/merge', 'table_merge')
        counts = {}
        for child in node:
            name = child.tag.split('}')[-1]
            counts[name] = counts.get(name, 0) + 1
            visit(child, f'{location}/{name}{counts[name]}')

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        parts = ['word/document.xml'] + sorted(n for n in names if re.fullmatch(
            r'word/(?:header\d+|footer\d+|footnotes|endnotes|comments)\.xml', n))
        for name in parts:
            visit(ET.fromstring(archive.read(name)), name)
        for name in ('word/numbering.xml', 'word/styles.xml'):
            if name not in names:
                continue
            root = ET.fromstring(archive.read(name))
            if name.endswith('numbering.xml'):
                emit(ET.tostring(root, encoding='unicode'), name, 'numbering_definitions')
            else:
                for style in root.findall(W + 'style'):
                    if style.find(f'{W}pPr/{W}numPr') is not None:
                        emit(ET.tostring(style, encoding='unicode'), name, 'numbering_style')
    if not blocks:
        raise ValueError('Word 文档没有可提取的文本')
    return json.dumps({'parser_version': PARSER_VERSION, 'blocks': blocks,
                       'warnings': list(dict.fromkeys(warnings))}, ensure_ascii=False, indent=2)
