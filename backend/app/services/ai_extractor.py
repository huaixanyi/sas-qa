import logging
from pathlib import Path
from typing import Dict, Any, Callable, Optional
from backend.app.schemas.questionnaire import QuestionnaireData
from backend.app.services.parser.document_parser import DocumentParser
from backend.app.services.parser.topology_extractor import TopologyExtractor, TopologyResult
from backend.app.services.parser.llm_pipeline import LLMPipeline
from backend.app.core.config import settings

logger = logging.getLogger(__name__)


def format_ai_exception(e: Exception) -> str:
    """将大模型调用异常格式化为用户友好、具有明确排查指引的错误提示"""
    err_type = type(e).__name__
    err_str = str(e)

    if "NotFoundError" in err_type or "404" in err_str:
        return f"AI 大模型调用失败 (NotFoundError): 目标模型不存在或接口网关未配置该模型，请检查 backend/.env 中的 DEFAULT_LLM_MODEL 与 OPENAI_BASE_URL。"
    elif "AuthenticationError" in err_type or "401" in err_str:
        return f"AI 大模型鉴权失败 (401 Unauthorized): API 密钥无效或未授权，请检查 backend/.env 中的 OPENAI_API_KEY。"
    elif "RateLimitError" in err_type or "429" in err_str:
        return f"AI 大模型调用频次超限或账户额度不足 (429 RateLimit): 请检查账户余额或稍后重试。"
    elif "APIConnectionError" in err_type or "ConnectError" in err_type:
        base_url = getattr(settings, 'OPENAI_BASE_URL', '')
        return f"无法连接到 AI 大模型服务地址 (ConnectionError): 请检查 OPENAI_BASE_URL ({base_url}) 网络是否可达。"
    elif "InternalServerError" in err_type or "503" in err_str or "500" in err_str:
        return f"AI 大模型服务网关异常 (503/500 {err_type}): 上游模型渠道不可用或网关服务过载，请检查网关状态或更换可用模型。"
    else:
        clean_msg = err_str.replace(settings.OPENAI_API_KEY, "***") if settings.OPENAI_API_KEY else err_str
        if len(clean_msg) > 200:
            clean_msg = clean_msg[:200] + "..."
        return f"AI 语义解析接口调用失败 ({err_type}): {clean_msg}"


class AIExtractor:
    """AI 智能语义提取器（全面强制使用大模型，已完全移除传统启发式规则兜底）"""

    @classmethod
    async def extract_questionnaire(
        cls,
        file_name: str,
        file_size_str: str,
        parsed_doc: Dict[str, Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> QuestionnaireData:
        """
        核心调度方法：严格仅支持大模型 AI 解析，若调用失败则中断并不予兜底
        """
        file_path = parsed_doc.get("file_path")
        if file_path and isinstance(file_path, (str, Path)) and Path(file_path).exists():
            return await DocumentParser.parse_docx_to_questionnaire(
                file_path=Path(file_path),
                file_name=file_name,
                file_size_str=file_size_str,
                progress_callback=progress_callback,
            )

        # 若未直接提供物理文件路径，则从 parsed_doc 中提取拓扑数据
        topology: TopologyResult = parsed_doc.get("topology")
        if not topology:
            raise RuntimeError("Word 文档时序拓扑提取失败，无法进行 AI 语义解析。")

        if not settings.ENABLE_LLM_PARSER:
            raise RuntimeError("系统已全面关闭非 AI 规则兜底，且当前未开启 AI 解析服务 (ENABLE_LLM_PARSER=false)。请在 backend/.env 中开启。")

        if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.strip():
            raise RuntimeError("未检测到大模型 API Key 配置，已终止非 AI 兜底解析。请在 backend/.env 中配置 OPENAI_API_KEY。")

        logger.info(f"[AIExtractor] 启动纯 LLM 智能提取流水线: {file_name}")
        try:
            return await LLMPipeline.parse(
                topology, file_name, file_size_str,
                progress_callback=progress_callback,
            )
        except Exception as e:
            user_msg = format_ai_exception(e)
            logger.error(f"[AIExtractor] {user_msg}", exc_info=True)
            raise RuntimeError(user_msg) from e
