"""解析 LLM 输出，把“模型说了什么”变成稳定的 (action, thought) 或错误码。

旧版解析的问题：
- 先用 removeprefix/removesuffix 剥 ```json，再 find('{')/rfind('}')；
  如果输出里有多个 JSON 对象（例如先给示例再给答案），从第一个 { 到最后一个 }
  会变成非法 JSON；错误时只返回空 action，没有错误类型；
- 没有校验字段类型，也没有区分“空响应”和“格式错误”。

这里的策略：
1. 空/None → error="empty_response"；
2. 对文本里每个 '{' 尝试 json.JSONDecoder.raw_decode，天然跳过 ```json 围栏、
   前后解释文字，并且字符串内部的花括号不会干扰；
3. 优先取含 "action" 键的对象；找不到时报告 invalid_json 或 missing_field；
4. action 必须是非空字符串；thought 缺省为空串，但出现时必须是字符串。

注意：parse_action 只负责结构/字段校验，不判断动作是否符合游戏规则；
动作是否合法由 runner 用 game.legal_actions() 判断（错误码 illegal_action）。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedOutput:
    action: str = ""
    thought: str = ""
    error: str | None = None  # None 表示结构合法
    error_detail: str = ""


def parse_action(raw: str | None) -> ParsedOutput:
    if raw is None:
        return ParsedOutput(error="empty_response", error_detail="response is None")
    text = raw.lstrip("\ufeff").strip()
    if not text:
        return ParsedOutput(error="empty_response", error_detail="response is empty")

    decoder = json.JSONDecoder()
    fallback_dict: dict | None = None  # 第一个合法对象（可能没有 action 键）

    for match in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if "action" in obj:
            return _validate(obj)
        if fallback_dict is None:
            fallback_dict = obj

    if fallback_dict is not None:
        return ParsedOutput(error="missing_field", error_detail="缺少 action 字段")
    return ParsedOutput(error="invalid_json", error_detail="未找到合法的 JSON 对象")


def _validate(obj: dict) -> ParsedOutput:
    action = obj.get("action")
    if not isinstance(action, str) or not action.strip():
        return ParsedOutput(
            error="invalid_action_field",
            error_detail="action 必须是非空字符串",
        )
    thought = obj.get("thought", "")
    if thought is None:
        thought = ""
    if not isinstance(thought, str):
        return ParsedOutput(
            error="invalid_thought_field",
            error_detail="thought 必须是字符串",
        )
    return ParsedOutput(action=action.strip(), thought=thought.strip())
