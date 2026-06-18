from typing import Optional

from ..game.actions import Faction, ActionType, SubPhase, DeathCause
from .base import Role


class Hunter(Role):
    @property
    def faction(self) -> Faction:
        return Faction.VILLAGER

    @property
    def role_name(self) -> str:
        return "hunter"

    @property
    def display_name(self) -> str:
        return "猎人"

    @property
    def description(self) -> str:
        return (
            "你是猎人，属于好人阵营的神职。"
            "死亡时（被狼刀或被放逐）可以开枪带走一名玩家。"
            "但如果被女巫毒死，则无法开枪。"
        )

    @property
    def has_day_ability(self) -> bool:
        return True  # 死亡时开枪（可能白天可能夜晚）

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return [SubPhase.HUNTER_CONFIRM]

    def can_shoot(self, cause: DeathCause) -> bool:
        return cause != DeathCause.POISON

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        if target_id not in state.alive_player_ids:
            return False
        return True
