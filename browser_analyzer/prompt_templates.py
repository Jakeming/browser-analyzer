"""
AI 提示词模板

两轮分析，不同提示词结构：
1. 盘后分析（15:00+）：基于完整日线数据、涨停数据、盘后公告
2. 盘前分析（9:00-9:10）：基于隔夜消息、外盘走势、集合竞价数据

输出格式统一为 JSON，便于后续聚合解析。
"""
from typing import Dict, List, Optional


def load_prompt_from_db(prompt_name: str, db_path: str = "") -> Optional[str]:
    """从 ai_prompt 表动态加载提示词模板（数据库优先级最高）"""
    if not db_path:
        return None
    try:
        import sqlite3
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT template, content FROM ai_prompt WHERE name=? LIMIT 1",
            (prompt_name,)).fetchall()
        conn.close()
        for r in rows:
            return r["template"] or r["content"] or ""
    except:
        pass
    return None


def load_chapters_context(db_path: str = "", limit: int = 3) -> str:
    """从 publish_chapters 表加载最新章节作为参考"""
    if not db_path:
        return ""
    try:
        import sqlite3
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT title, content FROM publish_chapters ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
        conn.close()
        return "\n\n".join(
            f"【{r['title']}】\n{(r['content'] or '')[:500]}" for r in rows)
    except:
        return ""


def _format_stock(data: dict) -> str:
    """将单只股票数据格式化为文本"""
    return (
        f"股票代码: {data.get('stock_code', '?')}\n"
        f"股票名称: {data.get('stock_name', '?')}\n"
        f"行业: {data.get('industry', '未知')}\n"
        f"涨停日期: {data.get('limit_up_date', '?')}\n"
        f"涨跌幅: {data.get('change_pct', '?')}%\n"
        f"当前价格: {data.get('current_price', '?')} 元\n"
        f"换手率: {data.get('turnover_rate', '?')}%\n"
        f"量比: {data.get('volume_ratio', '?')}\n"
        f"连续涨停天数: {data.get('continuous_limit_up', 1)} 天\n"
        f"首次封板时间: {data.get('first_limit_up_time', '?')}\n"
        f"最后一次封板时间: {data.get('last_limit_up_time', '?')}\n"
        f"开板次数: {data.get('limit_up_open_times', 0)} 次\n"
        f"流通市值: {data.get('circulating_market_value', '?')} 亿元\n"
        f"总市值: {data.get('market_cap', '?')} 亿元\n"
        f"涨停原因: {data.get('reason', '无')}\n"
    )


def after_close_prompt(candidates: List[Dict]) -> str:
    """盘后分析提示词

    收盘后对候选股进行全面的基本面+技术面分析

    Args:
        candidates: 通过五维筛选的候选股列表

    Returns:
        完整的提示词文本
    """
    stocks_text = "\n---\n".join([_format_stock(s) for s in candidates])

    return f"""你是一位资深A股量化交易分析师，专注于"二板打法"策略（捕捉个股第二个涨停板机会）。
请对以下候选股进行**全面的基本面和技术面分析**，判断它们在**明天**是否值得买入。

【分析框架】
1. 基本面分析：所属行业前景、市值规模、估值水平（如有数据）
2. 技术面分析：封板质量（封板时间、开板次数）、换手率是否健康、量价配合
3. 消息面：涨停原因是否有实质性利好
4. 风险评估：潜在风险（如流通盘大小、获利盘抛压等）

【候选股票数据】
{stocks_text}

【输出要求】
请严格按照以下 JSON 格式输出纯文本的分析结果，不要包含其他内容。
不要使用 markdown 代码块、```json``` 标记或任何编译器格式。
直接以纯文本形式输出 JSON，首字符必须是 {{，尾字符必须是 }}。

{{
    "analysis_date": "YYYY-MM-DD",
    "candidates": [
        {{
            "stock_code": "600519",
            "stock_name": "股票名称",
            "fundamental_score": 0-100,
            "technical_score": 0-100,
            "sentiment_score": 0-100,
            "overall_score": 0-100,
            "suggestion": "强烈推荐/推荐/中性/不推荐",
            "reason": "详细分析理由（100-200字）",
            "risk": "风险评估"
        }}
    ]
}}

评分标准：
- overall_score ≥ 85: 强烈推荐
- overall_score 70-84: 推荐
- overall_score 50-69: 中性
- overall_score < 50: 不推荐

请确保分析专业、客观，基于数据而非想象。
"""


