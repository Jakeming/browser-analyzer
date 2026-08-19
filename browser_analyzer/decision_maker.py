"""
AI 决策聚合器 — 三种聚合策略
"""
import json
import re
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass
from loguru import logger


@dataclass
class AiOpinion:
    platform: str
    stock_code: str
    suggestion: str = "中性"
    score: float = 0.0
    reason: str = ""
    raw_response: str = ""

    @property
    def is_positive(self) -> bool:
        return self.suggestion in ("强烈推荐", "推荐")


@dataclass
class AggregatedDecision:
    stock_code: str
    stock_name: str = ""
    final_suggestion: str = ""
    confidence: str = ""
    avg_score: float = 0.0
    positive_count: int = 0
    total_count: int = 0
    method_used: str = ""
    details: List[dict] = None


DEFAULT_WEIGHTS = {
    "deepseek": 0.25, "kimi": 0.20, "tongyi": 0.20,
    "yiyan": 0.15, "doubao": 0.20,
}


def parse_json_from_response(text: str) -> Optional[dict]:
    """从 AI 回复中提取 JSON"""
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        pass

    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1), strict=False)
        except json.JSONDecodeError:
            pass

    brace_match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if brace_match:
        block = brace_match.group()
        if '"analysis_date"' in block or '"candidates"' in block:
            try:
                return json.loads(block, strict=False)
            except json.JSONDecodeError:
                pass

    # 找实际回复 JSON（跳过 prompt 中的格式示例）
    # 先找 "analysis_date" 标记，再往左找 {，避免匹配到 prompt 里的格式示例
    date_marker = text.find('"analysis_date"')
    if date_marker > 0:
        before_date = text[:date_marker]
        # 如果 "analysis_date" 前面有 "已完成分析" → 真正的回复
        # 或者往前找最近一个 {
        json_start = before_date.rfind("{")
        if json_start >= 0:
            depth = 0
            for i in range(json_start, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        block = text[json_start:i+1]
                        try:
                            return json.loads(block, strict=False)
                        except json.JSONDecodeError:
                            cleaned = re.sub(r'(?<=[{,\[])\s*\d+\s+', '', block)
                            cleaned = re.sub(r'\n\s*\d+\s*', '\n', cleaned)
                            cleaned = re.sub(r'^\s*\d+\s*', '', cleaned)
                            cleaned = re.sub(r'\}\s*\d+\s*(?=[}\]])', '}', cleaned)
                            cleaned = re.sub(r'\s+', ' ', cleaned).strip()
                            try:
                                return json.loads(cleaned, strict=False)
                            except json.JSONDecodeError:
                                pass
                        break

    # 兜底：找第一个 {
    first_brace = text.find("{")
    if first_brace >= 0:
        depth = 0
        for i in range(first_brace, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    block = text[first_brace:i+1]
                    try:
                        return json.loads(block, strict=False)
                    except json.JSONDecodeError:
                        cleaned = re.sub(r'(?<=[{,\[])\s*\d+\s+', '', block)
                        cleaned = re.sub(r'\n\s*\d+\s*', '\n', cleaned)
                        cleaned = re.sub(r'^\s*\d+\s*', '', cleaned)
                        cleaned = re.sub(r'(\})\s*\d+\s*(?=[\}\]])', r'\1', cleaned)
                        cleaned = re.sub(r'(\])\s*\d+\s*(?=[\}\]])', r'\1', cleaned)
                        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
                        try:
                            return json.loads(cleaned, strict=False)
                        except json.JSONDecodeError:
                            pass
                    break
    return None


def extract_suggestion_from_text(text: str) -> str:
    text_lower = text.lower()
    if any(kw in text_lower for kw in ["强烈推荐", "强烈看好"]):
        return "强烈推荐"
    elif any(kw in text_lower for kw in ["不推荐", "不看好", "回避", "不建议"]):
        return "不推荐"
    elif any(kw in text_lower for kw in ["推荐", "看好", "可以买入", "建议买入"]):
        return "推荐"
    elif any(kw in text_lower for kw in ["中性", "观望", "等待", "谨慎"]):
        return "中性"
    return "中性"


def _suggestion_to_score(suggestion: str) -> float:
    mapping = {"强烈推荐": 100, "推荐": 75, "中性": 50, "不推荐": 25}
    return mapping.get(suggestion, 50)


def aggregate_weighted(opinions, weights=None):
    if not opinions:
        return AggregatedDecision(stock_code="", final_suggestion="不买入")
    w = weights or DEFAULT_WEIGHTS
    stock_code = opinions[0].stock_code
    total_weight = 0.0
    weighted_score = 0.0
    positive_count = 0
    for op in opinions:
        weight = w.get(op.platform, 0.2)
        score = _suggestion_to_score(op.suggestion)
        weighted_score += score * weight
        total_weight += weight
        if op.is_positive:
            positive_count += 1
    avg_score = weighted_score / total_weight if total_weight > 0 else 0
    if avg_score >= 80:
        suggestion, confidence = "买入", "高"
    elif avg_score >= 65:
        suggestion, confidence = "买入", "中"
    elif avg_score >= 50:
        suggestion, confidence = "观望", "中"
    else:
        suggestion, confidence = "不买入", "高"
    return AggregatedDecision(
        stock_code=stock_code, final_suggestion=suggestion, confidence=confidence,
        avg_score=round(avg_score, 1), positive_count=positive_count,
        total_count=len(opinions), method_used="weighted",
        details=[{"platform": o.platform, "suggestion": o.suggestion,
                   "score": _suggestion_to_score(o.suggestion),
                   "reason": o.reason[:100]} for o in opinions],
    )


def aggregate_majority(opinions, threshold=0.6):
    if not opinions:
        return AggregatedDecision(stock_code="", final_suggestion="不买入")
    stock_code = opinions[0].stock_code
    positive_count = sum(1 for op in opinions if op.is_positive)
    total = len(opinions)
    positive_ratio = positive_count / total
    if positive_ratio >= threshold:
        suggestion = "买入"
        confidence = "高" if positive_ratio >= 0.8 else "中"
    elif positive_ratio >= 0.4:
        suggestion, confidence = "观望", "中"
    else:
        suggestion, confidence = "不买入", "高"
    return AggregatedDecision(
        stock_code=stock_code, final_suggestion=suggestion, confidence=confidence,
        avg_score=round(positive_ratio * 100, 1), positive_count=positive_count,
        total_count=total, method_used="majority",
        details=[{"platform": o.platform, "suggestion": o.suggestion} for o in opinions],
    )


def build_meta_judgment_prompt(opinions):
    opinions_text = ""
    for i, op in enumerate(opinions, 1):
        opinions_text += f"\n【分析师 {i} - {op.platform}】\n评分: {_suggestion_to_score(op.suggestion)}/100\n建议: {op.suggestion}\n理由: {op.reason[:200]}\n"
    return f"""你是一位首席投资官，以下是 {len(opinions)} 位分析师对同一只股票的分析观点。

{opinions_text}

请综合以上分析师的判断，给出最终投资决策。

【输出要求】
{{
    "final_suggestion": "买入/不买入/观望",
    "confidence": "高/中/低",
    "reason": "综合判断理由（50-100字）",
    "agree_with": "同意哪位分析师的判断",
    "disagree_with": "不同意哪位分析师的判断（如有）"
}}
"""



def aggregate_meta(opinions, meta_judge_func):
    if not opinions:
        return AggregatedDecision(stock_code="", final_suggestion="不买入")
    prompt = build_meta_judgment_prompt(opinions)
    stock_code = opinions[0].stock_code
    try:
        result = meta_judge_func(prompt)
        if result:
            suggestion = result.get("final_suggestion", "观望")
            if suggestion in ("推荐", "强烈推荐"):
                suggestion = "买入"
            elif suggestion in ("不推荐", "回避"):
                suggestion = "不买入"
            return AggregatedDecision(
                stock_code=stock_code, final_suggestion=suggestion,
                confidence=result.get("confidence", "中"),
                avg_score=0, positive_count=sum(1 for o in opinions if o.is_positive),
                total_count=len(opinions), method_used="meta",
                details=[{"platform": o.platform, "suggestion": o.suggestion} for o in opinions],
            )
    except Exception as e:
        logger.error(f"元裁决失败: {e}")
    return aggregate_weighted(opinions)


def aggregate(opinions, method="weighted", weights=None, meta_judge_func=None):
    if method == "majority":
        return aggregate_majority(opinions)
    elif method == "meta":
        return aggregate_meta(opinions, meta_judge_func)
    else:
        return aggregate_weighted(opinions, weights)


def aggregate_by_stock(all_opinions, method="weighted", weights=None, meta_judge_func=None):
    grouped = {}
    for op in all_opinions:
        if op.stock_code not in grouped:
            grouped[op.stock_code] = []
        grouped[op.stock_code].append(op)
    results = {}
    for code, opinions_list in grouped.items():
        results[code] = aggregate(opinions_list, method, weights, meta_judge_func)
    return results
