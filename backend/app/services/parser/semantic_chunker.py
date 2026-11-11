"""
语义感知分块规划器 (Semantic Chunker)
功能：
1. Token 自适应测算：精准估算中英文字符 token 消耗。
2. 动态分块决策 (Dynamic Chunking Policy):
   - 总估算 Token <= 6000: 采用【单次直通模式 (Single-Pass)】，不分块，避免任何上下文割裂。
   - 总估算 Token > 6000: 采用【语义单元分区 (Semantic Unit Partitioning)】。
3. 按识别到的题干边界保持题目单元，不截断单元。
4. 提供前序明确题号清单；跨块原文依赖由 context_builder 补充。
"""

import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from .topology_extractor import TopologyBlock, TopologyResult

QUESTION_START_PATTERN = re.compile(
    r"^(?:"
    r"[A-Za-z]+\d+[a-zA-Z0-9_\-]*"
    r"|第\s*\d+\s*题"
    r"|\d+[\.、\s]"
    r"|[（\(]\d+[）\)]"
    r"|(?:【针对[^】]+】)?\s*(?:(?:除[^\n\r]+外[，,\s]*)?请问|请记录|记录被访者|请评价|请选择|请打分|请说明|请列举|请确认)"
    r"|(?:[^\n\r]{3,100}?(?:是否|能否|愿否|可否|有无|有几|哪些|哪项|哪种|哪一|怎样|如何|多大程度|什么|为什么|几|吗|呢|愿不愿意|是不是|能不能|满不满意|认不认同)\s*[？?])"
    r"|.*[?？]\s*[（\(][^）\)]*(?:单选|多选|填空|排序|打分|读出选项)"
    r")\s*",
    re.IGNORECASE,
)

EXPLICIT_CODE_PATTERN = re.compile(r'^([A-Za-z]+\d+[A-Za-z0-9_\-]*)(?![A-Za-z0-9_\-])')


@dataclass
class QuestionUnit:
    """一个不可分割的题目原子单元（包含题干段落、其后的选项/评分表格、解释说明）"""
    unit_id: str
    question_code: Optional[str]
    title: str
    blocks: List[TopologyBlock]
    estimated_tokens: int


@dataclass
class ChunkPlan:
    chunk_id: str
    index: int
    total_chunks: int
    question_codes: List[str]
    blocks: List[TopologyBlock]
    prompt_text: str
    estimated_tokens: int
    is_single_pass: bool = False
    prefix_skeleton: str = ""


