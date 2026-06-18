"""
LLM 输出解析器：从 LLM 原始输出中提取 REASONING、SPEECH、ACTION。
支持三级回退：正则精确匹配 → 宽松匹配 → 原始文本兜底。
"""
import re
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    reasoning: str = ""
    speech: str = ""
    action: str = ""
    raw: str = ""

    def has_action(self) -> bool:
        return bool(self.action.strip())

    def has_speech(self) -> bool:
        return bool(self.speech.strip())


class ParseError(Exception):
    pass


def parse_response(raw: str, expect_speech: bool = True, expect_action: bool = True) -> LLMResponse:
    """
    解析 LLM 输出。
    - expect_speech: 是否期望 SPEECH 段（发言场景为True，纯行动场景为False）
    - expect_action: 是否期望 ACTION 段
    """
    raw = raw.strip()
    response = LLMResponse(raw=raw)

    # Level 1: 精确正则匹配
    reasoning, speech, action = _exact_parse(raw, expect_speech, expect_action)
    if reasoning or speech or action:
        response.reasoning = reasoning
        response.speech = speech
        response.action = action
        return response

    # Level 2: 宽松匹配
    reasoning, speech, action = _loose_parse(raw, expect_speech, expect_action)
    if reasoning or speech or action:
        response.reasoning = reasoning
        response.speech = speech
        response.action = action
        return response

    # Level 3: 无法解析，整体作为 reasoning 兜底
    logger.warning(f"Cannot parse LLM output, using raw as reasoning: {raw[:200]}...")
    response.reasoning = raw
    return response


def _exact_parse(raw: str, expect_speech: bool, expect_action: bool) -> Tuple[str, str, str]:
    """精确正则匹配。"""
    reasoning = ""
    speech = ""
    action = ""

    # 提取 REASONING
    r_match = re.search(r'REASONING\s*[:：]\s*(.*?)(?=SPEECH\s*[:：]|ACTION\s*[:：]|$)', raw, re.DOTALL | re.IGNORECASE)
    if r_match:
        reasoning = r_match.group(1).strip()

    # 提取 SPEECH
    if expect_speech:
        s_match = re.search(r'SPEECH\s*[:：]\s*(.*?)(?=ACTION\s*[:：]|$)', raw, re.DOTALL | re.IGNORECASE)
        if s_match:
            speech = s_match.group(1).strip()

    # 提取 ACTION
    if expect_action:
        a_match = re.search(r'ACTION\s*[:：]\s*(.*?)$', raw, re.DOTALL | re.IGNORECASE)
        if a_match:
            action = a_match.group(1).strip()

    return reasoning, speech, action


def _loose_parse(raw: str, expect_speech: bool, expect_action: bool) -> Tuple[str, str, str]:
    """宽松匹配：尝试按行分割，寻找标记。"""
    reasoning = ""
    speech = ""
    action = ""

    lines = raw.split('\n')
    current_section = None
    sections = {s: [] for s in ['reasoning', 'speech', 'action']}

    for line in lines:
        line_lower = line.strip().lower()
        if line_lower.startswith('reasoning') or line_lower.startswith('推理') or line_lower.startswith('分析'):
            current_section = 'reasoning'
            # 去除标记本身
            content = re.sub(r'^(REASONING|推理|分析)\s*[:：]\s*', '', line, flags=re.IGNORECASE)
            if content.strip():
                sections['reasoning'].append(content)
            continue
        elif line_lower.startswith('speech') or line_lower.startswith('发言'):
            current_section = 'speech'
            content = re.sub(r'^(SPEECH|发言)\s*[:：]\s*', '', line, flags=re.IGNORECASE)
            if content.strip():
                sections['speech'].append(content)
            continue
        elif line_lower.startswith('action') or line_lower.startswith('行动'):
            current_section = 'action'
            content = re.sub(r'^(ACTION|行动)\s*[:：]\s*', '', line, flags=re.IGNORECASE)
            if content.strip():
                sections['action'].append(content)
            continue

        if current_section:
            sections[current_section].append(line)

    reasoning = '\n'.join(sections['reasoning']).strip()
    speech = '\n'.join(sections['speech']).strip()
    action = '\n'.join(sections['action']).strip()

    return reasoning, speech, action


def parse_action_target(action_str: str) -> Tuple[Optional[str], Optional[int]]:
    """
    从 ACTION 字符串中提取行动类型和目标。
    例如：
    - "KILL 3" → ("KILL", 3)
    - "VOTE 7" → ("VOTE", 7)
    - "CHECK 5" → ("CHECK", 5)
    - "PROTECT 2" → ("PROTECT", 2)
    - "POISON 8" → ("POISON", 8)
    - "ABSTAIN" → ("ABSTAIN", None)
    - "SELF_EXPLODE" → ("SELF_EXPLODE", None)
    - "USE_ANTIDOTE" → ("USE_ANTIDOTE", None)
    - "NO_ANTIDOTE" → ("NO_ANTIDOTE", None)
    - "SHOOT 4" → ("SHOOT", 4)
    - "NO_SHOOT" → ("NO_SHOOT", None)
    - "SPEECH_ORDER CLOCKWISE" → ("SPEECH_ORDER", "CLOCKWISE")
    """
    action_str = action_str.strip()

    # 无参数行动
    no_arg_actions = ['ABSTAIN', 'SELF_EXPLODE', 'USE_ANTIDOTE', 'NO_ANTIDOTE',
                      'SKIP', 'PASS', 'NO_SHOOT', 'NO_ACTION']

    parts = action_str.split(None, 1)

    if len(parts) == 1:
        action_type = parts[0].upper()
        if action_type in no_arg_actions:
            return action_type, None
        return action_type, None

    action_type = parts[0].upper()

    # SPEECH_ORDER 特殊处理
    if action_type == 'SPEECH_ORDER' or action_type == 'SPEECHORDER':
        direction = parts[1].strip().upper() if len(parts) > 1 else "CLOCKWISE"
        return "SPEECH_ORDER", direction

    # 带数字参数的行动
    try:
        target = int(parts[1].strip())
        return action_type, target
    except ValueError:
        return action_type, None
