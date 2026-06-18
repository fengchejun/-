from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class SpeechRecord:
    speaker_id: int
    content: str
    round_number: int
    phase: str
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class VoteRecord:
    voter_id: int
    target_id: Optional[int]  # None = 弃权
    round_number: int
    weight: float = 1.0
    phase: str = ""


@dataclass
class ThoughtRecord:
    round_number: int
    phase: str
    content: str
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class CheckRecord:
    target_id: int
    result: str  # "WEREWOLF" 或 "NOT_WEREWOLF"
    round_number: int


@dataclass
class NightRecord:
    """每夜公开结果记录"""
    round_number: int
    deaths: list = field(default_factory=list)  # [(player_id, DeathCause), ...]
    is_peaceful: bool = False


@dataclass
class SelfActionRecord:
    """AI玩家自身行动记录（私密）"""
    round_number: int
    phase: str           # "night" / "day"
    action_type: str     # "check", "guard", "antidote", "poison", "kill", "shoot", "vote"
    target_id: Optional[int] = None
    result: str = ""     # 结果描述
