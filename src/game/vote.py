"""
投票模块：计票、平票判定、PK流程。
"""
from typing import Optional, List, Tuple

from .actions import Faction
from ..state.action_record import VoteRecord


def count_votes(
    votes: list[VoteRecord],
    state: "GameState"
) -> dict[Optional[int], float]:
    """
    统计投票结果。返回 {target_id: 总票数}。
    None key = 弃权。
    警长票权 = 1.5。
    """
    tally: dict[Optional[int], float] = {}
    for v in votes:
        weight = v.weight
        # 警长票权加权
        if v.voter_id == state.sheriff_id:
            sheriff = state.get_player(v.voter_id)
            if sheriff and sheriff.is_alive:
                weight = 1.5

        target = v.target_id
        tally[target] = tally.get(target, 0.0) + weight
    return tally


def find_max_vote_target(
    tally: dict[Optional[int], float]
) -> Tuple[Optional[int], float]:
    """找到得票最高的目标。"""
    if not tally:
        return None, 0.0

    # 排除弃权
    valid = {k: v for k, v in tally.items() if k is not None}
    if not valid:
        return None, 0.0

    max_target = max(valid, key=valid.get)
    return max_target, valid[max_target]


def is_tie(tally: dict[Optional[int], float]) -> bool:
    """判定是否平票。"""
    valid = {k: v for k, v in tally.items() if k is not None}
    if not valid:
        return False
    max_votes = max(valid.values())
    top = [k for k, v in valid.items() if v == max_votes]
    return len(top) >= 2


def get_pk_players(tally: dict[Optional[int], float]) -> list[int]:
    """返回平票PK的玩家ID列表。"""
    valid = {k: v for k, v in tally.items() if k is not None}
    if not valid:
        return []
    max_votes = max(valid.values())
    return [k for k, v in valid.items() if v == max_votes]