def pre_market_prompt(candidates: List[Dict], overnight_news: str = "") -> str:
    """盘前分析提示词

    开盘前考虑隔夜消息后重新评估

    Args:
        candidates: 候选股列表（含前一日已计算的评分）
        overnight_news: 隔夜消息摘要

    Returns:
        完整的提示词文本
    """
    stocks_text = "\n---\n".join([_format_stock(s) for s in candidates])

    news_section = ""
    if overnight_news:
        news_section = f"\n【隔夜重要消息】\n{overnight_news}\n"

    return f"""你是一位资深A股量化交易分析师，专注于"二板打法"策略。
这是**盘前分析**，需要结合隔夜消息对候选股进行最终判断。

{news_section}

【候选股票数据】
{stocks_text}

【重点关注】
1. 隔夜消息对个股的影响（利好/利空/中性）
2. 今日集合竞价预期走势
3. 是否出现新的买入/回避信号
4. 对比昨日盘后分析，观点是否需要修正

【输出要求】
请严格按照以下 JSON 格式输出：

{{
    "analysis_date": "YYYY-MM-DD",
    "market_sentiment": "乐观/中性/悲观",
    "candidates": [
        {{
            "stock_code": "600519",
            "stock_name": "股票名称",
            "pre_open_opinion": "看好/谨慎/回避",
            "target_entry": "建议入场条件",
            "reason": "盘前判断理由（50-100字）"
        }}
    ]
}}
"""


def t_trade_prompt(stock_data: Dict, event_type: str, event_detail: str) -> str:
    """做 T 分析提示词

    盘中事件触发时，判断是否做 T

    Args:
        stock_data: 持仓股票实时数据
        event_type: 触发事件类型（冲击涨停/冲高回落/放量异动等）
        event_detail: 事件详情

    Returns:
        完整的提示词文本
    """
    return f"""你是一位资深A股短线交易员，专注于盘中做T决策，降低持仓成本。

【持仓股票】
{_format_stock(stock_data)}

【触发事件】
类型: {event_type}
详情: {event_detail}

【当前持仓】
- 持仓成本价: {stock_data.get('entry_price', '?')} 元
- 持仓数量: {stock_data.get('volume', '?')} 股
- 当前浮动盈亏: {stock_data.get('float_pnl', '?')}%

【输出要求】
请严格按照以下 JSON 格式输出：

{{
    "action": "持有/卖出/做T",
    "confidence": "高/中/低",
    "reason": "判断理由（50-100字）",
    "t_sell_price": "T出卖价（如做T）",
    "t_buy_back_price": "T入回补价（如做T）",
    "volume_ratio": "操作仓位比例，0-1之间（如做T）"
}}

注意：
- 持有：继续持仓，不做操作
- 卖出：清仓卖出，不再买回
- 做T：先卖出后买回，降低持仓成本
- 做T时需考虑交易成本（佣金+印花税+过户费约0.1%）
"""


def stop_loss_analysis_prompt(stock_data: Dict) -> str:
    """止损前分析提示词

    亏损接近 -5% 时，判断是否提前止损或等待反弹
    """
    return f"""你是一位资深风控分析师。以下持仓已接近止损线，判断是否立即止损。

【持仓信息】
{_format_stock(stock_data)}
当前亏损: {stock_data.get('float_pnl', '?')}%

【输出要求】
{{
    "action": "立即止损/等待反弹/持有观察",
    "confidence": "高/中/低",
    "reason": "判断理由",
    "suggested_stop_price": "建议止损价"
}}
"""
