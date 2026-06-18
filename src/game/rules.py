"""
游戏规则辅助模块：行动合法性校验、夜间结算逻辑。
所有逻辑为确定性代码，不依赖LLM。
"""
from typing import Optional, Tuple

from .actions import GamePhase, SubPhase, Faction, ActionType, DeathCause
from ..roles.werewolf import Werewolf
from ..roles.guard import Guard
from ..roles.witch import Witch
from ..roles.hunter import Hunter
from ..roles.seer import Seer


def validate_night_action(
    action_type: ActionType,
    actor_id: int,
    target_id: Optional[int],
    state: "GameState"
) -> Tuple[bool, str]:
    """
    验证夜间行动是否合法。返回 (是否合法, 错误信息)。
    """
    actor = state.get_player(actor_id)
    if not actor or not actor.is_alive:
        return False, "行动者已死亡"

    role = actor.role

    if action_type == ActionType.KILL:
        if not isinstance(role, Werewolf):
            return False, "只有狼人可以在夜晚刀人"
        if target_id is None:
            return False, "必须指定目标"
        if target_id not in state.alive_player_ids:
            return False, f"{target_id}号玩家已死亡"
        if target_id in actor.knowledge.werewolf_teammates:
            return False, "不能刀狼同伴"

    elif action_type == ActionType.PROTECT:
        if not isinstance(role, Guard):
            return False, "只有守卫可以守护"
        if target_id is None:
            return False, "必须指定守护目标"
        if target_id not in state.alive_player_ids:
            return False, f"{target_id}号玩家已死亡"
        if actor.knowledge.last_protected == target_id:
            return False, "不能连续两晚守护同一名玩家"

    elif action_type == ActionType.CHECK:
        if not isinstance(role, Seer):
            return False, "只有预言家可以查验"
        if target_id is None:
            return False, "必须指定查验目标"
        if target_id not in state.alive_player_ids:
            return False, f"{target_id}号玩家已死亡"

    elif action_type == ActionType.ANTIDOTE:
        if not isinstance(role, Witch):
            return False, "只有女巫可以使用解药"
        if not actor.knowledge.antidote_available:
            return False, "解药已使用"
        if target_id == actor_id:
            return False, "不能自救"

    elif action_type == ActionType.POISON:
        if not isinstance(role, Witch):
            return False, "只有女巫可以使用毒药"
        if not actor.knowledge.poison_available:
            return False, "毒药已使用"
        if target_id is None:
            return False, "必须指定目标"
        if target_id not in state.alive_player_ids:
            return False, f"{target_id}号玩家已死亡"

    elif action_type == ActionType.SHOOT:
        if not isinstance(role, Hunter):
            return False, "只有猎人可以开枪"
        if not actor.knowledge.can_shoot:
            return False, "当前无法开枪（可能被毒）"
        if target_id is None:
            return False, "必须指定目标"
        if target_id not in state.alive_player_ids:
            return False, f"{target_id}号玩家已死亡"

    return True, ""


def resolve_night(
    state: "GameState"
) -> list[Tuple[int, DeathCause]]:
    """
    夜间结算：计算所有死亡，返回 [(player_id, cause), ...]。
    处理顺序：狼刀 → 守卫守护 → 解药 → 毒药 → 奶穿判定。
    屠边优先：如果狼人完成屠边，即使最后一狼被毒也判狼赢。
    """
    deaths: dict[int, DeathCause] = {}
    night = state.night_actions

    # 1. 狼刀目标
    killed_by_wolves = night.werewolf_kill
    saved = False
    protected = night.guard_protect

    # 2. 守卫守护判定
    if protected is not None and killed_by_wolves == protected:
        saved = True

    # 3. 女巫解药
    antidote_target = None
    if night.witch_antidote and killed_by_wolves is not None:
        witch = _find_witch(state)
        if witch and witch.knowledge.antidote_available:
            antidote_target = killed_by_wolves
            witch.knowledge.antidote_available = False

    # 4. 奶穿判定
    if killed_by_wolves is not None:
        if saved and night.witch_antidote:
            # 同守同救 = 奶穿，死亡
            deaths[killed_by_wolves] = DeathCause.GUARD_WITCH_CONFLICT
        elif not saved:
            # 未被守护，确定死亡（如果没有被解药救）
            if not night.witch_antidote:
                deaths[killed_by_wolves] = DeathCause.WEREWOLF_KILL
        # 如果被守护且女巫没有救 → 平安（不计入death）

    # 5. 女巫毒药
    if night.witch_poison is not None:
        poison_target = night.witch_poison
        deaths[poison_target] = DeathCause.POISON
        witch = _find_witch(state)
        if witch and witch.knowledge.poison_available:
            witch.knowledge.poison_available = False

    return [(pid, cause) for pid, cause in deaths.items()]


def check_win_condition(state: "GameState") -> Optional[Faction]:
    """
    检查胜利条件（屠边规则）。
    规则：狼刀在先 — 先判断狼人是否完成屠边，
    再判断好人是否消灭所有狼人。
    """
    # 狼人胜利条件：所有平民出局 或 所有神职出局
    if state.all_villagers_dead():
        return Faction.WEREWOLF
    if state.all_gods_dead():
        return Faction.WEREWOLF

    # 好人胜利条件：所有狼人出局
    if state.all_werewolves_dead():
        return Faction.VILLAGER

    return None


def _find_witch(state: "GameState") -> Optional["PlayerState"]:
    from ..roles.witch import Witch
    for p in state.players:
        if isinstance(p.role, Witch):
            return p
    return None


def get_default_speech_order(
    state: "GameState",
    sheriff_id: Optional[int] = None,
    direction: Optional[str] = None
) -> list[int]:
    """
    返回发言顺序（座位号列表）。
    """
    alive = sorted([p.seat_number for p in state.get_alive_players()])

    if sheriff_id is not None and direction:
        # 有警长，从警长指定方向开始
        sheriff = state.get_player(sheriff_id)
        if sheriff and sheriff.is_alive:
            sheriff_seat = sheriff.seat_number
            sorted_alive = sorted(alive)
            if direction == "clockwise":
                # 警长左手边开始顺时针 = 号码从小到大的下一个
                idx = sorted_alive.index(sheriff_seat)
                order = sorted_alive[idx + 1:] + sorted_alive[:idx]
            else:
                # 警长右手边开始逆时针 = 号码从大到小
                sorted_desc = sorted(alive, reverse=True)
                idx = sorted_desc.index(sheriff_seat)
                order = sorted_desc[idx + 1:] + sorted_desc[:idx]
            return order

    # 无警长：从最小号码存活玩家开始顺时针
    return alive


def get_vote_order(state: "GameState") -> list[int]:
    """
    返回投票顺序。警长最后投票。
    """
    alive = sorted([p.seat_number for p in state.get_alive_players()
                    if p.is_alive])
    if state.sheriff_id is not None:
        sheriff = state.get_player(state.sheriff_id)
        if sheriff and sheriff.is_alive:
            seat = sheriff.seat_number
            alive.remove(seat)
            alive.append(seat)  # 警长最后
    return alive
