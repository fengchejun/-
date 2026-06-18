"""
提示词构造器：按6块结构拼接每次LLM调用的提示词。
BLOCK 1: [RULES] — 游戏规则（system prompt）
BLOCK 2: [STATE] — 当前全局状态摘要
BLOCK 3: [HISTORY] — 公开发言记录
BLOCK 4: [IDENTITY] — 角色身份 + 性格
BLOCK 5: [KNOWLEDGE] — 私密信息
BLOCK 6: [TASK] — 当前任务（含阵营策略+性格行为指令）
"""
from typing import Optional

from ..state.game_state import GameState
from ..state.player_state import PlayerState, PlayerKnowledge
from ..game.actions import GamePhase, Faction, DeathCause
from .prompt_templates import (
    get_player_system_prompt,
    get_strategy_block,
    get_personality_block,
    get_faction_hint,
    get_declare_strategy_hint,
    get_withdraw_strategy_hint,
    WEREWOLF_DISCUSS_ROUND1_TASK,
    WEREWOLF_DISCUSS_ROUND2_TASK,
    WEREWOLF_VOTE_TASK,
    GUARD_TASK,
    SEER_TASK,
    WITCH_ANTIDOTE_TASK,
    WITCH_POISON_TASK,
    HUNTER_SHOOT_TASK,
    SPEECH_TASK,
    SPEECH_BEHAVIOR_GUIDE,
    VOTE_TASK,
    SHERIFF_SPEECH_TASK,
    SHERIFF_VOTE_TASK,
    SHERIFF_DECLARE_TASK,
    SHERIFF_WITHDRAW_TASK,
    SHERIFF_DIRECTION_TASK,
    SELF_EXPLODE_TASK,
)


