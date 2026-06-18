from typing import Optional

from ..game.actions import Faction, ActionType, SubPhase
from .base import Role


class Guard(Role):
    @property
    def faction(self) -> Faction:
        return Faction.VILLAGER

    @property
    def role_name(self) -> str:
        return "guard"

    @property
    def display_name(self) -> str:
        return "守卫"

    @property
    def description(self) -> str:
        return (
            "你是守卫，属于好人阵营的神职。"
            "每晚可以守护一名玩家（包括自己），该玩家当晚会免疫狼人的一次袭击。"
            "不能连续两晚守护同一名玩家。"
            "注意：如果狼人袭击的玩家刚好被女巫使用解药救下，则该玩家依然死亡（奶穿）。"
            "你的守护不能抵挡女巫的毒药、猎人的开枪等非狼刀死亡。"
        )

    @property
    def can_act_at_night(self) -> bool:
        return True

    @property
    def night_action_type(self) -> Optional[ActionType]:
        return ActionType.PROTECT

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return [SubPhase.GUARD_PROTECT]

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        if target_id not in state.alive_player_ids:
            return False
        if knowledge.last_protected == target_id:
            return False  # 不能连续守同一人
        return True
