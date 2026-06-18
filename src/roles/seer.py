from typing import Optional

from ..game.actions import Faction, ActionType, SubPhase
from .base import Role


class Seer(Role):
    @property
    def faction(self) -> Faction:
        return Faction.VILLAGER

    @property
    def role_name(self) -> str:
        return "seer"

    @property
    def display_name(self) -> str:
        return "预言家"

    @property
    def description(self) -> str:
        return (
            "你是预言家，属于好人阵营的神职。"
            "每晚可以查验一名玩家的身份，知道他是好人还是狼人。"
            "你是好人阵营的信息核心，需要将查验结果传递给好人，同时注意保护自己。"
        )

    @property
    def can_act_at_night(self) -> bool:
        return True

    @property
    def night_action_type(self) -> Optional[ActionType]:
        return ActionType.CHECK

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return [SubPhase.SEER_CHECK]

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        if target_id not in state.alive_player_ids:
            return False
        # 预言家不能查验自己
        return True
