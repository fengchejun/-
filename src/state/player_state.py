from dataclasses import dataclass, field
from typing import Optional, List, Set

from ..game.actions import Faction, DeathCause, ActionType
from .action_record import VoteRecord, CheckRecord, ThoughtRecord, SelfActionRecord


@dataclass
class PersonalityProfile:
    name: str
    description: str


@dataclass
class PlayerKnowledge:
    """
    每个玩家独享的私密信息。GameEngine在构造LLM提示词时，
    只注入该玩家有权知道的信息。
    """
    own_role: Optional["Role"] = None
    own_faction: Optional[Faction] = None

    # 狼人专属
    werewolf_teammates: Set[int] = field(default_factory=set)

    # 预言家专属
    check_results: List[CheckRecord] = field(default_factory=list)

    # 女巫专属
    antidote_available: bool = False
    poison_available: bool = False
    who_died_tonight: Optional[int] = None  # 今晚谁被刀了（女巫夜间得知）
    antidote_target: Optional[int] = None  # 女巫使用解药救的人
    poison_target: Optional[int] = None  # 女巫使用毒药毒的人

    # 守卫专属
    last_protected: Optional[int] = None
    protection_history: List[int] = field(default_factory=list)

    # 猎人专属
    can_shoot: bool = False
    poisoned: bool = False  # 是否被毒（决定能否开枪）

    # 心路历程
    inner_thoughts: List[ThoughtRecord] = field(default_factory=list)

    # 自身行动记录（本局所有行动及结果，在提示词中醒目展示）
    self_actions: List[SelfActionRecord] = field(default_factory=list)

    # 狼人专属：上一夜完整讨论记录（供上警等决策参考）
    last_night_discussion: str = ""

    def add_thought(self, round_number: int, phase: str, content: str):
        self.inner_thoughts.append(ThoughtRecord(
            round_number=round_number,
            phase=phase,
            content=content
        ))


@dataclass
class PlayerState:
    player_id: int
    seat_number: int
    name: str
    role: Optional["Role"] = None
    is_alive: bool = True
    is_human: bool = False
    personality: Optional[PersonalityProfile] = None
    knowledge: PlayerKnowledge = field(default_factory=PlayerKnowledge)
    has_voted: bool = False
    vote_target: Optional[int] = None
    is_sheriff_candidate: bool = False
    has_withdrawn: bool = False
    was_never_candidate: bool = True  # 从未上警，只有这类玩家能参与警长投票

    def __str__(self):
        return f"{self.seat_number}号 {self.name}"

    def die(self, cause: DeathCause):
        self.is_alive = False
        if self.knowledge and cause == DeathCause.POISON:
            self.knowledge.poisoned = True
            self.knowledge.can_shoot = False
