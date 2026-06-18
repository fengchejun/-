"""
回合调度器：决定每个阶段中"下一个该谁行动"。
"""
from typing import Optional, List

from ..state.game_state import GameState
from ..game.actions import GamePhase, SubPhase, Faction
from ..game import rules as game_rules


class TurnManager:
    def __init__(self):
        self._speech_order: list[int] = []
        self._speech_index: int = 0
        self._vote_order: list[int] = []
        self._vote_index: int = 0

    # ------------------------------------------------------------------
    # 发言顺序
    # ------------------------------------------------------------------

    def build_speech_order(
        self,
        state: GameState,
        direction: Optional[str] = None,
    ) -> list[int]:
        """
        构建发言顺序（返回 player_id 列表）。
        - 有警长且指定方向：按警长指定方向
        - 无警长：从最小号码存活玩家顺时针
        """
        if state.sheriff_id is not None and direction:
            seat_order = game_rules.get_default_speech_order(
                state, state.sheriff_id, direction
            )
        else:
            seat_order = game_rules.get_default_speech_order(state)

        # 将座位号转为 player_id
        order = []
        for seat in seat_order:
            player = state.get_player_by_seat(seat)
            if player and player.is_alive:
                order.append(player.player_id)

        self._speech_order = order
        self._speech_index = 0
        return order

    def get_next_speaker(self) -> Optional[int]:
        """返回下一个发言的 player_id，或 None 表示发言结束。"""
        if self._speech_index >= len(self._speech_order):
            return None
        pid = self._speech_order[self._speech_index]
        self._speech_index += 1
        return pid

    def skip_current_speaker(self):
        """跳过当前发言者（狼人自爆等情况）。"""
        pass

    # ------------------------------------------------------------------
    # 投票顺序
    # ------------------------------------------------------------------

    def build_vote_order(self, state: GameState) -> list[int]:
        """构建投票顺序。警长最后投票。"""
        seat_order = game_rules.get_vote_order(state)
        order = []
        for seat in seat_order:
            player = state.get_player_by_seat(seat)
            if player and player.is_alive:
                order.append(player.player_id)

        self._vote_order = order
        self._vote_index = 0
        return order

    def get_next_voter(self) -> Optional[int]:
        if self._vote_index >= len(self._vote_order):
            return None
        pid = self._vote_order[self._vote_index]
        self._vote_index += 1
        return pid

    # ------------------------------------------------------------------
    # 夜间行动者
    # ------------------------------------------------------------------

    @staticmethod
    def get_night_actors(
        state: GameState, sub_phase: SubPhase
    ) -> list[int]:
        """
        返回在给定夜间子阶段需要行动的玩家ID列表。
        """
        from ..roles.werewolf import Werewolf
        from ..roles.guard import Guard
        from ..roles.seer import Seer
        from ..roles.witch import Witch
        from ..roles.hunter import Hunter

        if sub_phase in (SubPhase.WEREWOLF_DISCUSS, SubPhase.WEREWOLF_VOTE):
            return [p.player_id for p in state.get_alive_werewolves()]

        if sub_phase == SubPhase.GUARD_PROTECT:
            for p in state.get_alive_players():
                if isinstance(p.role, Guard):
                    return [p.player_id]
            return []

        if sub_phase == SubPhase.SEER_CHECK:
            for p in state.get_alive_players():
                if isinstance(p.role, Seer):
                    return [p.player_id]
            return []

        if sub_phase in (SubPhase.WITCH_ANTIDOTE, SubPhase.WITCH_POISON):
            for p in state.get_alive_players():
                if isinstance(p.role, Witch):
                    return [p.player_id]
            return []

        if sub_phase == SubPhase.HUNTER_CONFIRM:
            for p in state.get_alive_players():
                if isinstance(p.role, Hunter):
                    return [p.player_id]
            return []

        return []

    # ------------------------------------------------------------------
    # 警长竞选顺序
    # ------------------------------------------------------------------

    @staticmethod
    def get_sheriff_candidate_order(state: GameState) -> list[int]:
        """按号码从小到大的警上玩家顺序。"""
        candidates = [p for p in state.get_alive_players()
                      if p.is_sheriff_candidate and not p.has_withdrawn]
        sorted_candidates = sorted(candidates, key=lambda p: p.seat_number)
        return [p.player_id for p in sorted_candidates]
