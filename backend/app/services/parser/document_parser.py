"""
统一文档解析调度入口 (Document Parser Facade)
功能：
1. 协调 OpenXML 时序拓扑提取器 (TopologyExtractor)。
2. 双模态自适应调度：
   - 优先执行大模型提取流水线 (LLMPipeline)，保留来源并检查跨块引用。
   - 离线/无 API Key/接口超限时，回退为启发式规则引擎并要求人工核对。
3. 统一贯通 OptionRepairer (选项编码去重) 与 LogicLinker (跨题逻辑链接)。
4. 返回标准统一的 QuestionnaireData 模型。
"""

import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from backend.app.core.config import settings
from backend.app.schemas.questionnaire import QuestionnaireData, ReviewIssue
from .topology_extractor import TopologyExtractor, TopologyResult
from .heuristics_engine import HeuristicsEngine
from .llm_pipeline import LLMPipeline

logger = logging.getLogger(__name__)


class DocumentParser:
    """问卷文档智能解析统一调度器"""

    @classmethod
    async def parse_docx_to_questionnaire(
        cls,
        file_path: Path,
        file_name: str,
        file_size_str: str = "未知",
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> QuestionnaireData:
        """
        核心对外方法：将 .docx 物理文件解析提取为标准 QuestionnaireData 数据模型
        """
        # 1. DOCX 文本与表格时序抽取（不检测图片）
        topology: TopologyResult = TopologyExtractor.extract_from_docx(file_path)
        # 2. 判定大模型可用性 (已全面移除传统启发式兜底，纯 AI 解析)
        if not settings.ENABLE_LLM_PARSER:
            raise RuntimeError("系统已全面关闭非 AI 规则兜底，且当前未开启 AI 解析服务 (ENABLE_LLM_PARSER=false)。请在 backend/.env 中开启。")

        if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.strip():
            raise RuntimeError("未检测到大模型 API Key 配置，已终止非 AI 兜底解析。请在 backend/.env 中配置 OPENAI_API_KEY。")

        logger.info(f"[DocumentParser] 正在使用纯大语言模型流水线解析: {file_name}")
        try:
            return await LLMPipeline.parse(
                topology, file_name, file_size_str,
                progress_callback=progress_callback,
            )
        except Exception as e:
            from backend.app.services.ai_extractor import format_ai_exception
            user_msg = format_ai_exception(e)
            logger.error(f"[DocumentParser] {user_msg}", exc_info=True)
            raise RuntimeError(user_msg) from e


    @classmethod
    def parse_with_heuristics_only(
        cls,
        file_path: Path,
        file_name: str,
        file_size_str: str = "未知",
    ) -> QuestionnaireData:
        """纯本地启发式解析入口（同步方法，适合离线批处理或单元测试）"""
        topology: TopologyResult = TopologyExtractor.extract_from_docx(file_path)
        return HeuristicsEngine.parse(topology, file_name, file_size_str)

    @classmethod
    def get_topology(cls, file_path: Path) -> TopologyResult:
        """获取文档原始拓扑时序信息"""
        return TopologyExtractor.extract_from_docx(file_path)
