"""
DOCX 文本与表格时序提取器 (Topology Extractor)
功能：
1. 遍历 docx 内部 OpenXML 节点 (doc.element.body.iterchildren)，严格保证段落与表格的时序一致。
2. 识别表格形态并归一化为统一结构与 Markdown：
   - 形态 A (垂直选项表/两列或三列): 选项标签 + 编码 + 跳题/说明
   - 形态 B (水平配额/键值表): 行0为选项名称，行1为编号/配额
   - 形态 C (矩阵量表/打分表): 行0为分值(1-10分/非常不满意...非常满意)，行1..N为测评维度
3. 提取特殊符号 (如 Wingdings 箭头 →) 与表格合并属性 (gridSpan, vMerge)。
4. 输出富拓扑信息块 (TopologyBlock) 与用于大模型/前端展示的高清晰度 Markdown。
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional
import docx
from .shared_options import shared_columns
from .numbering import NumberingResolver
from docx.text.paragraph import Paragraph
from docx.table import Table

# Wingdings 符号映射 (如右箭头)
WINGDINGS_SYMBOLS = {
    ("wingdings", "F0E0"): "→",
    ("wingdings", "f0e0"): "→",
    ("wingdings 2", "0050"): "✔",
    ("wingdings 2", "004F"): "✘",
}

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass
class TopologyBlock:
    id: str
    kind: str  # 'paragraph', 'table', 'heading', 'section_divider'
    text: str
    location: str
    order_index: int
    raw_data: Optional[Dict[str, Any]] = None
    table_morphology: Optional[str] = None  # 'choice_col', 'choice_row', 'matrix_rating', 'generic'
    markdown: Optional[str] = None
    story: str = 'body'


@dataclass
class TopologyResult:
    blocks: List[TopologyBlock]
    markdown_text: str
    full_raw_text: str
    word_count: int
    paragraph_count: int
    table_count: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    inferred_title: Optional[str] = None
    # Auxiliary document stories never participate in body execution order.
    story_blocks: List[TopologyBlock] = field(default_factory=list)


class TopologyExtractor:
    """Word 文档时序拓扑提取器"""

    @classmethod
    def extract_from_docx(cls, file_path: Path) -> TopologyResult:
        doc = docx.Document(str(file_path))
        blocks: List[TopologyBlock] = []
        story_blocks: List[TopologyBlock] = []
        counts = {'paragraph': 0, 'table': 0}
        numbering = NumberingResolver(doc)
        extraction_issues = []
        containers = []

        def record_numbering(info, source_id):
            detail = info.get('numbering', {})
            if detail.get('status') == 'unresolved':
                extraction_issues.append(dict(code='UNRESOLVED_NUMBERING',
                    message='Word 自动编号未能可靠还原：' + detail.get('reason', ''),
                    sourceIds=[source_id], blocking=True))

        def emit(text, location, story, kind='paragraph', raw_data=None):
            text = text.strip()
            if not text:
                return
            if containers:
                raw_data = {**(raw_data or {}), 'containers': list(containers)}
            target = blocks if story == 'body' else story_blocks
            if kind == 'paragraph' and re.match(r'^(?:第[一二三四五六七八九十]+部分|甄别问卷|主体问卷|访问员|【电访)', text):
                kind = 'heading'
            target.append(TopologyBlock(
                id=f'B{len(blocks) + len(story_blocks) + 1:04d}', kind=kind,
                text=text, location=location, order_index=len(target) + 1,
                raw_data=raw_data, story=story,
                table_morphology=raw_data.get('morphology') if raw_data else None,
                markdown=raw_data.get('markdown', text) if raw_data else text,
            ))
            record_numbering(raw_data or {}, target[-1].id)
            for item in (raw_data or {}).get('paragraphs', []):
                record_numbering(item, target[-1].id)

        def paragraph(node, owner, location, story):
            # Split at anchored text boxes instead of joining their paragraphs
            # into the outer paragraph or visiting their text twice.
            pending, segment, box_number = [], 0, 0
            label, info = numbering.resolve(node, story)
            def flush():
                nonlocal segment
                text = ''.join(pending).strip()
                pending.clear()
                if text:
                    segment += 1
                    if segment == 1 and label:
                        text = label + ' ' + text
                    emit(text, location if segment == 1 else f'{location}/segment{segment}', story,
                         raw_data=info if segment == 1 else None)
            def visit(element):
                nonlocal box_number
                tag = element.tag.split('}')[-1]
                if tag == 'txbxContent':
                    flush()
                    box_number += 1
                    walk(element, owner, f'{location}/textbox{box_number}', story)
                    return
                if tag == 't':
                    pending.append(element.text or '')
                elif tag == 'sym':
                    font = element.get(f'{W_NS}font', '').lower()
                    code = element.get(f'{W_NS}char', '').upper()
                    pending.append(WINGDINGS_SYMBOLS.get((font, code), f' [SYM {code}] '))
                elif tag == 'tab':
                    pending.append(' ')
                elif tag in ('br', 'cr'):
                    pending.append('\n')
                else:
                    for child in cls._xml_children(element):
                        visit(child)
            visit(node)
            flush()

        def walk(container, owner, prefix, story):
            p_index = table_index = 0
            for child in cls._block_children(container):
                tag = child.tag.split('}')[-1]
                if tag == 'p':
                    p_index += 1
                    if story == 'body':
                        counts['paragraph'] += 1
                    paragraph(child, owner, f'{prefix}/p{p_index}', story)
                elif tag == 'tbl':
                    table_index += 1
                    if story == 'body':
                        counts['table'] += 1
                    location = f'{prefix}/tbl{table_index}'
                    table = Table(child, owner)
                    if child.findall(f'.//{W_NS}tbl') or child.findall(f'.//{W_NS}txbxContent'):
                        # Container tables are structural wrappers. Emit their
                        # cell children once, keeping paragraph/table interleave.
                        containers.append(cls._container_geometry(table, location))
                        try:
                            seen = set()
                            for row_index, row in enumerate(table.rows, 1):
                                for column, cell in enumerate(row.cells, row.grid_cols_before + 1):
                                    if cell._tc in seen:
                                        continue
                                    seen.add(cell._tc)
                                    walk(cell._tc, cell, f'{location}/r{row_index}/c{column}', story)
                        finally:
                            containers.pop()
                    else:
                        def read_cell_paragraph(node, cell):
                            label, data = numbering.resolve(node, story)
                            text = cls._extract_paragraph_text(node, Paragraph(node, cell))
                            return ((label + ' ' if label else '') + text).strip(), data
                        info = cls._analyze_and_normalize_table(table, child, location, read_cell_paragraph)
                        emit(info['flat_text'], location, story, 'table', info)

        walk(doc.element.body, doc, 'body', 'body')
        seen_parts = set()
        for section in doc.sections:
            for story in ('header', 'footer'):
                for variant in ('', 'first_page_', 'even_page_'):
                    part_owner = getattr(section, variant + story)
                    if part_owner.is_linked_to_previous:
                        continue
                    part_name = str(part_owner.part.partname)
                    if part_name in seen_parts:
                        continue
                    seen_parts.add(part_name)
                    walk(part_owner._element, part_owner, f'{story}/{Path(part_name).stem}', story)

        full_raw_text = '\n'.join(b.text for b in blocks)
        full_markdown = '\n\n'.join(b.markdown or b.text for b in blocks)
        word_count = len(re.sub(r"\s+", "", full_raw_text))

        return TopologyResult(
            blocks=blocks,
            markdown_text=full_markdown,
            full_raw_text=full_raw_text,
            word_count=word_count,
            paragraph_count=counts['paragraph'],
            table_count=counts['table'],
            metadata={
                "source_file": file_path.name,
                "total_blocks": len(blocks),
                "story_block_count": len(story_blocks),
                "extraction_issues": extraction_issues,
            },
            story_blocks=story_blocks,
        )

    @staticmethod
    def _container_geometry(table, location):
        positions = {}
        for row_index, row in enumerate(table.rows, 1):
            for column, cell in enumerate(row.cells, row.grid_cols_before + 1):
                positions.setdefault(cell._tc, []).append((row_index, column))
        merges = []
        for coordinates in positions.values():
            if len(coordinates) > 1:
                rs, cs = zip(*coordinates)
                merges.append(dict(row=min(rs), column=min(cs),
                                   rowSpan=max(rs)-min(rs)+1, columnSpan=max(cs)-min(cs)+1))
        return dict(location=location, rowCount=len(table.rows),
                    columnCount=len(table.columns), merges=merges)

    @staticmethod
    def _xml_children(node):
        """Choose one compatibility representation, avoiding DrawingML/VML doubles."""
        if node.tag.split('}')[-1] == 'AlternateContent':
            choices = [c for c in node if c.tag.split('}')[-1] == 'Choice']
            fallback = [c for c in node if c.tag.split('}')[-1] == 'Fallback']
            return list((choices or fallback)[0]) if choices or fallback else []
        return list(node)

    @classmethod
    def _block_children(cls, node):
        for child in cls._xml_children(node):
            tag = child.tag.split('}')[-1]
            if tag in ('p', 'tbl'):
                yield child
            elif tag in ('sdt', 'sdtContent', 'customXml', 'ins', 'AlternateContent', 'Choice', 'Fallback'):
                yield from cls._block_children(child)

    @classmethod
    def _extract_paragraph_text(cls, p_node, p_obj: Paragraph) -> str:
        """Read the selected XML representation, including wrapped inline runs."""
        parts = []
        def visit(node):
            tag = node.tag.split('}')[-1]
            if tag == 't':
                parts.append(node.text or '')
            elif tag == 'sym':
                font = node.get(f'{W_NS}font', '').lower()
                code = node.get(f'{W_NS}char', '').upper()
                parts.append(WINGDINGS_SYMBOLS.get((font, code), f' [SYM {code}] '))
            elif tag == 'tab':
                parts.append(' ')
            elif tag in ('br', 'cr'):
                parts.append('\n')
            else:
                for child in cls._xml_children(node):
                    visit(child)
        visit(p_node)
        return ''.join(parts).strip()

    @classmethod
    def _analyze_and_normalize_table(
        cls, table: Table, tbl_node, location: str, paragraph_reader=None
    ) -> Dict[str, Any]:
        """
        分析表格形态，归一化并转译为规范的 Markdown 与结构化数据:
        - 形态 A (choice_col): 垂直选项列表 (列0: 选项文本, 列1: 编码/跳题, 或 列0: 编码, 列1: 选项)
        - 形态 B (choice_row): 水平选项列表 (行0: 选项名称, 行1: 编码/配额)
        - 形态 C (matrix_rating): 矩阵量表 (行0: 评分标题 1-10 分, 行1..N: 评测维度)
        - 形态 generic: 普通通用表格
        """
        raw_grid: List[List[str]] = []
        cells = []
        seen_cells = set()
        positions = {}
        paragraphs = []
        for row_index, row in enumerate(table.rows, 1):
            row_cells = []
            offset = row.grid_cols_before
            row_cells.extend([''] * offset)
            for column, cell in enumerate(row.cells, offset + 1):
                positions.setdefault(cell._tc, []).append((row_index, column))
                if cell._tc in seen_cells:
                    row_cells.append('')
                    continue
                seen_cells.add(cell._tc)
                texts = []
                for node in cls._block_children(cell._tc):
                    if node.tag != f'{W_NS}p':
                        continue
                    if paragraph_reader:
                        text, info = paragraph_reader(node, cell)
                    else:
                        text, info = cls._extract_paragraph_text(node, Paragraph(node, cell)), {}
                    texts.append(text)
                    if info:
                        paragraphs.append(dict(row=row_index, column=column, text=text, **info))
                text = ' '.join(texts)
                text = text.strip().replace("\r", " ").replace("\n", " ")
                text = re.sub(r"\s+", " ", text)
                row_cells.append(text)
                cells.append(dict(row=row_index, column=column,
                                  location=f'{location}/r{row_index}/c{column}', text=text))
            row_cells.extend([''] * row.grid_cols_after)
            raw_grid.append(row_cells)

        merges = []
        for coordinates in positions.values():
            if len(coordinates) > 1:
                rs, cs = zip(*coordinates)
                merges.append(dict(row=min(rs), column=min(cs),
                                   rowSpan=max(rs)-min(rs)+1, columnSpan=max(cs)-min(cs)+1))

        num_rows = len(raw_grid)
        num_cols = len(raw_grid[0]) if num_rows > 0 else 0

        # 空表格保护
        if num_rows == 0 or num_cols == 0:
            return {
                "morphology": "generic",
                "rows": [],
                "markdown": "",
                "flat_text": "",
                "options": [],
                "cells": cells,
                "location": location,
                "merges": merges,
                "paragraphs": paragraphs,
            }

        # 检查是否为单格的大标题表格（常见于 Word 问卷的模块标题横幅，如“第一部分 总体满意度”）
        if num_rows == 1 and num_cols == 1 and re.match(
            r'^(?:第[一二三四五六七八九十\d]+部分|甄别问卷|主体问卷|卷首语|模块|章节)', raw_grid[0][0]
        ):
            header_text = raw_grid[0][0]
            md = f"### {header_text}\n"
            return {
                "morphology": "banner_header",
                "rows": raw_grid,
                "markdown": md,
                "flat_text": header_text,
                "options": [],
                "cells": cells,
                "location": location,
                "merges": merges,
                "paragraphs": paragraphs,
            }

        morphology = "generic"
        extracted_options: List[Dict[str, Any]] = []

        # 评分量表特征检测词汇 (非常不满意/满意/差/好/分值/打分/1分-10分)
        all_table_text = " ".join(" ".join(r) for r in raw_grid)
        has_rating_keywords = bool(
            re.search(r"非常(?:不满意|满意|差|好)|分值|打分|\b1分\b|\b10分\b", all_table_text)
        )

        # 形态判断 1: 是否为打分量表 / 矩阵量表 (形态 C: matrix_rating)
        # 特征 A: 包含 10 列且含有评分关键词（如单行打分阶梯 1-10分）
        # 特征 B: 多行评测维度，每行包含 1分~10分打分梯度 (如 Q14 渠道评分矩阵)
        is_matrix = (num_cols >= 9 and has_rating_keywords) or (
            num_rows >= 3 and any("分" in c for c in raw_grid[1] if len(c) <= 4)
        )

        if shared_columns(raw_grid):
            morphology = "shared_options"
        elif is_matrix:
            morphology = "matrix_rating"

        # 形态判断 2: 是否为水平选项/配额表 (形态 B: choice_row)
        # 特征：严格2行多列 (如 2行 x 21列 城市列表)，行0全是文本名称，行1多是数字编码 (1, 2, 3...)
        elif num_rows == 2 and num_cols >= 4:
            row0_is_labels = all(len(c) > 0 for c in raw_grid[0])
            row1_is_codes = any(re.match(r"^\d+$|^TYPE\d*", c) for c in raw_grid[1])
            if row0_is_labels and row1_is_codes:
                morphology = "choice_row"
                for col_idx in range(num_cols):
                    lbl = raw_grid[0][col_idx]
                    cde = raw_grid[1][col_idx]
                    if lbl or cde:
                        extracted_options.append(
                            {"code": cde or str(col_idx + 1), "label": lbl}
                        )

        # 形态判断 3A: 双列并排选项表 (4列: [选项1, 编码1, 选项2, 编码2])
        if morphology == "generic" and num_cols == 4 and num_rows >= 1:
            col1_codes = [r[1].strip() for r in raw_grid if len(r) > 1 and r[1].strip()]
            col3_codes = [r[3].strip() for r in raw_grid if len(r) > 3 and r[3].strip()]
            if col1_codes and all(re.match(r"^\d+$|^[A-Za-z]\d*$", c) for c in col1_codes):
                if (not col3_codes) or all(re.match(r"^\d+$|^[A-Za-z]\d*$", c) for c in col3_codes):
                    morphology = "choice_col"
                    for r in raw_grid:
                        if len(r) >= 2 and (r[0].strip() or r[1].strip()):
                            extracted_options.append({
                                "code": r[1].strip() or str(len(extracted_options) + 1),
                                "label": r[0].strip(),
                            })
                    for r in raw_grid:
                        if len(r) >= 4 and (r[2].strip() or r[3].strip()):
                            extracted_options.append({
                                "code": r[3].strip() or str(len(extracted_options) + 1),
                                "label": r[2].strip(),
                            })
                    def _code_key(x):
                        c = x.get("code", "")
                        return int(c) if c.isdigit() else 9999
                    extracted_options.sort(key=_code_key)

        # 形态判断 3B: 垂直选项表 (形态 A: choice_col)
        # 特征：2 列至 4 列，每行表示一个独立选项
        # 涵盖两选项 (是/否 2行x2/3列) 及多选项表格
        if morphology == "generic" and 2 <= num_cols <= 4 and num_rows >= 1:
            # 排除纯注释或无编码的单行填空横条 (如 ['', '岁'] 或 ['年', '月', '（请记录）'])
            if num_rows == 1 and not any(re.match(r"^\d+$|^[A-Za-z]$", c.strip()) for c in raw_grid[0]):
                pass
            else:
                morphology = "choice_col"
                # 常见情况：Col 0 为选项文本，Col 1 为选项编码/跳题，或反之
                col0_looks_code = all(
                    re.match(r"^[A-Za-z0-9\-_]+$", r[0]) or not r[0] for r in raw_grid
                )
                for r in raw_grid:
                    if len(r) >= 2:
                        if col0_looks_code:
                            cde, lbl = r[0], r[1]
                            extra = r[2] if len(r) > 2 else ""
                        else:
                            lbl, cde = r[0], r[1]
                            extra = r[2] if len(r) > 2 else ""

                        if lbl or cde:
                            opt_item = {
                                "code": cde if cde else str(len(extracted_options) + 1),
                                "label": lbl,
                            }
                            if extra:
                                opt_item["instruction"] = extra
                                opt_item["label"] = f"{lbl} {extra}".strip()
                            extracted_options.append(opt_item)

        # 生成标准的 Markdown 表达
        md_lines = []
        # 表头
        headers = [c if c else f"列{i+1}" for i, c in enumerate(raw_grid[0])]
        md_lines.append("| " + " | ".join(headers) + " |")
        md_lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for row in raw_grid[1:]:
            # 补齐列数
            padded = row + [""] * (len(headers) - len(row))
            md_lines.append("| " + " | ".join(padded[: len(headers)]) + " |")

        table_md = "\n".join(md_lines)
        flat_text = " | ".join(" ".join(r) for r in raw_grid)

        return {
            "morphology": morphology,
            "num_rows": num_rows,
            "num_cols": num_cols,
            "rows": raw_grid,
            "options": extracted_options,
            "markdown": table_md,
            "flat_text": flat_text,
            "location": location,
            "cells": cells,
            "merges": merges,
            "paragraphs": paragraphs,
        }
