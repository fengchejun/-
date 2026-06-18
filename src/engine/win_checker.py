"""
胜利条件检查器：屠边规则判定。
"""
from typing import Optional

from ..state.game_state import GameState
from ..game.actions import Faction, DeathCause
from ..game.rules import check_win_condition


class WinChecker:
    def __init__(self):
        self._pending_wolf_win = False  # 狼刀在先标记

    def check(self, state: GameState) -> Optional[Faction]:
        """检查胜利条件。返回获胜阵营，或 None。"""
        return check_win_condition(state)

    def check_after_night(self, state: GameState) -> Optional[Faction]:
        """
        夜间结算后的胜利检查（遵循狼刀在先规则）。
        先检查狼人是否屠边，再检查好人是否胜利。
        """
        result = self.check(state)
        if result == Faction.WEREWOLF:
            self._pending_wolf_win = True
        return result

    def check_after_vote(self, state: GameState) -> Optional[Faction]:
        """投票后的胜利检查。"""
        return self.check(state)

    def is_game_over(self, state: GameState) -> bool:
        return state.is_game_over or self.check(state) is not None
