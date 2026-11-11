from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.style import WD_STYLE_TYPE

from backend.app.services.parser.topology_extractor import TopologyExtractor


def element(name, value=None, **attrs):
    node = OxmlElement('w:' + name)
    if value is not None:
        node.set(qn('w:val'), str(value))
    for key, val in attrs.items():
        node.set(qn('w:' + key), str(val))
    return node


def numbering(doc, num_id=90, start=1, fmt='decimal', template='AS%1.', override=None):
    root = doc.part.numbering_part.element
    abstract = element('abstractNum', abstractNumId=num_id)
    for level, text in enumerate([template, '%1.%2)']):
        lvl = element('lvl', ilvl=level)
        for name, value in [('start', start if level == 0 else 1),
                            ('numFmt', fmt if level == 0 else 'lowerLetter'), ('lvlText', text)]:
            lvl.append(element(name, value))
        abstract.append(lvl)
    root.append(abstract)
    num = element('num', numId=num_id)
    num.append(element('abstractNumId', num_id))
    if override is not None:
        lv = element('lvlOverride', ilvl=0)
        lv.append(element('startOverride', override))
        num.append(lv)
    root.append(num)


def set_number(paragraph, num_id=90, level=0):
    pr = paragraph._p.get_or_add_pPr()
    n = element('numPr')
    n.append(element('ilvl', level))
    n.append(element('numId', num_id))
    pr.append(n)


def extract(doc, tmp_path):
    path = tmp_path / 'context.docx'
    doc.save(path)
    return TopologyExtractor.extract_from_docx(path)


def test_numbering_continues_through_table_and_restarts_by_instance(tmp_path):
    doc = Document()
    numbering(doc, override=4)
    set_number(doc.add_paragraph('首提及（单选）'))
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = '无提示（多选）'
    set_number(table.cell(0, 0).paragraphs[0])
    set_number(doc.add_paragraph('提示后（多选）'))
    numbering(doc, num_id=91, override=9)
    set_number(doc.add_paragraph('新列表'), 91)
    result = extract(doc, tmp_path)
    assert [b.text for b in result.blocks] == ['AS4. 首提及（单选）', 'AS5. 无提示（多选）', 'AS6. 提示后（多选）', 'AS9. 新列表']
    assert result.blocks[0].raw_data['numbering']['label'] == 'AS4.'


def test_style_inheritance_multilevel_and_reset(tmp_path):
    doc = Document()
    numbering(doc)
    base = doc.styles.add_style('SurveyBase', WD_STYLE_TYPE.PARAGRAPH)
    pr = base.element.get_or_add_pPr()
    n = element('numPr')
    n.append(element('numId', 90))
    pr.append(n)
    child = doc.styles.add_style('SurveyChild', WD_STYLE_TYPE.PARAGRAPH)
    child.base_style = base
    doc.add_paragraph('一级', style=child)
    set_number(doc.add_paragraph('子题'), level=1)
    set_number(doc.add_paragraph('子题二'), level=1)
    doc.add_paragraph('二级', style=child)
    set_number(doc.add_paragraph('子题重置'), level=1)
    assert [b.text for b in extract(doc, tmp_path).blocks] == [
        'AS1. 一级', '1.a) 子题', '1.b) 子题二', 'AS2. 二级', '2.a) 子题重置']


def test_unknown_number_format_is_reported_not_guessed(tmp_path):
    doc = Document()
    numbering(doc, fmt='customFormat')
    set_number(doc.add_paragraph('不猜测编号'))
    result = extract(doc, tmp_path)
    assert result.blocks[0].text == '不猜测编号'
    assert result.blocks[0].raw_data['numbering']['status'] == 'unresolved'
    assert result.metadata['extraction_issues'][0]['code'] == 'UNRESOLVED_NUMBERING'


def test_table_merge_geometry_survives_source_snapshot(tmp_path):
    from backend.app.services.parser.heuristics_engine import HeuristicsEngine
    doc = Document()
    table = doc.add_table(rows=3, cols=3)
    table.cell(0, 0).merge(table.cell(0, 2)).text = '品牌表'
    table.cell(1, 0).merge(table.cell(2, 0)).text = '组一'
    table.cell(1, 1).text = '甲'
    table.cell(2, 1).text = '乙'
    topology = extract(doc, tmp_path)
    merges = topology.blocks[0].raw_data['merges']
    assert merges == [{'row': 1, 'column': 1, 'rowSpan': 1, 'columnSpan': 3},
                      {'row': 2, 'column': 1, 'rowSpan': 2, 'columnSpan': 1}]
    data = HeuristicsEngine.parse(topology, 'context.docx')
    assert data.sourceBlocks[0].structure['merges'] == merges
    assert data.sourceBlocks[0].structure['rows'][0] == ['品牌表', '', '']


