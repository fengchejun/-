"""
警长竞选模块。
"""
from typing import Optional, List

from .actions import SubPhase
from ..state.action_record import VoteRecord


def get_sheriff_candidates(state: "GameState") -> List["PlayerState"]:
    """获取当前警上玩家（未退水的警长候选人）。"""
    return [p for p in state.get_alive_players()
            if p.is_sheriff_candidate and not p.has_withdrawn]


def withdraw_candidacy(player: "PlayerState"):
    """退水：放弃警长竞选。"""
    player.has_withdrawn = True
    player.is_sheriff_candidate = False


def elect_sheriff(
    votes: list[VoteRecord],
    state: "GameState"
) -> Optional[int]:
    """
    根据投票结果选出警长。
    返回当选的 player_id，或 None（平票或无人参选）。
    警长竞选平票时的处理由调用方负责。
    """
    tally: dict[Optional[int], int] = {}
    for v in votes:
        target = v.target_id
        tally[target] = tally.get(target, 0) + 1

    valid = {k: v for k, v in tally.items() if k is not None}
    if not valid:
        return None

    max_votes = max(valid.values())
    top = [k for k, v in valid.items() if v == max_votes]

    if len(top) == 1:
        return top[0]
    return None  # 需要PK


def get_sheriff_speech_order(candidates: List["PlayerState"]) -> list[int]:
    """
    警长竞选发言顺序：按号码从小到大（方式A）。
    """
    sorted_candidates = sorted(candidates, key=lambda p: p.seat_number)
    return [p.player_id for p in sorted_candidates]
