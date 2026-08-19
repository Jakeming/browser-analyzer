"""
AI 平台配置定义

所有 AI 平台的选择器、URL、超时等配置集中管理
"""
from dataclasses import dataclass


@dataclass
class AiPlatform:
    """AI 平台配置"""
    name: str                    # 唯一标识: deepseek / kimi / tongyi / yiyan / doubao
    display_name: str            # 中文名
    url: str                     # 首页 URL
    prompt_selector: str = ""    # 输入框 CSS 选择器
    submit_selector: str = ""    # 提交按钮 CSS 选择器
    response_selector: str = ""  # 回复内容 CSS 选择器
    wait_seconds: float = 30.0   # 最长等待回复时间


# ==================== AI 平台配置 ====================

AI_PLATFORMS = [
    AiPlatform(
        name="deepseek", display_name="DeepSeek",
        url="https://chat.deepseek.com/",
        prompt_selector="textarea",
        submit_selector=".ds-button--primary.ds-button--filled.ds-button--circle",
        response_selector="div.ds-markdown.ds-assistant-message-main-content",
        wait_seconds=30.0,
    ),
    AiPlatform(
        name="kimi", display_name="Kimi",
        url="https://kimi.com/",
        prompt_selector=".chat-input-editor",
        submit_selector=".send-icon, .iconify.send-icon",
        response_selector=".segment-assistant .segment-content-box",
        wait_seconds=35.0,
    ),
    AiPlatform(
        name="tongyi", display_name="通义千问",
        url="https://www.qianwen.com/chat/",
        prompt_selector="textarea, [contenteditable='true']",
        submit_selector="button[aria-label='发送消息']",
        response_selector="div.message-select-wrapper-answer-rqWekn, .qk-md-paragraph .qk-md-text.complete",
        wait_seconds=60.0,
    ),
    AiPlatform(
        name="yiyan",
        display_name="文心一言",
        url="https://chat.baidu.com/?enter_type=yiyan_site",
        prompt_selector="#chat-textarea",
        submit_selector=".ci-submit-button-ai-active, #ci-submit-button-ai",
        response_selector=".ai-entry-block .cosd-markdown-content .marklang",
        wait_seconds=60.0,
    ),
    AiPlatform(
        name="doubao", display_name="豆包",
        url="https://www.doubao.com/chat/",
        prompt_selector="textarea, .semi-input-textarea",
        submit_selector="button[type='submit']",
        response_selector="[data-render-engine='node']:not([class*='justify']) .container-fBOrXO",
        wait_seconds=45.0,
    ),
    AiPlatform(
        name="zhipu",
        display_name="智谱清言",
        url="https://chatglm.cn/",
        prompt_selector="textarea.scroll-display-none",
        submit_selector=".enter.is-main-chat:not(.searching) .enter-icon-container:not(.empty) img.enter_icon",
        # 可选，实际点击容器更稳
        response_selector=".answer-content-wrap:not(.text-advance-thinking-content) .markdown-body.md-body",
        wait_seconds=45.0,
    ),
]


def get_platform(name: str) -> AiPlatform:
    """按名称查找平台配置"""
    for p in AI_PLATFORMS:
        if p.name == name:
            return p
    raise ValueError(f"未知 AI 平台: {name}")