class PromptBuilder:
    def __init__(self):
        self._rules_cache = get_player_system_prompt()

    # ------------------------------------------------------------------
    # 公开方法
    # ------------------------------------------------------------------

    def build_werewolf_discuss_round1(
        self, player: PlayerState, state: GameState, round_num: int,
        prior_speeches: str = ""
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        prior_block = f"## 在你之前的同伴发言\n{prior_speeches}" if prior_speeches else "（你是第一个发言的，没有之前的发言）"
        task = WEREWOLF_DISCUSS_ROUND1_TASK.format(
            round_number=round_num,
            teammates=self._format_teammates(player.knowledge),
            alive_players=self._format_alive_seats(state),
            prior_speeches=prior_block,
        )
        user += task
        return system, user

    def build_werewolf_discuss_round2(
        self, player: PlayerState, state: GameState, round_num: int,
        round1_transcript: str, prior_speeches: str = ""
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        prior_block = f"## 在你之前的同伴第二轮发言\n{prior_speeches}" if prior_speeches else "（你是第二轮第一个发言的，没有之前的发言）"
        task = WEREWOLF_DISCUSS_ROUND2_TASK.format(
            round1_transcript=round1_transcript,
            prior_speeches=prior_block,
        )
        user += task
        return system, user

    def build_werewolf_vote(
        self, player: PlayerState, state: GameState,
        round1_transcript: str, round2_transcript: str
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        task = WEREWOLF_VOTE_TASK.format(
            round1_transcript=round1_transcript,
            round2_transcript=round2_transcript,
        )
        user += task
        return system, user

    def build_guard(
        self, player: PlayerState, state: GameState, round_num: int
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        task = GUARD_TASK.format(
            round_number=round_num,
            alive_players=self._format_alive_seats(state),
            last_protected=(
                str(player.knowledge.last_protected) + "号"
                if player.knowledge.last_protected else "无"
            ),
            protection_history=self._format_list(player.knowledge.protection_history),
        )
        user += task
        return system, user

    def build_seer(
        self, player: PlayerState, state: GameState, round_num: int
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        checks = player.knowledge.check_results
        history = "\n".join(
            f"  第{c.round_number}夜查验{c.target_id}号: {c.result}"
            for c in checks
        ) if checks else "（尚未查验过任何玩家）"
        task = SEER_TASK.format(
            round_number=round_num,
            alive_players=self._format_alive_seats(state),
            check_history=history,
        )
        user += task
        return system, user

    def build_witch_antidote(
        self, player: PlayerState, state: GameState, round_num: int
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        killed = player.knowledge.who_died_tonight
        killed_str = f"{killed}号" if killed else "无人（平安夜）"
        task = WITCH_ANTIDOTE_TASK.format(
            round_number=round_num,
            killed_player=killed_str,
            antidote_status="可用" if player.knowledge.antidote_available else "已使用",
            poison_status="可用" if player.knowledge.poison_available else "已使用",
        )
        user += task
        return system, user

    def build_witch_poison(
        self, player: PlayerState, state: GameState, round_num: int
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        antidote_used = (
            "已使用解药救活被刀玩家"
            if state.night_actions.witch_antidote else "未使用解药"
        )
        task = WITCH_POISON_TASK.format(
            antidote_decision=antidote_used,
            alive_players=self._format_alive_seats(state),
        )
        user += task
        return system, user

    def build_hunter_shoot(
        self, player: PlayerState, state: GameState, death_cause: str
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        can_text = (
            "你可以开枪带走一名存活玩家。"
            if player.knowledge.can_shoot else "你被女巫毒杀，无法开枪。"
        )
        task = HUNTER_SHOOT_TASK.format(
            death_cause=death_cause,
            can_shoot_text=can_text,
            alive_players=self._format_alive_seats(state),
        )
        user += task
        return system, user

    def build_speech(
        self, player: PlayerState, state: GameState, round_num: int,
        speech_order: int, speech_context: str = ""
    ) -> tuple[str, str]:
        system = self._rules_cache

        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        personality = get_personality_block(
            player.personality.description if player.personality else "普通玩家"
        )
        hint = get_faction_hint(faction)

        # 构建基础块（固定内容在前，动态在后——缓存优化）
        identity_block = self._build_identity_block(player)
        self_actions_block = self._build_self_actions_block(player)
        timeline_block = self._build_timeline_block(state)
        knowledge_block = self._build_knowledge_block(player.knowledge, player, state)
        state_block = self._build_state_block(state)
        history_block = self._build_history_block(state, player.player_id)

        user = f"""
---

{identity_block}

---

{self_actions_block}

---

{timeline_block}

---

{knowledge_block}

---

{state_block}

---

{history_block}
"""

        # 生成去重提示：本日前面的发言者主要说了什么
        diversity_hint = self._build_diversity_hint(state)

        task = SPEECH_TASK.format(
            round_number=round_num,
            speech_context=speech_context,
            order=speech_order,
            alive_players=self._format_alive_seats(state),
            diversity_hint=diversity_hint,
            strategy_block=strategy,
            personality_block=personality,
            behavior_guide=SPEECH_BEHAVIOR_GUIDE,
            faction_hint=hint,
        )
        user += task
        return system, user

    @staticmethod
    def _build_diversity_hint(state: GameState) -> str:
        """生成去重提示：提取本日已发言者的主要观点摘要。"""
        # 只取最近一轮的发言（按 round_number 过滤当前轮次）
        current_round = state.round_number
        recent_speeches = [
            r for r in state.conversation_log
            if getattr(r, 'round_number', current_round) == current_round
        ]
        if not recent_speeches:
            return "（你是本日第一个发言的玩家，没有前人的观点需要规避。）"

        # 取最近10条，提取每条的第一句作为要点
        points = []
        for record in recent_speeches[-10:]:
            speaker = state.get_player(record.speaker_id)
            seat = speaker.seat_number if speaker else "?"
            first_sentence = record.content.split("。")[0].split("，")[0][:60]
            points.append(f"  {seat}号: {first_sentence}...")

        summary = "\n".join(points)
        return f"""## 本日前人发言要点（避免重复！）
前面玩家的主要观点摘要：
{summary}

请确保你的发言有独立价值。如果上面已经有你认同的观点，简单引用即可，不要重复论述。找一个新的角度切入，或补充前人未提到的论据。"""

    def build_vote(self, player: PlayerState, state: GameState) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        task = VOTE_TASK.format(
            alive_players=self._format_alive_seats(state),
            strategy_block=strategy,
        )
        user += task
        return system, user

    def build_sheriff_declare(
        self, player: PlayerState, state: GameState
    ) -> tuple[str, str]:
        """决定是否上警参选。"""
        system = self._rules_cache
        user = self._build_base_blocks(player, state)

        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        personality = get_personality_block(
            player.personality.description if player.personality else "普通玩家"
        )
        hint = get_declare_strategy_hint(faction)
        role_strategy = self._get_declare_role_strategy(player)

        # 狼人：注入上一夜完整讨论记录
        night_discussion_block = ""
        if player.knowledge.last_night_discussion:
            night_discussion_block = f"""
---
##  上一夜狼队讨论回顾（供上警决策参考）
{player.knowledge.last_night_discussion}
"""

        task = SHERIFF_DECLARE_TASK.format(
            alive_players=self._format_alive_seats(state),
            strategy_block=strategy,
            personality_block=personality,
            declare_strategy_hint=hint,
            declare_role_strategy=role_strategy,
        )
        user += night_discussion_block + task
        return system, user

    def build_sheriff_withdraw(
        self, player: PlayerState, state: GameState
    ) -> tuple[str, str]:
        """决定是否退水。包含完整的上下文——之前的所有竞选发言。"""
        system = self._rules_cache

        # 完整上下文块
        identity_block = self._build_identity_block(player)
        self_actions_block = self._build_self_actions_block(player)
        timeline_block = self._build_timeline_block(state)
        knowledge_block = self._build_knowledge_block(player.knowledge, player, state)
        state_block = self._build_state_block(state)
        history_block = self._build_history_block(state, player.player_id)

        user = f"""
---

{identity_block}

---

{self_actions_block}

---

{timeline_block}

---

{knowledge_block}

---

{state_block}

---

{history_block}
"""

        candidates = [p for p in state.get_alive_players()
                      if p.is_sheriff_candidate and p.player_id != player.player_id]
        others = ", ".join(f"{p.seat_number}号" for p in candidates) or "仅你一人"

        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        role_hint = get_withdraw_strategy_hint(faction)
        role_strategy = self._get_withdraw_role_strategy(player)

        task = SHERIFF_WITHDRAW_TASK.format(
            other_candidates=others,
            strategy_block=strategy,
            withdraw_strategy_hint=role_hint,
            withdraw_role_strategy=role_strategy,
        )
        user += task
        return system, user

    def build_sheriff_speech(
        self, player: PlayerState, state: GameState
    ) -> tuple[str, str]:
        system = self._rules_cache

        identity_block = self._build_identity_block(player)
        self_actions_block = self._build_self_actions_block(player)
        timeline_block = self._build_timeline_block(state)
        knowledge_block = self._build_knowledge_block(player.knowledge, player, state)
        state_block = self._build_state_block(state)
        history_block = self._build_history_block(state, player.player_id)

        user = f"""
---

{identity_block}

---

{self_actions_block}

---

{timeline_block}

---

{knowledge_block}

---

{state_block}

---

{history_block}
"""

        candidates = [p for p in state.get_alive_players()
                      if p.is_sheriff_candidate and p.player_id != player.player_id]
        others = ", ".join(f"{p.seat_number}号" for p in candidates) or "暂无其他人"

        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        personality = get_personality_block(
            player.personality.description if player.personality else "普通玩家"
        )

        # 检查是否有前人发言
        has_prior_sheriff_speeches = any(
            "sheriff" in record.phase for record in state.conversation_log
        )
        if has_prior_sheriff_speeches:
            prev_note = "在你之前的候选人发言已在上方「公开发言记录」中显示，请引用和点评。"
        else:
            prev_note = "你是第一个发言的候选人。此前没有任何发言记录，请不要引用不存在的发言。"

        diversity_hint = self._build_diversity_hint(state)
        role_strategy = self._get_sheriff_role_strategy(player)

        task = SHERIFF_SPEECH_TASK.format(
            other_candidates=others,
            alive_players=self._format_alive_seats(state),
            diversity_hint=diversity_hint,
            strategy_block=strategy,
            personality_block=personality,
            behavior_guide=SPEECH_BEHAVIOR_GUIDE,
            previous_speeches_note=prev_note,
            role_strategy=role_strategy,
        )
        user += task
        return system, user

    def build_sheriff_vote(
        self, player: PlayerState, state: GameState
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        candidates = [p for p in state.get_alive_players()
                      if p.is_sheriff_candidate and p.player_id != player.player_id]
        cand_str = ", ".join(f"{p.seat_number}号" for p in candidates)

        # 找出已退水的玩家，明确告诉AI不要投给他们
        withdrawn = [p for p in state.players
                     if p.has_withdrawn and not p.is_sheriff_candidate]
        if withdrawn:
            withdrawn_str = ", ".join(f"{p.seat_number}号" for p in withdrawn)
            withdrawn_note = f"注意：以下玩家已退水且不是候选人，不要投给他们: {withdrawn_str}"
        else:
            withdrawn_note = ""

        faction = "werewolf" if player.knowledge.own_faction == Faction.WEREWOLF else "good"
        strategy = get_strategy_block(faction)
        task = SHERIFF_VOTE_TASK.format(
            candidates=cand_str,
            strategy_block=strategy,
            withdrawn_note=withdrawn_note,
        )
        user += task
        return system, user

    def build_sheriff_direction(
        self, sheriff: PlayerState, state: GameState
    ) -> tuple[str, str]:
        """警长决定发言方向。"""
        system = self._rules_cache
        user = self._build_base_blocks(sheriff, state)
        task = SHERIFF_DIRECTION_TASK.format(
            seat=sheriff.seat_number,
            round=state.round_number,
            alive=self._format_alive_seats(state),
        )
        user += task
        return system, user

    def build_self_explode_check(
        self, player: PlayerState, state: GameState, context: str
    ) -> tuple[str, str]:
        system = self._rules_cache
        user = self._build_base_blocks(player, state)
        task = SELF_EXPLODE_TASK.format(explode_context=context)
        user += task
        return system, user

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------

    def _build_base_blocks(self, player: PlayerState, state: GameState) -> str:
        # 固定内容放前面（缓存命中），动态内容放后面
        identity_block = self._build_identity_block(player)
        self_actions_block = self._build_self_actions_block(player)
        timeline_block = self._build_timeline_block(state)
        knowledge_block = self._build_knowledge_block(player.knowledge, player, state)
        state_block = self._build_state_block(state)
        history_block = self._build_history_block(state, player.player_id)
        return f"""
---

{identity_block}

---

{self_actions_block}

---

{timeline_block}

---

{knowledge_block}

---

{state_block}

---

{history_block}
"""

    def _build_state_block(self, state: GameState) -> str:
        lines = ["## 当前游戏状态"]
        lines.append(f"- 第 {state.round_number} 天")
        lines.append(f"- 阶段: {state.phase.value}")
        if state.sub_phase:
            lines.append(f"- 子阶段: {state.sub_phase.value}")
        # 本局配置（提醒AI角色构成和狼总数）
        lines.append("- 本局配置: 4狼人 | 预言家 女巫 猎人 守卫 | 4村民")
        lines.append(f"- 存活玩家 ({state.get_alive_count()}人): {self._format_alive_seats(state)}")

        # 死亡信息：简要摘要（详情见上方时间线）
        if state.dead_player_ids:
            confirmed_wolves = [sid for sid, cause in state.dead_player_ids.items()
                               if cause == DeathCause.SELF_EXPLODE]
            lines.append(f"- 已死亡 ({len(state.dead_player_ids)}人): {', '.join(f'{sid}号' for sid in state.dead_player_ids)}")
            if confirmed_wolves:
                remaining = 4 - len(confirmed_wolves)
                lines.append(f"  -> 已确认狼人: {', '.join(f'{sid}号' for sid in confirmed_wolves)}（剩余{remaining}狼存活）")
        else:
            lines.append("- 已死亡: 无（4狼全部存活）")

        if state.sheriff_id:
            sheriff = state.get_player(state.sheriff_id)
            if sheriff:
                lines.append(f"- 警长: {sheriff.seat_number}号")
        else:
            lines.append("- 警长: 无（本局没有警长）")
        return "\n".join(lines)

    def _build_history_block(self, state: GameState, current_player_id: int = None) -> str:
        lines = ["## 公开发言记录"]
        if not state.conversation_log:
            lines.append("（还没有发言记录）")
        else:
            for record in state.conversation_log[-60:]:
                player = state.get_player(record.speaker_id)
                seat = player.seat_number if player else "?"
                label = "[竞选]" if "sheriff" in record.phase else "[遗言]" if "last_words" in record.phase else ""
                # 自己的发言标记为"你"，他人的保持号码
                if record.speaker_id == current_player_id:
                    prefix = f"你({seat}号)"
                else:
                    prefix = f"{seat}号"
                lines.append(f"{label} {prefix}: {record.content}")

        return "\n".join(lines)

    def _build_identity_block(self, player: PlayerState) -> str:
        lines = ["## 你的身份信息"]
        lines.append(f"- 座位号: {player.seat_number}号")
        lines.append(f"- 身份: {player.role.display_name if player.role else '未知'}")
        faction_name = "狼人阵营" if player.knowledge.own_faction == Faction.WEREWOLF else "好人阵营"
        lines.append(f"- 阵营: {faction_name}")
        if player.personality:
            lines.append(f"- 性格: {player.personality.description}")
        return "\n".join(lines)

    def _build_self_actions_block(self, player: PlayerState) -> str:
        """构建「你的行动记录」块——本局该AI所有行动及结果，醒目展示。"""
        actions = player.knowledge.self_actions
        if not actions:
            return "## 你的行动记录\n（本局暂无行动记录）"

        lines = ["##  你的行动记录（请牢记！）"]
        lines.append("以下是你本局至今的所有行动及结果：")
        lines.append("")

        # 行动类型中文标签
        type_labels = {
            "kill": "刀人",
            "check": "查验",
            "guard": "守护",
            "antidote": "解药",
            "poison": "毒药",
            "shoot": "开枪",
            "vote": "投票",
            "self_explode": "自爆",
            "declare": "上警",
            "withdraw": "退水",
        }

        for a in actions:
            label = type_labels.get(a.action_type, a.action_type)
            round_label = f"第{a.round_number}夜" if a.phase == "night" else f"第{a.round_number}天"
            lines.append(f"  [{round_label}] {label}: {a.result}")

        return "\n".join(lines)

    def _build_timeline_block(self, state: GameState) -> str:
        """构建「关键事件时间线」块——公开可见的系统事件汇总。"""
        lines = ["##  游戏关键事件时间线（请牢记！）"]
        lines.append("以下是本局所有公开可见的关键事件：")
        lines.append("")

        # 收集警长竞选信息
        sheriff_info = self._collect_sheriff_election_info(state)

        # 收集投票信息，按轮次分组
        votes_by_round = {}
        for v in state.vote_history:
            if v.phase == "sheriff":
                continue
            if v.round_number not in votes_by_round:
                votes_by_round[v.round_number] = []
            votes_by_round[v.round_number].append(v)

        # 收集夜间信息
        night_map = {n.round_number: n for n in state.night_history}

        max_round = state.round_number
        entries = []

        # 第0夜 — 不会出现（round_number从1开始），保留检查以防万一
        if 0 in night_map:
            nr = night_map[0]
            if nr.is_peaceful:
                entries.append("第0夜（首夜）: 平安夜")
            else:
                death_strs = [f"{pid}号死亡" for pid, _ in nr.deaths]
                entries.append(f"第0夜（首夜）: {', '.join(death_strs)}")

        # 每天：先夜后昼
        for day_num in range(1, max_round + 1):
            # 先展示当晚事件（在白天事件之前）
            if day_num in night_map:
                nr = night_map[day_num]
                if nr.is_peaceful:
                    entries.append(f"第{day_num}夜: 平安夜")
                else:
                    death_strs = []
                    for pid, cause in nr.deaths:
                        cause_label = "（自爆狼）" if cause == DeathCause.SELF_EXPLODE else ""
                        death_strs.append(f"{pid}号死亡{cause_label}")
                    entries.append(f"第{day_num}夜: {', '.join(death_strs)}")

            if day_num == 1 and sheriff_info:
                entries.append(f"第1天 警长竞选: {sheriff_info}")

            day_votes = votes_by_round.get(day_num, [])
            if day_votes:
                vote_strs = []
                target_counts = {}
                for v in day_votes:
                    voter = state.get_player(v.voter_id)
                    v_seat = voter.seat_number if voter else "?"
                    if v.target_id is None:
                        vote_strs.append(f"{v_seat}号弃权")
                    else:
                        target = state.get_player(v.target_id)
                        t_seat = target.seat_number if target else "?"
                        vote_strs.append(f"{v_seat}号→{t_seat}号")
                        target_counts[v.target_id] = target_counts.get(v.target_id, 0) + 1

                vote_summary = ", ".join(vote_strs) if vote_strs else "无人投票"

                banished = [
                    f"{state.get_player(tid).seat_number}号"
                    for tid in target_counts
                    if tid in state.dead_player_ids
                    and state.dead_player_ids[tid] == DeathCause.VOTE
                ]

                if banished:
                    entries.append(f"第{day_num}天 放逐投票: {vote_summary} -> {', '.join(banished)}被放逐")
                else:
                    entries.append(f"第{day_num}天 放逐投票: {vote_summary}")

        if not entries:
            lines.append("（游戏刚开始，暂无事件记录）")
        else:
            for e in entries:
                lines.append(f"- {e}")

        # 当前存活 + 狼坑
        lines.append("")
        lines.append(f"当前存活: {self._format_alive_seats(state)}")
        confirmed_wolves = [
            f"{sid}号" for sid, cause in state.dead_player_ids.items()
            if cause == DeathCause.SELF_EXPLODE
        ]
        if confirmed_wolves:
            remaining = 4 - len(confirmed_wolves)
            lines.append(f"已确认狼人: {', '.join(confirmed_wolves)}（剩余{remaining}狼存活）")

        return "\n".join(lines)

    @staticmethod
    def _collect_sheriff_election_info(state: GameState) -> str:
        """收集警长竞选过程信息。"""
        ever_declared = [p for p in state.players if not p.was_never_candidate]
        if not ever_declared:
            return ""

        all_declared = sorted(set(p.seat_number for p in ever_declared))
        withdrawn = [p for p in ever_declared if p.has_withdrawn]

        parts = [f"候选人: {', '.join(f'{s}号' for s in all_declared)}"]

        if withdrawn:
            withdrawn_seats = sorted(p.seat_number for p in withdrawn)
            parts.append(f"退水: {', '.join(f'{s}号' for s in withdrawn_seats)}")

        if state.sheriff_id:
            sheriff = state.get_player(state.sheriff_id)
            if sheriff:
                parts.append(f"当选警长: {sheriff.seat_number}号")
        elif len(ever_declared) > 0:
            parts.append("结果: 本局无警长")

        return " -> ".join(parts) if parts else ""

    def _build_knowledge_block(self, knowledge: PlayerKnowledge, player: PlayerState = None, state: GameState = None) -> str:
        lines = ["## 你独享的私密信息"]
        if knowledge.werewolf_teammates:
            mates = ", ".join(f"{s}号" for s in sorted(knowledge.werewolf_teammates))
            lines.append(f"- 你的狼同伴: {mates}")
        if knowledge.check_results:
            lines.append("- 查验记录:")
            for c in knowledge.check_results:
                lines.append(f"  第{c.round_number}夜 → {c.target_id}号是 {c.result}")
        if knowledge.own_role and knowledge.own_role.role_name == "witch":
            lines.append(f"- 解药: {'可用' if knowledge.antidote_available else '已使用'}")
            lines.append(f"- 毒药: {'可用' if knowledge.poison_available else '已使用'}")
            if knowledge.who_died_tonight:
                lines.append(f"- 今晚被狼人杀害的玩家（刀口/银水）: {knowledge.who_died_tonight}号")
            if knowledge.antidote_target:
                lines.append(f"- 你使用解药救了: {knowledge.antidote_target}号")
            if knowledge.poison_target:
                lines.append(f"- 你使用毒药毒了: {knowledge.poison_target}号")
        if knowledge.protection_history:
            history = ", ".join(f"{s}号" for s in knowledge.protection_history)
            lines.append(f"- 守护历史: {history}")
            if knowledge.last_protected:
                lines.append(f"- 上一晚守护: {knowledge.last_protected}号")
        if knowledge.inner_thoughts:
            lines.append("- 心路历程（之前的内心推理）:")
            for t in knowledge.inner_thoughts[-5:]:
                lines.append(f"  [{t.phase}] {t.content[:150]}")
        if len(lines) == 1:
            lines.append("（没有额外的私密信息）")

        # 追加公开行为摘要
        if player and state:
            action_summary = self._build_self_action_summary(player, state)
            lines.append("")
            lines.append(action_summary)

        return "\n".join(lines)

    def _build_self_action_summary(self, player: PlayerState, state: GameState) -> str:
        """从对话记录和投票记录中提取玩家本局的公开行为摘要。"""
        lines = ["## 你在本局的公开行为"]
        has_actions = False

        # 1. 警长竞选参与状态
        if player.is_sheriff_candidate and not player.has_withdrawn:
            lines.append("- 警长竞选: 你正在竞选警长")
            has_actions = True
        if player.has_withdrawn:
            lines.append("- 警长竞选: 你退水了，不再竞选警长")
            has_actions = True
        elif player.was_never_candidate:
            lines.append("- 警长竞选: 你留在警下，没有上警")
            has_actions = True

        # 2. 从对话记录提取自己的发言
        own_speeches = [r for r in state.conversation_log if r.speaker_id == player.player_id]
        for record in own_speeches:
            phase_label = ""
            if "sheriff" in record.phase:
                phase_label = "警长竞选发言"
            elif "last_words" in record.phase:
                phase_label = "遗言"
            elif "speech" in record.phase:
                phase_label = f"第{record.round_number}天发言"
            else:
                phase_label = record.phase

            # 取第一句作为摘要
            first_sentence = record.content.split("。")[0].split("！")[0][:80]
            lines.append(f"- {phase_label}: {first_sentence}")
            has_actions = True

        # 3. 从投票记录提取自己的投票
        own_votes = [v for v in state.vote_history if v.voter_id == player.player_id]
        for v in own_votes:
            phase = "警长投票" if v.phase == "sheriff" else f"第{v.round_number}天放逐投票"
            if v.target_id is None:
                lines.append(f"- {phase}: 你弃权了")
            else:
                target = state.get_player(v.target_id)
                target_seat = target.seat_number if target else "?"
                lines.append(f"- {phase}: 你投了{target_seat}号")
            has_actions = True

        if not has_actions:
            lines.append("（暂无公开行为记录）")

        return "\n".join(lines)

    def _get_sheriff_role_strategy(self, player: PlayerState) -> str:
        """按玩家实际角色返回警长竞选发言策略（只返回一条，不展示其他选项）。"""
        role_name = player.role.role_name if player.role else "villager"
        if role_name == "seer":
            return "你是真预言家。你必须跳出来报查验+完整警徽流（第一警徽流、第二警徽流）。不跳等于把警徽白送狼人。"
        if role_name == "werewolf":
            return "你是狼人。悍跳预言家可以抢警徽，但注意时机——如果前面已经有多人起跳预言家，你再加入只会让局面更混乱。如果决定悍跳，认真编造查验和警徽流。如果选择不跳，用分析帮狼同伴冲票。"
        if role_name in ("witch", "hunter", "guard"):
            return "你是神职。帮好人分析谁更像真预言家——具体站边，说清理由。可以适当隐藏神职身份。不要轻易跳预言家。"
        # villager
        return "你是村民。帮好人分析场上的预言家谁像真的——具体站边，说清理由。不要跳预言家，除非你有明确的战术目的（如挡刀/炸身份）且能在真预言家出现后立刻退水认好。"

    def _get_declare_role_strategy(self, player: PlayerState) -> str:
        """按玩家实际角色返回上警决策策略。"""
        role_name = player.role.role_name if player.role else "villager"
        if role_name == "seer":
            return "- 你是预言家，**必须上警**！不上警等于把警徽白送给狼人。上警后跳预言家报查验+留警徽流。"
        if role_name == "werewolf":
            return "- 你是狼人，建议上警。可以悍跳预言家抢警徽，也可以上警帮狼同伴冲票或混水摸鱼。留在警下投票也有战术价值。"
        if role_name in ("witch", "hunter", "guard"):
            return "- 你是神职。可以上警帮好人分析站边，也可以留在警下投票隐藏身份。如果你上警，不要轻易跳预言家。"
        return "- 你是村民。可以上警帮好人分析，也可以留在警下投票。不要轻易跳预言家。"

    def _get_withdraw_role_strategy(self, player: PlayerState) -> str:
        """按玩家实际角色返回退水策略。"""
        role_name = player.role.role_name if player.role else "villager"
        if role_name == "seer":
            return "你是真预言家，**绝对不能退水**！退了等于把警徽白送给狼人。"
        if role_name == "werewolf":
            return "你是狼人。如果你已经跳了预言家，**绝对不能退水**——退水等于认狼，必须死扛到底。如果你没跳预言家，可以灵活决定是否退水。"
        # 好人（神职或村民）
        if player.has_withdrawn:
            return "你已经退水了。"
        return "如果你在发言中跳了预言家诈身份，且现在场上有你认为是真预言家的人：应该退水并说明动机。如果你没有跳预言家，退水可以让票集中给真预言家。"

    def _format_alive_seats(self, state: GameState) -> str:
        seats = sorted(p.seat_number for p in state.get_alive_players())
        return ", ".join(f"{s}号" for s in seats)

    def _format_teammates(self, knowledge: PlayerKnowledge) -> str:
        if not knowledge.werewolf_teammates:
            return "（无同伴）"
        return ", ".join(f"{s}号" for s in sorted(knowledge.werewolf_teammates))

    def _format_list(self, items: list) -> str:
        if not items:
            return "（无记录）"
        return ", ".join(str(i) + "号" for i in items)
