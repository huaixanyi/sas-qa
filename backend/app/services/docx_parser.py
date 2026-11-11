from pathlib import Path
from typing import Dict, Any, List
from backend.app.services.parser.topology_extractor import TopologyExtractor, TopologyResult


class DocxParser:
    """基于 OpenXML 拓扑时序的底层 Word 文档结构解析提取器"""

    @staticmethod
    def parse_docx(file_path: Path) -> Dict[str, Any]:
        """
        解析 docx 文件，提取段落文本、大纲标题、表格数据，严格保证物理时序不颠倒
        """
        topology: TopologyResult = TopologyExtractor.extract_from_docx(file_path)

        paragraphs: List[str] = [
            b.text for b in topology.blocks if b.kind in ["paragraph", "heading"]
        ]
        tables_data: List[List[List[str]]] = [
            b.raw_data.get("rows", [])
            for b in topology.blocks
            if b.kind == "table" and b.raw_data
        ]

        return {
            "paragraphs": paragraphs,
            "tables": tables_data,
            "raw_text": topology.full_raw_text,
            "markdown": topology.markdown_text,
            "word_count": topology.word_count,
            "paragraph_count": topology.paragraph_count,
            "table_count": topology.table_count,
            "topology": topology,
            "file_path": file_path,
        }
