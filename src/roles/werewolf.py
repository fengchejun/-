from typing import Optional, Set

from ..game.actions import Faction, ActionType, SubPhase, DeathCause
from .base import Role


class Werewolf(Role):
    @property
    def faction(self) -> Faction:
        return Faction.WEREWOLF

    @property
    def role_name(self) -> str:
        return "werewolf"

    @property
    def display_name(self) -> str:
        return "狼人"

    @property
    def description(self) -> str:
        return (
            "你是狼人，属于狼人阵营。夜晚可以与同伴统一意见，袭击一名玩家。"
            "白天可以伪装成好人发言、投票。"
            "你可以在白天自爆，强制跳过当前白天的所有环节，直接进入黑夜。"
            "胜利条件（屠边）：所有平民出局，或所有神职出局。"
        )

    @property
    def can_act_at_night(self) -> bool:
        return True

    @property
    def night_action_type(self) -> Optional[ActionType]:
        return ActionType.KILL

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return [SubPhase.WEREWOLF_DISCUSS, SubPhase.WEREWOLF_VOTE]

    @property
    def has_day_ability(self) -> bool:
        return True  # 自爆

    def get_teammates(self, knowledge: "PlayerKnowledge") -> Set[int]:
        return knowledge.werewolf_teammates

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        if target_id not in state.alive_player_ids:
            return False
        if target_id in knowledge.werewolf_teammates:
            return False  # 不能刀队友
        return True