class SemanticChunker:
    """语义感知问卷自适应分块器"""

    # 单次直通阈值 (Token 估算 <= 6000 即不切块)
    MAX_SINGLE_PASS_TOKENS: int = 6000
    # 分块时每个 chunk 的目标最大 Token
    TARGET_CHUNK_TOKENS: int = 3500

    @classmethod
    def estimate_tokens(cls, text: str) -> int:
        """估算文本的 Token 消耗 (中文约 0.65 token/字，英文/数字约 1.3 token/词)"""
        if not text:
            return 0
        chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
        non_chinese = re.sub(r"[\u4e00-\u9fff\s]", " ", text)
        words = len(non_chinese.split())
        return int(chinese_chars * 0.65 + words * 1.3 + 10)

    @classmethod
    def plan_chunks(cls, topology: TopologyResult) -> List[ChunkPlan]:
        """对拓扑块序列进行自适应分块规划"""
        total_tokens = cls.estimate_tokens(topology.markdown_text)

        # 1. 动态判断：若总 token <= 阈值，直接单次直通
        if total_tokens <= cls.MAX_SINGLE_PASS_TOKENS:
            q_codes = cls._extract_question_codes(topology.blocks)
            return [
                ChunkPlan(
                    chunk_id="chunk-0",
                    index=0,
                    total_chunks=1,
                    question_codes=q_codes,
                    blocks=topology.blocks,
                    prompt_text=topology.markdown_text,
                    estimated_tokens=total_tokens,
                    is_single_pass=True,
                    prefix_skeleton="",
                )
            ]

        # 2. 超长问卷：按题目语义单元划分
        units = cls._group_into_units(topology.blocks)
        if not units:
            # 保护性降级
            return [
                ChunkPlan(
                    chunk_id="chunk-0",
                    index=0,
                    total_chunks=1,
                    question_codes=[],
                    blocks=topology.blocks,
                    prompt_text=topology.markdown_text,
                    estimated_tokens=total_tokens,
                    is_single_pass=True,
                )
            ]

        # 3. 规划分块并注入前序骨架
        chunks: List[ChunkPlan] = []
        current_blocks: List[TopologyBlock] = []
        current_codes: List[str] = []
        current_tokens = 0
        all_accumulated_codes: List[str] = []

        for unit in units:
            # 若加入当前单元会超限，且当前块已有内容，则封箱当前 chunk
            if current_tokens + unit.estimated_tokens > cls.TARGET_CHUNK_TOKENS and current_blocks:
                chunk_idx = len(chunks)
                skeleton_str = cls._build_skeleton(all_accumulated_codes)
                md_content = cls._build_chunk_markdown(current_blocks, skeleton_str)

                chunks.append(
                    ChunkPlan(
                        chunk_id=f"chunk-{chunk_idx}",
                        index=chunk_idx,
                        total_chunks=0,  # 稍后回填
                        question_codes=list(current_codes),
                        blocks=list(current_blocks),
                        prompt_text=md_content,
                        estimated_tokens=current_tokens,
                        is_single_pass=False,
                        prefix_skeleton=skeleton_str,
                    )
                )

                all_accumulated_codes.extend(current_codes)
                current_blocks = []
                current_codes = []
                current_tokens = 0

            current_blocks.extend(unit.blocks)
            if unit.question_code:
                current_codes.append(unit.question_code)
            current_tokens += unit.estimated_tokens

        # 收集最后一个 chunk
        if current_blocks:
            chunk_idx = len(chunks)
            skeleton_str = cls._build_skeleton(all_accumulated_codes)
            md_content = cls._build_chunk_markdown(current_blocks, skeleton_str)
            chunks.append(
                ChunkPlan(
                    chunk_id=f"chunk-{chunk_idx}",
                    index=chunk_idx,
                    total_chunks=0,
                    question_codes=list(current_codes),
                    blocks=list(current_blocks),
                    prompt_text=md_content,
                    estimated_tokens=current_tokens,
                    is_single_pass=False,
                    prefix_skeleton=skeleton_str,
                )
            )

        # 回填 total_chunks
        total_count = len(chunks)
        for c in chunks:
            c.total_chunks = total_count

        return chunks

    @classmethod
    def _group_into_units(cls, blocks: List[TopologyBlock]) -> List[QuestionUnit]:
        """将扁平的拓扑块汇聚为原子题目单元"""
        units: List[QuestionUnit] = []
        current_unit_blocks: List[TopologyBlock] = []
        current_q_code: Optional[str] = None
        current_title = "前导说明"

        for b in blocks:
            text = b.text.strip()
            m = QUESTION_START_PATTERN.match(text)
            if re.match(r'^([^\d….]+?)\s*(?:……|\.{2,})\s*\d+\s*(?:=>|->)', text):
                m = None  # Choice branches must stay with their parent question.
            numeric_option = re.match(r'^(?:\d+[.、\s]|[（(]\d+[）)])', text)
            if current_q_code and numeric_option and not re.search(
                r'[?？]|单选|多选|填空|请问|第\s*\d+\s*题', text
            ):
                m = None  # Numbered answer lists belong to the explicit parent.

            # 遇到新题目头部且当前已有收集的块
            if m and b.kind != "table":
                if current_unit_blocks:
                    unit_tokens = sum(
                        cls.estimate_tokens(blk.markdown or blk.text)
                        for blk in current_unit_blocks
                    )
                    units.append(
                        QuestionUnit(
                            unit_id=f"unit-{len(units) + 1}",
                            question_code=current_q_code,
                            title=current_title,
                            blocks=current_unit_blocks,
                            estimated_tokens=unit_tokens,
                        )
                    )
                    current_unit_blocks = []

                # 新题目开始
                code_match = EXPLICIT_CODE_PATTERN.match(text)
                current_q_code = code_match[1].upper() if code_match else None
                current_title = text[:40]

            current_unit_blocks.append(b)

        if current_unit_blocks:
            unit_tokens = sum(
                cls.estimate_tokens(blk.markdown or blk.text)
                for blk in current_unit_blocks
            )
            units.append(
                QuestionUnit(
                    unit_id=f"unit-{len(units) + 1}",
                    question_code=current_q_code,
                    title=current_title,
                    blocks=current_unit_blocks,
                    estimated_tokens=unit_tokens,
                )
            )

        return units

    @classmethod
    def _extract_question_codes(cls, blocks: List[TopologyBlock]) -> List[str]:
        codes = []
        for b in blocks:
            if b.kind != "table":
                m = EXPLICIT_CODE_PATTERN.match(b.text.strip())
                if m:
                    codes.append(m[1].upper())
        return codes

    @classmethod
    def _build_skeleton(cls, previous_codes: List[str]) -> str:
        if not previous_codes:
            return ""
        return (
            "> [!NOTE] 前序已处理题目骨架上下文（用于跨块条件引用，如【针对Q9选1-6分】：\n"
            f"> 已识别题目清单: {', '.join(previous_codes)}\n\n"
        )

    @classmethod
    def _build_chunk_markdown(cls, blocks: List[TopologyBlock], skeleton: str) -> str:
        parts = []
        if skeleton:
            parts.append(skeleton)
        for b in blocks:
            parts.append(b.markdown or b.text)
        return "\n\n".join(parts)
