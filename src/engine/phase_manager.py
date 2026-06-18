"""
阶段管理器：控制游戏阶段流转的状态机。
"""
from typing import Optional
from ..game.actions import GamePhase, SubPhase


class PhaseManager:
    def __init__(self):
        self._phase: GamePhase = GamePhase.SETUP
        self._sub_phase: Optional[SubPhase] = None
        self._sub_phase_index: int = 0

    @property
    def phase(self) -> GamePhase:
        return self._phase

    @property
    def sub_phase(self) -> Optional[SubPhase]:
        return self._sub_phase

    def transition_to(self, phase: GamePhase, sub_phase: Optional[SubPhase] = None):
        self._phase = phase
        self._sub_phase = sub_phase
        self._sub_phase_index = 0

    def next_sub_phase(self, sub_phases: list[SubPhase]) -> Optional[SubPhase]:
        """在当前阶段的子阶段列表中前进。返回 None 表示本阶段结束。"""
        if self._sub_phase_index >= len(sub_phases):
            return None
        sp = sub_phases[self._sub_phase_index]
        self._sub_phase = sp
        self._sub_phase_index += 1
        return sp

    @staticmethod
    def get_night_sub_phases() -> list[SubPhase]:
        """黑夜阶段的子阶段顺序。"""
        return [
            SubPhase.WEREWOLF_DISCUSS,
            SubPhase.WEREWOLF_VOTE,
            SubPhase.GUARD_PROTECT,
            SubPhase.SEER_CHECK,
            SubPhase.WITCH_ANTIDOTE,
            SubPhase.WITCH_POISON,
        ]

    @staticmethod
    def get_sheriff_sub_phases() -> list[SubPhase]:
        """警长竞选的子阶段顺序。"""
        return [
            SubPhase.SHERIFF_CANDIDATE_DECLARE,
            SubPhase.SHERIFF_CANDIDATE_SPEECH,
            SubPhase.SHERIFF_CANDIDATE_WITHDRAW,
            SubPhase.SHERIFF_VOTE,
        ]

    @staticmethod
    def get_day_sub_phases() -> list[SubPhase]:
        """白天阶段的子阶段顺序。"""
        return [
            SubPhase.DEATH_ANNOUNCEMENT,
            SubPhase.SPEECH,
            SubPhase.VOTING,
        ]