def test_unknown_numbering_remains_blocking_in_questionnaire(tmp_path):
    from backend.app.services.parser.heuristics_engine import HeuristicsEngine
    doc = Document()
    numbering(doc, fmt='customFormat')
    set_number(doc.add_paragraph('请问品牌？（单选）'))
    data = HeuristicsEngine.parse(extract(doc, tmp_path), 'context.docx')
    issue = next(i for i in data.issues if i.code == 'UNRESOLVED_NUMBERING')
    assert issue.blocking and issue.sourceIds == ['B0001']


def test_explicit_disable_and_never_restart_numbering(tmp_path):
    doc = Document()
    numbering(doc)
    abstract = doc.part.numbering_part.element.findall(qn('w:abstractNum'))[-1]
    abstract.findall(qn('w:lvl'))[1].append(element('lvlRestart', 0))
    for text, level in [('甲', 0), ('子甲', 1), ('乙', 0), ('子乙', 1)]:
        set_number(doc.add_paragraph(text), level=level)
    set_number(doc.add_paragraph('取消编号'), num_id=0)
    assert [b.text for b in extract(doc, tmp_path).blocks] == [
        'AS1. 甲', '1.a) 子甲', 'AS2. 乙', '2.b) 子乙', '取消编号']


def test_chunk_skeleton_does_not_invent_codes_from_question_words():
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    from backend.app.services.parser.topology_extractor import TopologyBlock
    blocks = [TopologyBlock('B1', 'paragraph', '请问品牌？', 'p1', 1),
              TopologyBlock('B2', 'paragraph', 'AS4. 请问品牌？', 'p2', 2)]
    assert SemanticChunker._extract_question_codes(blocks) == ['AS4']
    assert [u.question_code for u in SemanticChunker._group_into_units(blocks)] == [None, 'AS4']


def test_numbered_options_stay_with_explicit_parent_question():
    from backend.app.services.parser.semantic_chunker import SemanticChunker
    from backend.app.services.parser.topology_extractor import TopologyBlock, TopologyResult
    from backend.app.services.parser.context_builder import build_chunk_context
    texts = ['Q1. 请选择品牌？', '1. 甲品牌', '2. 乙品牌', 'Q2. 针对Q1选1，说明原因']
    blocks = [TopologyBlock(f'B{i}', 'paragraph', text, f'p{i}', i) for i, text in enumerate(texts, 1)]
    units = SemanticChunker._group_into_units(blocks)
    assert [len(u.blocks) for u in units] == [3, 1]
    topology = TopologyResult(blocks, '', '', 0, 4, 0)
    context = build_chunk_context(topology, [blocks[-1]])
    assert '1. 甲品牌' in context and '2. 乙品牌' in context


def test_false_legal_numbering_keeps_letter_format(tmp_path):
    doc = Document()
    numbering(doc)
    abstract = doc.part.numbering_part.element.findall(qn('w:abstractNum'))[-1]
    abstract.findall(qn('w:lvl'))[1].append(element('isLgl', 0))
    set_number(doc.add_paragraph('主问题'))
    set_number(doc.add_paragraph('子问题'), level=1)
    assert extract(doc, tmp_path).blocks[1].text == '1.a) 子问题'


def test_nested_table_preserves_outer_merge_structure(tmp_path):
    doc = Document()
    outer = doc.add_table(rows=2, cols=2)
    outer.cell(0, 0).merge(outer.cell(0, 1)).text = '合并表头'
    inner = outer.cell(1, 0).add_table(rows=1, cols=1)
    inner.cell(0, 0).text = '内表'
    result = extract(doc, tmp_path)
    structure = result.blocks[0].raw_data['containers'][0]
    assert structure['location'] == 'body/tbl1'
    assert structure['rowCount'] == 2 and structure['columnCount'] == 2
    assert structure['merges'] == [{'row': 1, 'column': 1, 'rowSpan': 1, 'columnSpan': 2}]
    assert sum('合并表头' in b.text for b in result.blocks) == 1
