"""Offline DOCX scope and XML story traversal regression tests."""
import io

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from fastapi import HTTPException

from backend.app.services.storage_service import StorageService
from backend.app.services.parser.topology_extractor import TopologyExtractor


def extract(document, tmp_path):
    path = tmp_path / 'scope.docx'
    document.save(path)
    return TopologyExtractor.extract_from_docx(path)


def test_only_docx_uploads_are_accepted():
    with pytest.raises(HTTPException, match='400') as error:
        StorageService.validate_file('legacy.doc', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')
    assert 'DOCX' in error.value.detail or '.docx' in error.value.detail
    stream = io.BytesIO()
    docx.Document().save(stream)
    assert StorageService.validate_file('survey.DOCX', stream.getvalue())[1] == '.docx'


def test_nested_tables_preserve_cell_order_and_leaf_options(tmp_path):
    d = docx.Document()
    d.add_paragraph('正文之前')
    outer = d.add_table(rows=1, cols=1)
    cell = outer.cell(0, 0)
    cell.text = 'Q1 您是否参加？'
    nested = cell.add_table(rows=2, cols=2)
    for row, values in zip(nested.rows, [('愿意', '1'), ('拒绝', '2')]):
        for target, value in zip(row.cells, values):
            target.text = value
    cell.add_paragraph('Q2 请填写原因')
    d.add_paragraph('正文之后')
    result = extract(d, tmp_path)
    assert [b.kind for b in result.blocks] == ['paragraph', 'paragraph', 'table', 'paragraph', 'paragraph']
    assert [b.text for b in result.blocks if b.kind == 'paragraph'] == ['正文之前', 'Q1 您是否参加？', 'Q2 请填写原因', '正文之后']
    table = next(b for b in result.blocks if b.kind == 'table')
    assert table.raw_data['rows'] == [['愿意', '1'], ['拒绝', '2']]
    assert [o['code'] for o in table.raw_data['options']] == ['1', '2']
    assert '/r1/c1/' in table.location
    assert table.raw_data['cells'][0]['location'].endswith('/r1/c1')
    assert result.full_raw_text.count('愿意') == 1


def test_merged_cells_are_not_repeated(tmp_path):
    d = docx.Document()
    table = d.add_table(rows=2, cols=2)
    table.cell(0, 0).merge(table.cell(1, 1)).text = '合并的唯一文本'
    result = extract(d, tmp_path)
    assert result.full_raw_text.count('合并的唯一文本') == 1
    cells = result.blocks[0].raw_data['cells']
    assert len(cells) == 1
    assert cells[0]['row'] == 1 and cells[0]['column'] == 1


def test_linked_headers_and_footers_are_separate_stories(tmp_path):
    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = 'Q99 页眉不是调查题'
    d.sections[0].footer.paragraphs[0].text = '保密页脚'
    d.add_paragraph('Q1 正文调查题')
    d.add_section()
    result = extract(d, tmp_path)
    assert '页眉' not in result.full_raw_text
    assert '页脚' not in result.markdown_text
    stories = result.story_blocks
    assert [(b.story, b.text) for b in stories] == [('header', 'Q99 页眉不是调查题'), ('footer', '保密页脚')]
    assert all(b.location.startswith(b.story + '/') for b in stories)
    assert len({b.id for b in result.blocks + stories}) == len(result.blocks + stories)


def test_textbox_paragraphs_are_read_once_in_xml_order(tmp_path):
    d = docx.Document()
    p = d.add_paragraph('框前')
    p._p.append(parse_xml('<w:r %s><w:pict><w:txbxContent><w:p><w:r><w:t>Q1 文本框内</w:t></w:r></w:p><w:p><w:r><w:t>第二段</w:t></w:r></w:p></w:txbxContent></w:pict></w:r>' % nsdecls('w')))
    p.add_run('框后')
    result = extract(d, tmp_path)
    assert result.full_raw_text.count('Q1 文本框内') == 1
    assert [b.text for b in result.blocks] == ['框前', 'Q1 文本框内', '第二段', '框后']
    assert '/textbox1/' in result.blocks[1].location


def test_deep_nested_question_is_not_misclassified_as_banner(tmp_path):
    from backend.app.services.parser.heuristics_engine import HeuristicsEngine
    d = docx.Document()
    outer = d.add_table(rows=1, cols=1)
    middle = outer.cell(0, 0).add_table(rows=1, cols=1)
    inner = middle.cell(0, 0).add_table(rows=1, cols=1)
    inner.cell(0, 0).text = 'Q7 请填写意见（填空）'
    topology = extract(d, tmp_path)
    result = HeuristicsEngine.parse(topology, 'scope.docx')
    assert len(result.questions) == 1
    assert result.questions[0].code == 'Q7'
    assert topology.full_raw_text.count('Q7') == 1


def test_textbox_compatibility_fallback_is_not_duplicated(tmp_path):
    d = docx.Document()
    p = d.add_paragraph()
    box = '<w:r><w:pict><w:txbxContent><w:p><w:r><w:t>框内问卷</w:t></w:r></w:p></w:txbxContent></w:pict></w:r>'
    p._p.append(parse_xml('<mc:AlternateContent %s xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice Requires="w">%s</mc:Choice><mc:Fallback>%s</mc:Fallback></mc:AlternateContent>' % (nsdecls('w'), box, box)))
    result = extract(d, tmp_path)
    assert result.full_raw_text.count('框内问卷') == 1


def test_leaf_cell_content_control_keeps_question_text(tmp_path):
    d = docx.Document()
    cell = d.add_table(rows=1, cols=1).cell(0, 0)
    cell._tc.append(parse_xml('<w:sdt %s><w:sdtContent><w:p><w:r><w:t>Q7 控件中的问题</w:t></w:r></w:p></w:sdtContent></w:sdt>' % nsdecls('w')))
    result = extract(d, tmp_path)
    assert result.full_raw_text.count('Q7 控件中的问题') == 1
    assert result.blocks[0].raw_data['rows'] == [['Q7 控件中的问题']]


def test_leaf_cell_alternate_content_chooses_one_representation(tmp_path):
    d = docx.Document()
    p = d.add_table(rows=1, cols=1).cell(0, 0).paragraphs[0]
    run = '<w:r><w:t>Q1 same</w:t></w:r>'
    p._p.append(parse_xml('<mc:AlternateContent %s xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice Requires="w">%s</mc:Choice><mc:Fallback>%s</mc:Fallback></mc:AlternateContent>' % (nsdecls('w'), run, run)))
    result = extract(d, tmp_path)
    assert result.blocks[0].raw_data['rows'] == [['Q1 same']]
    assert result.full_raw_text.count('Q1 same') == 1
