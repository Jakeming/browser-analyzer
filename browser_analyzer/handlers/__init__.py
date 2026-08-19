"""
AI 平台处理器工厂
每个平台使用独立处理器，互不影响
"""
from .base import BaseHandler
from .textarea import TextareaHandler
from .contenteditable import ContentEditableHandler


def create_handler(platform_config) -> BaseHandler:
    name = platform_config.name
    handler_map = {
        "deepseek": "DeepSeekHandler",
        "kimi": "KimiHandler",
        "tongyi": "TongyiHandler",
        "yiyan": "YiyanHandler",
        "doubao": "DoubaoHandler",
        "zhipu": "ZhipuHandler",
    }
    cls_name = handler_map.get(name)
    if cls_name:
        try:
            module = __import__(f"browser_analyzer.handlers.{name}_handler", fromlist=[cls_name])
            return getattr(module, cls_name)(platform_config)
        except ImportError:
            pass
    # 兜底
    fallback = {"tongyi": TextareaHandler, "yiyan": ContentEditableHandler}
    return fallback.get(name, TextareaHandler)(platform_config)