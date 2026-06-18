from typing import Optional

from ..game.actions import Faction, ActionType, SubPhase
from .base import Role


class Villager(Role):
    @property
    def faction(self) -> Faction:
        return Faction.VILLAGER

    @property
    def role_name(self) -> str:
        return "villager"

    @property
    def display_name(self) -> str:
        return "村民"

    @property
    def description(self) -> str:
        return (
            "你是普通村民，属于好人阵营。"
            "没有任何特殊技能，只能在白天通过发言和投票来帮助好人阵营找出狼人。"
            "你的信息有限，需要仔细倾听发言，从逻辑中推断真相。"
            "不要轻易暴露自己缺乏信息，以免被狼人盯上。"
        )

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return []  # 村民没有夜间行动
