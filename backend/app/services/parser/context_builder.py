"""Source-preserving chunk inputs with direct, read-only document dependencies.

Expansion is one edge in either direction, never a transitive walk. Source IDs
are metadata, not question codes. Ambiguous duplicate codes are not resolved.
"""
import json
import re
from collections import defaultdict

from .semantic_chunker import SemanticChunker
from .shared_options import shared_columns


_CODE = re.compile(r'^([A-Za-z]+\d+[A-Za-z0-9_-]*)(?![A-Za-z0-9_-])')
_STRUCTURE_KEYS = ('styleId', 'numbering', 'paragraphs', 'containers', 'rows', 'cells', 'merges',
                   'grid', 'gridColumns', 'morphology', 'has_merged_cells')


def _code(unit):
    match = _CODE.match(unit.blocks[0].text.strip()) if unit.blocks else None
    return match[1].upper() if match else None


def _mentions(text, code):
    return re.search(r'(?<![A-Za-z0-9_-])' + re.escape(code) +
                     r'(?![A-Za-z0-9_-])', text, re.IGNORECASE) is not None


def _reference_text(block):
    if block.kind != 'table':
        return block.text
    rows = (block.raw_data or {}).get('rows', [])
    if shared_columns(rows):
        # Explicit shared headers map columns, rather than referencing questions.
        return '\n'.join(' '.join(row) for row in rows[1:])
    return block.text + '\n' + '\n'.join(' '.join(row) for row in rows)


def _render(block, shared_for):
    raw = block.raw_data or {}
    structure = {'sourceId': block.id, 'kind': block.kind,
                 'location': block.location, 'orderIndex': block.order_index}
    structure.update({key: raw[key] for key in _STRUCTURE_KEYS if key in raw})
    if block.kind == 'table':
        structure['tableCoordinates'] = 'row/column are 1-based'
        cells = raw.get('cells')
        # Rows and merge extents already encode standard cell content/positions.
        # Retain nonstandard cell attributes (e.g. vMerge) as distinct evidence.
        if (isinstance(raw.get('rows'), list) and raw['rows']
                and isinstance(raw.get('merges'), list)
                and isinstance(cells, list)
                and all(isinstance(cell, dict) and
                        set(cell) <= {'text', 'row', 'column', 'location'}
                        for cell in cells)):
            structure.pop('cells', None)
    if shared_for:
        structure['sharedFor'] = shared_for
    return (f'[{block.id}] {block.location}\n{block.markdown or block.text}\n'
            'STRUCTURE_JSON: ' + json.dumps(structure, ensure_ascii=False, separators=(',', ':')))


def build_chunk_context(topology, blocks) -> str:
    """Render primary source and complete directly linked question units/tables."""
    primary_ids = {block.id for block in blocks}
    units = SemanticChunker._group_into_units(topology.blocks)
    by_code = defaultdict(list)
    for index, unit in enumerate(units):
        code = _code(unit)
        if code:
            by_code[code].append(index)
    # Match only actual, unique question headings, never arbitrary B0001 labels.
    unique = {code: indexes[0] for code, indexes in by_code.items() if len(indexes) == 1}
    primary_units = {i for i, unit in enumerate(units)
                     if any(b.id in primary_ids for b in unit.blocks)}
    selected = set(primary_units)
    for index, unit in enumerate(units):
        text = '\n'.join(_reference_text(b) for b in unit.blocks)
        for code, target in unique.items():
            if target != index and _mentions(text, code):
                if index in primary_units:
                    selected.add(target)
                if target in primary_units:
                    selected.add(index)
    dependency_ids = {b.id for index in selected for b in units[index].blocks} - primary_ids
    selected_codes = {code for code, index in unique.items() if index in selected}
    table_codes = {}
    for block in topology.blocks:
        if block.kind != 'table':
            continue
        columns = shared_columns((block.raw_data or {}).get('rows', []))
        if columns:
            table_codes[block.id] = list(columns)
            if selected_codes.intersection(columns) and block.id not in primary_ids:
                dependency_ids.add(block.id)
    # A table shared with another question does not bring that question's unit.
    # Tables attached to selected units remain complete original source evidence.
    primary = '\n\n'.join(_render(b, table_codes.get(b.id)) for b in blocks)
    dependencies = '\n\n'.join(_render(b, table_codes.get(b.id))
                               for b in topology.blocks if b.id in dependency_ids)
    return ('PRIMARY_BLOCKS (extract these blocks only):\n' + primary +
            '\n\nREAD_ONLY_DEPENDENCIES (reference evidence only; do not extract '
            'duplicate questions or contentBlocks; preserve source IDs when used):\n' +
            (dependencies or '(none)'))
