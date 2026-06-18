from typing import Optional

from ..game.actions import Faction, ActionType, SubPhase
from .base import Role


class Witch(Role):
    @property
    def faction(self) -> Faction:
        return Faction.VILLAGER

    @property
    def role_name(self) -> str:
        return "witch"

    @property
    def display_name(self) -> str:
        return "女巫"

    @property
    def description(self) -> str:
        return (
            "你是女巫，属于好人阵营的神职。"
            "你拥有一瓶解药和一瓶毒药。解药可以救活当晚被狼人杀害的玩家，毒药可以在夜晚毒杀任意一名玩家。"
            "两瓶药不能在同一个夜晚使用。你全程不能自救（即解药不能对自己使用）。"
            "注意：如果守卫守护的玩家和你用解药救的是同一个人，会发生奶穿，该玩家依然死亡。"
        )

    @property
    def can_act_at_night(self) -> bool:
        return True

    @property
    def night_action_type(self) -> Optional[ActionType]:
        return ActionType.ANTIDOTE

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return [SubPhase.WITCH_ANTIDOTE, SubPhase.WITCH_POISON]

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        if target_id not in state.alive_player_ids:
            return False
        return True
