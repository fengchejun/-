"""
游戏引擎：主循环，编排整个游戏流程。
"""
import random
import logging
from typing import Optional, List

from ..state.game_state import GameState, NightActions
from ..state.player_state import PlayerState, PlayerKnowledge, PersonalityProfile
from ..state.action_record import VoteRecord, CheckRecord, ThoughtRecord, SelfActionRecord, NightRecord
from ..game.actions import (
    GamePhase, SubPhase, Faction, ActionType, DeathCause
)
from ..game import rules as game_rules
from ..game.vote import count_votes, find_max_vote_target, is_tie, get_pk_players

from ..roles.werewolf import Werewolf
from ..roles.seer import Seer
from ..roles.witch import Witch
from ..roles.hunter import Hunter
from ..roles.guard import Guard
from ..roles.villager import Villager

from ..llm.client import LLMClient
from ..llm.prompt_builder import PromptBuilder
from ..llm.response_parser import parse_response, parse_action_target

from .phase_manager import PhaseManager
from .turn_manager import TurnManager
from .win_checker import WinChecker

logger = logging.getLogger(__name__)


class GameEngine:
    def __init__(self, config: dict):
        self.config = config
        self.state = GameState()
        self.phase_manager = PhaseManager()
        self.turn_manager = TurnManager()
        self.win_checker = WinChecker()
        self.prompt_builder = PromptBuilder()

        llm_cfg = config["llm"]
        self.llm = LLMClient(
            api_key=llm_cfg["api_key"].replace("${DEEPSEEK_API_KEY}", "").strip(),
            base_url=llm_cfg["base_url"],
            model=llm_cfg["model"],
            timeout=llm_cfg.get("timeout", 60),
        )
        self.temp = llm_cfg.get("temperature", {})

        human_seat_cfg = config.get("human_player", {}).get("seat_number", 1)
        if human_seat_cfg == 0:
            self.human_seat = random.randint(1, config["game"]["total_players"])
        else:
            self.human_seat = human_seat_cfg
        self.personality_pool = config.get("personalities", {}).get("pool", [])

        self.cli = None  # 由 main.py 注入
        self._pending_deaths: list[tuple[int, DeathCause]] = []
        self._last_night_killed: Optional[int] = None

    # ------------------------------------------------------------------
    # 初始化
    # ------------------------------------------------------------------

    def setup_game(self):
        """分配角色，创建玩家对象。"""
        game_cfg = self.config["game"]
        total = game_cfg["total_players"]

        # 1. 创建角色池
        role_pool = self._build_role_pool(game_cfg["roles"])

        # 2. 随机洗牌角色
        random.shuffle(role_pool)
        role_assignments = role_pool[:total]

        # 3. 为每个座位创建玩家
        players = []
        for seat in range(1, total + 1):
            is_human = (seat == self.human_seat)
            role = role_assignments[seat - 1]
            personality = self._assign_personality()

            knowledge = PlayerKnowledge(
                own_role=role,
                own_faction=role.faction,
            )

            # 初始化角色专属知识
            if isinstance(role, Witch):
                knowledge.antidote_available = True
                knowledge.poison_available = True
            if isinstance(role, Hunter):
                knowledge.can_shoot = True

            player = PlayerState(
                player_id=seat,
                seat_number=seat,
                name=f"Player {seat}",
                role=role,
                is_alive=True,
                is_human=is_human,
                personality=personality,
                knowledge=knowledge,
            )
            players.append(player)

        # 4. 设置狼人同伴
        werewolf_ids = set(
            p.player_id for p in players
            if isinstance(p.role, Werewolf)
        )
        for p in players:
            if isinstance(p.role, Werewolf):
                p.knowledge.werewolf_teammates = werewolf_ids - {p.player_id}

        # 5. 初始化 GameState
        self.state = GameState(
            phase=GamePhase.SETUP,
            players=players,
            alive_player_ids=set(p.player_id for p in players),
            human_player_id=self.human_seat,
        )

        logger.debug(f"Game setup complete. Roles: {[(p.seat_number, p.role.display_name) for p in players]}")

    def _build_role_pool(self, roles_cfg: dict) -> list:
        pool = []
        for _ in range(roles_cfg["werewolf"]):
            pool.append(Werewolf())
        for _ in range(roles_cfg["seer"]):
            pool.append(Seer())
        for _ in range(roles_cfg["witch"]):
            pool.append(Witch())
        for _ in range(roles_cfg["hunter"]):
            pool.append(Hunter())
        for _ in range(roles_cfg["guard"]):
            pool.append(Guard())
        for _ in range(roles_cfg["villager"]):
            pool.append(Villager())
        return pool

    def _assign_personality(self) -> PersonalityProfile:
        if not self.personality_pool:
            return PersonalityProfile(name="普通", description="一般玩家")
        desc = random.choice(self.personality_pool)
        # 取第一句作为性格名
        name = desc.split("，")[0].split("、")[0] if "，" in desc else desc[:6]
        return PersonalityProfile(name=name, description=desc)

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------

    def run(self):
        if not self.cli:
            raise RuntimeError("CLI not set. Call engine.set_cli(cli) before run().")

        self.state.round_number = 0
        self.cli.show_game_start()

        while not self.state.is_game_over:
            self.state.round_number += 1
            self.state.night_actions = NightActions()

            # ===== 黑夜阶段 =====
            self._run_night_phase()

            # ===== 天亮结算 =====
            self._resolve_dawn()

            # ===== 首日：警长竞选 =====
            if self.state.round_number == 1:
                if not self._run_sheriff_election():
                    # 狼人自爆——必须先公布第一夜死亡结果再进黑夜
                    self._announce_deaths()
                    self._handle_last_words(after_night=True)
                    if self.win_checker.check(self.state):
                        self._end_game(self.state.winner)
                        return
                    continue

            # ===== 公布死讯=====
            self._announce_deaths()

            # ===== 检查胜利条件 =====
            winner = self.win_checker.check(self.state)
            if winner:
                self._end_game(winner)
                return

            # ===== 遗言 =====
            self._handle_last_words(after_night=True)

            # ===== 发言环节 =====
            if not self._run_speech_phase():
                continue  # 狼人自爆

            # ===== 投票环节 =====
            if not self._run_vote_phase():
                continue  # 狼人自爆或猎人开枪后游戏结束

            # ===== 放逐遗言 =====
            self._handle_last_words(after_vote=True)

            # ===== 检查胜利条件 =====
            winner = self.win_checker.check(self.state)
            if winner:
                self._end_game(winner)
                return

        self._end_game(self.state.winner)

    # ------------------------------------------------------------------
    # 黑夜阶段
    # ------------------------------------------------------------------

    def _run_night_phase(self):
        self.phase_manager.transition_to(GamePhase.NIGHT)
        self.cli.show_phase_header("黑夜", self.state.round_number)

        # 狼人讨论
        if self.state.get_alive_werewolves():
            self._werewolf_night_discuss()

        # 守卫
        self._run_guard_night()

        # 预言家
        self._run_seer_night()

        # 女巫
        self._run_witch_night()

    # ------------------------------------------------------------------
    # 狼人讨论：两轮发言 → 投票
    # ------------------------------------------------------------------

    def _werewolf_night_discuss(self):
        """狼人夜间讨论：按座位号顺序进行两轮发言讨论，然后投票决定刀谁。"""
        wolves = self.state.get_alive_werewolves()
        if not wolves:
            return

        wolves_sorted = sorted(wolves, key=lambda w: w.seat_number)
        human_is_wolf = any(w.is_human for w in wolves)

        # --- 第一轮讨论 ---
        self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.WEREWOLF_DISCUSS)
        round1_speeches = {}
        round1_transcript_lines = []

        for wolf in wolves_sorted:
            prior = self._format_discussion_prior(round1_speeches, wolves_sorted)

            if wolf.is_human:
                if not self.cli:
                    continue
                speech = self.cli.prompt_werewolf_discuss_speech(
                    round_num=1, prior_speeches=prior,
                    teammates=wolf.knowledge.werewolf_teammates,
                    alive_players=self.state.get_alive_players(),
                )
            else:
                system, user = self.prompt_builder.build_werewolf_discuss_round1(
                    wolf, self.state, self.state.round_number, prior
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
                parsed = parse_response(raw, expect_speech=True, expect_action=False)
                speech = parsed.speech or parsed.reasoning
                if human_is_wolf:
                    self.cli.show_npc_action(f"狼人 {wolf.seat_number}号 讨论发言", speech[:80] + "..." if len(speech) > 80 else speech)

            round1_speeches[wolf.seat_number] = speech
            round1_transcript_lines.append(f"{wolf.seat_number}号: {speech}")
            wolf.knowledge.add_thought(self.state.round_number, "werewolf_discuss_r1", speech)

        round1_transcript = "\n".join(round1_transcript_lines)

        # 只有1只狼：跳过第二轮，直接进入投票
        if len(wolves) == 1:
            self._werewolf_vote_after_discuss(wolves, round1_transcript, "")
            return

        # --- 第二轮讨论 ---
        round2_speeches = {}
        round2_transcript_lines = []

        for wolf in wolves_sorted:
            prior = self._format_discussion_prior(round2_speeches, wolves_sorted)

            if wolf.is_human:
                if not self.cli:
                    continue
                speech = self.cli.prompt_werewolf_discuss_speech(
                    round_num=2, prior_speeches=prior,
                    round1_transcript=round1_transcript,
                    teammates=wolf.knowledge.werewolf_teammates,
                    alive_players=self.state.get_alive_players(),
                )
            else:
                system, user = self.prompt_builder.build_werewolf_discuss_round2(
                    wolf, self.state, self.state.round_number, round1_transcript, prior
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
                parsed = parse_response(raw, expect_speech=True, expect_action=False)
                speech = parsed.speech or parsed.reasoning
                if human_is_wolf:
                    self.cli.show_npc_action(f"狼人 {wolf.seat_number}号 第二轮发言", speech[:80] + "..." if len(speech) > 80 else speech)

            round2_speeches[wolf.seat_number] = speech
            round2_transcript_lines.append(f"{wolf.seat_number}号: {speech}")
            wolf.knowledge.add_thought(self.state.round_number, "werewolf_discuss_r2", speech)

        round2_transcript = "\n".join(round2_transcript_lines)

        # --- 投票 ---
        self._werewolf_vote_after_discuss(wolves, round1_transcript, round2_transcript)

    def _werewolf_vote_after_discuss(self, wolves, round1_transcript: str, round2_transcript: str):
        """讨论结束后，每只狼投票决定刀谁。"""
        self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.WEREWOLF_VOTE)
        round2 = round2_transcript or "（仅一轮讨论）"
        votes = {}

        for wolf in wolves:
            if wolf.is_human:
                if not self.cli:
                    continue
                target = self.cli.prompt_human_werewolf_kill(
                    alive_players=self.state.get_alive_players(),
                    teammates=wolf.knowledge.werewolf_teammates,
                    round1_transcript=round1_transcript,
                    round2_transcript=round2,
                )
            else:
                system, user = self.prompt_builder.build_werewolf_vote(
                    wolf, self.state, round1_transcript, round2
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                _, target = parse_action_target(parsed.action)
                wolf.knowledge.add_thought(
                    self.state.round_number, "werewolf_vote",
                    f"投票刀{target}号。" + parsed.reasoning[:200]
                )

            if target and target in self.state.alive_player_ids and target not in wolf.knowledge.werewolf_teammates:
                votes[target] = votes.get(target, 0) + 1

        if votes:
            max_count = max(votes.values())
            top = [t for t, c in votes.items() if c == max_count]
            if len(top) == 1:
                self.state.night_actions.werewolf_kill = top[0]
            else:
                # 平票：座位号最小的狼决定
                self.state.night_actions.werewolf_kill = top[0]

            # 记录每只狼的刀人行动（结果等天亮结算后更新）
            kill_target = self.state.night_actions.werewolf_kill
            for wolf in wolves:
                wolf.knowledge.self_actions.append(SelfActionRecord(
                    round_number=self.state.round_number,
                    phase="night",
                    action_type="kill",
                    target_id=kill_target,
                    result=f"团队决定刀{kill_target}号（等待天亮结算）"
                ))
                # 存储完整讨论记录，供后续决策（如上警）参考
                wolf.knowledge.last_night_discussion = (
                    f"第一轮讨论:\n{round1_transcript}\n\n"
                    f"第二轮讨论:\n{round2_transcript}" if round2_transcript
                    else f"讨论记录:\n{round1_transcript}"
                )
            self._last_night_kill_targets = [w.player_id for w in wolves]

    @staticmethod
    def _format_discussion_prior(speeches: dict, wolves_sorted: list) -> str:
        """格式化本轮之前的发言，供后续发言的狼参考。"""
        if not speeches:
            return ""
        lines = []
        for wolf in wolves_sorted:
            if wolf.seat_number in speeches:
                lines.append(f"{wolf.seat_number}号: {speeches[wolf.seat_number]}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 守卫夜间
    # ------------------------------------------------------------------

    def _run_guard_night(self):
        guards = [p for p in self.state.get_alive_players()
                  if isinstance(p.role, Guard)]
        if not guards:
            return

        self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.GUARD_PROTECT)
        guard = guards[0]

        if guard.is_human:
            target = self.cli.prompt_human_night_action("守卫", "选择守护目标",
                [p for p in self.state.get_alive_players() if p.player_id != guard.player_id])
        else:
            system, user = self.prompt_builder.build_guard(guard, self.state, self.state.round_number)
            raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
            parsed = parse_response(raw, expect_speech=False, expect_action=True)
            _, target = parse_action_target(parsed.action)
            guard.knowledge.add_thought(self.state.round_number, "guard", parsed.reasoning)

        # 验证行动
        if target and isinstance(guard.role, Guard):
            valid, msg = game_rules.validate_night_action(
                ActionType.PROTECT, guard.player_id, target, self.state
            )
            if valid:
                guard.knowledge.protection_history.append(target)
                guard.knowledge.last_protected = target
                self.state.night_actions.guard_protect = target
                guard.knowledge.self_actions.append(SelfActionRecord(
                    round_number=self.state.round_number,
                    phase="night",
                    action_type="guard",
                    target_id=target,
                    result=f"守护{target}号"
                ))
            else:
                self.cli.show_error(msg)

    # ------------------------------------------------------------------
    # 预言家夜间
    # ------------------------------------------------------------------

    def _run_seer_night(self):
        seers = [p for p in self.state.get_alive_players()
                 if isinstance(p.role, Seer)]
        if not seers:
            return

        self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.SEER_CHECK)
        seer = seers[0]

        if seer.is_human:
            target = self.cli.prompt_human_night_action("预言家", "选择查验目标",
                self.state.get_alive_players())
        else:
            system, user = self.prompt_builder.build_seer(seer, self.state, self.state.round_number)
            raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.3))
            parsed = parse_response(raw, expect_speech=False, expect_action=True)
            _, target = parse_action_target(parsed.action)
            seer.knowledge.add_thought(self.state.round_number, "seer", parsed.reasoning)

        if target and target in self.state.alive_player_ids:
            self.state.night_actions.seer_check = target
            target_player = self.state.get_player(target)
            if target_player:
                alignment = "WEREWOLF" if isinstance(target_player.role, Werewolf) else "NOT_WEREWOLF"
                seer.knowledge.check_results.append(
                    CheckRecord(target_id=target, result=alignment,
                                round_number=self.state.round_number)
                )
                result_text = f"查验{target}号 → 狼人" if alignment == "WEREWOLF" else f"查验{target}号 → 非狼人"
                seer.knowledge.self_actions.append(SelfActionRecord(
                    round_number=self.state.round_number,
                    phase="night",
                    action_type="check",
                    target_id=target,
                    result=result_text
                ))
                # 只有人类玩家是预言家时才显示查验结果
                if seer.is_human:
                    self.cli.show_seer_result(target, alignment)

    # ------------------------------------------------------------------
    # 女巫夜间
    # ------------------------------------------------------------------

    def _run_witch_night(self):
        witches = [p for p in self.state.get_alive_players()
                   if isinstance(p.role, Witch)]
        if not witches:
            return
        witch = witches[0]

        # 只有女巫的药可用时才需要行动
        if not witch.knowledge.antidote_available and not witch.knowledge.poison_available:
            return

        killed = self.state.night_actions.werewolf_kill
        # 如果守卫守中了，狼刀无效（但女巫不知）
        if killed and killed == self.state.night_actions.guard_protect:
            # 守卫守中但女巫不知道，女巫仍被告知被刀者
            pass

        witch.knowledge.who_died_tonight = killed

        # 子阶段1：决定解药
        if witch.knowledge.antidote_available and killed is not None:
            self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.WITCH_ANTIDOTE)

            if witch.is_human:
                use = self.cli.prompt_human_yes_no(
                    f"女巫行动：{killed}号被刀了。是否使用解药？（你不能自救）",
                    default=False
                )
                if use and killed != witch.player_id:
                    self.state.night_actions.witch_antidote = True
                    witch.knowledge.antidote_available = False
                    witch.knowledge.antidote_target = killed
            else:
                system, user = self.prompt_builder.build_witch_antidote(
                    witch, self.state, self.state.round_number
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                action_type, _ = parse_action_target(parsed.action)
                witch.knowledge.add_thought(self.state.round_number, "witch_antidote", parsed.reasoning)

                if action_type == "USE_ANTIDOTE" and killed != witch.player_id:
                    self.state.night_actions.witch_antidote = True
                    witch.knowledge.antidote_available = False
                    witch.knowledge.antidote_target = killed
                    witch.knowledge.self_actions.append(SelfActionRecord(
                        round_number=self.state.round_number,
                        phase="night",
                        action_type="antidote",
                        target_id=killed,
                        result=f"使用解药救了{killed}号"
                    ))

        elif witch.knowledge.antidote_available and killed is None:
            # 平安夜，没有需要救的人
            pass

        # 子阶段2：决定毒药
        if witch.knowledge.poison_available:
            self.phase_manager.transition_to(GamePhase.NIGHT, SubPhase.WITCH_POISON)

            if witch.is_human:
                target = self.cli.prompt_human_night_action("女巫", "选择毒杀目标（或跳过）",
                    [p for p in self.state.get_alive_players() if p.player_id != witch.player_id],
                    allow_skip=True
                )
                if target and target in self.state.alive_player_ids:
                    self.state.night_actions.witch_poison = target
                    witch.knowledge.poison_available = False
                    witch.knowledge.poison_target = target
            else:
                system, user = self.prompt_builder.build_witch_poison(
                    witch, self.state, self.state.round_number
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                action_type, target = parse_action_target(parsed.action)
                witch.knowledge.add_thought(self.state.round_number, "witch_poison", parsed.reasoning)

                if action_type == "POISON" and target and target in self.state.alive_player_ids:
                    self.state.night_actions.witch_poison = target
                    witch.knowledge.poison_available = False
                    witch.knowledge.poison_target = target
                    witch.knowledge.self_actions.append(SelfActionRecord(
                        round_number=self.state.round_number,
                        phase="night",
                        action_type="poison",
                        target_id=target,
                        result=f"使用毒药毒了{target}号"
                    ))

    # ------------------------------------------------------------------
    # 天亮结算
    # ------------------------------------------------------------------

    def _resolve_dawn(self):
        self.phase_manager.transition_to(GamePhase.DAWN)
        deaths = game_rules.resolve_night(self.state)
        self._pending_deaths = deaths

    # ------------------------------------------------------------------
    # 死讯公布
    # ------------------------------------------------------------------

    def _announce_deaths(self):
        if not self._pending_deaths:
            self.cli.show_god_narration("天亮了，昨晚是平安夜，没有人死亡。")
            self._record_night_result(is_peaceful=True)
            return

        for pid, cause in self._pending_deaths:
            self.state.announce_death(pid, cause)
            # 不公开死因——玩家只应看到"X号死亡"
            self.cli.show_death_announcement(pid, "死亡")

            # 猎人夜间死亡触发开枪（除被毒外）
            player = self.state.get_player(pid)
            if player and isinstance(player.role, Hunter):
                if cause not in (DeathCause.POISON,):
                    player.knowledge.can_shoot = True
                    self._trigger_hunter_shot(player, death_desc, is_public=True)

        self._record_night_result(is_peaceful=False)
        self._pending_deaths = []

    def _record_night_result(self, is_peaceful: bool):
        """记录夜晚结算结果：NightRecord + 更新狼人的刀人行动结果。"""
        round_num = self.state.round_number
        pending = list(self._pending_deaths)  # 拷贝

        # 1. 记录 NightRecord
        self.state.night_history.append(NightRecord(
            round_number=round_num,
            deaths=list(pending),
            is_peaceful=is_peaceful,
        ))

        # 2. 更新狼人的刀人行动结果
        kill_target = self.state.night_actions.werewolf_kill
        if kill_target and hasattr(self, '_last_night_kill_targets'):
            killed_ids = set(pid for pid, _ in pending)
            if kill_target in killed_ids:
                result = f"刀了{kill_target}号 → 成功击杀"
            else:
                result = f"刀了{kill_target}号 → 平安夜（被女巫救或守卫守中）"
            for wolf_id in self._last_night_kill_targets:
                wolf = self.state.get_player(wolf_id)
                if wolf and wolf.knowledge.self_actions:
                    last = wolf.knowledge.self_actions[-1]
                    if last.action_type == "kill":
                        last.result = result
            del self._last_night_kill_targets

    # ------------------------------------------------------------------
    # 警长竞选
    # ------------------------------------------------------------------

    def _run_sheriff_election(self) -> bool:
        """返回 False 表示狼人自爆导致需要重新进入黑夜。"""
        self.cli.show_phase_header("警长竞选", self.state.round_number)

        # 1. 所有玩家决定是否上警
        self._sheriff_declare_candidates()

        candidates = [p for p in self.state.get_alive_players()
                      if p.is_sheriff_candidate]
        if not candidates:
            self.cli.show_god_narration("无人竞选警长，本局没有警长。")
            return True

        # 2. 警上发言
        explode = self._sheriff_speeches(candidates)
        if explode:
            return False  # 狼人自爆

        # 3. 退水
        self._sheriff_withdraw()

        candidates = [p for p in self.state.get_alive_players()
                      if p.is_sheriff_candidate]
        if not candidates:
            self.cli.show_god_narration("所有候选人均已退水，本局没有警长。")
            return True

        if len(candidates) == 1:
            self.state.sheriff_id = candidates[0].player_id
            self.cli.show_god_narration(f"{candidates[0].seat_number}号玩家当选警长！")
            return True

        # 4. 警下投票
        self._sheriff_vote(candidates)

        return True

    def _sheriff_declare_candidates(self):
        self.phase_manager.transition_to(GamePhase.SHERIFF_ELECTION,
                                         SubPhase.SHERIFF_CANDIDATE_DECLARE)

        human_has_decided = False
        pending_shows = []  # 缓存(seat, action)元组，人类决定后再显示

        for player in self.state.get_alive_players():
            if player.is_human:
                want = self.cli.prompt_human_yes_no("是否参加警长竞选？", default=False)
                if want:
                    player.is_sheriff_candidate = True
                    player.was_never_candidate = False
                human_has_decided = True
                # 人类决定后，显示之前缓存的所有AI结果
                for seat, action in pending_shows:
                    self.cli.show_npc_action(f"{seat}号", action)
                pending_shows.clear()
            else:
                system, user = self.prompt_builder.build_sheriff_declare(player, self.state)
                raw = self.llm.call(system, user, temperature=0.5)
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                player.knowledge.add_thought(self.state.round_number, "sheriff_declare", parsed.reasoning)

                if "RUN" in parsed.action.upper():
                    player.is_sheriff_candidate = True
                    player.was_never_candidate = False
                    action = "上警竞选"
                else:
                    action = "留在警下"

                player.knowledge.self_actions.append(SelfActionRecord(
                    round_number=self.state.round_number,
                    phase="day",
                    action_type="declare",
                    target_id=None,
                    result=action
                ))

                if human_has_decided:
                    self.cli.show_npc_action(f"{player.seat_number}号", action)
                else:
                    pending_shows.append((player.seat_number, action))

    def _sheriff_speeches(self, candidates: list[PlayerState]) -> bool:
        """返回 True 表示有狼人自爆。"""
        self.phase_manager.transition_to(GamePhase.SHERIFF_ELECTION,
                                         SubPhase.SHERIFF_CANDIDATE_SPEECH)
        order = self.turn_manager.get_sheriff_candidate_order(self.state)

        for pid in order:
            player = self.state.get_player(pid)
            if not player:
                continue

            # 狼人自爆检查
            if isinstance(player.role, Werewolf) and not player.is_human:
                if self._check_self_explode(player, "警长竞选发言中"):
                    return True

            if player.is_human:
                speech = self.cli.prompt_human_speech(player.seat_number, "警长竞选")
            else:
                system, user = self.prompt_builder.build_sheriff_speech(player, self.state)
                raw = self.llm.call(system, user, temperature=self.temp.get("speech", 0.8))
                parsed = parse_response(raw, expect_speech=True, expect_action=False)
                speech = parsed.speech or parsed.reasoning
                player.knowledge.add_thought(
                    self.state.round_number, "sheriff_speech", parsed.reasoning
                )

            self.state.add_speech(pid, speech)
            self.cli.show_speech(player.seat_number, speech, is_sheriff_election=True)

        return False

    def _sheriff_withdraw(self):
        self.phase_manager.transition_to(GamePhase.SHERIFF_ELECTION,
                                         SubPhase.SHERIFF_CANDIDATE_WITHDRAW)
        candidates = [p for p in self.state.get_alive_players()
                      if p.is_sheriff_candidate]

        for player in candidates:
            if player.is_human:
                withdraw = self.cli.prompt_human_yes_no("是否退水（放弃竞选）？", default=False)
                if withdraw:
                    player.has_withdrawn = True
                    player.is_sheriff_candidate = False
            else:
                system, user = self.prompt_builder.build_sheriff_withdraw(player, self.state)
                raw = self.llm.call(system, user, temperature=0.5)
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                player.knowledge.add_thought(self.state.round_number, "sheriff_withdraw", parsed.reasoning)

                if "WITHDRAW" in parsed.action.upper():
                    player.has_withdrawn = True
                    player.is_sheriff_candidate = False
                    self.cli.show_npc_action(f"{player.seat_number}号", "退水")
                    player.knowledge.self_actions.append(SelfActionRecord(
                        round_number=self.state.round_number,
                        phase="day",
                        action_type="withdraw",
                        target_id=None,
                        result="退水，放弃竞选警长"
                    ))

    def _sheriff_vote(self, candidates: list[PlayerState]):
        self.phase_manager.transition_to(GamePhase.SHERIFF_ELECTION,
                                         SubPhase.SHERIFF_VOTE)

        candidate_ids = set(p.player_id for p in candidates)
        # 只有从未上警的玩家可以投警长票。退水者不能投票。
        voters = [p for p in self.state.get_alive_players()
                  if p.was_never_candidate]

        self.cli.show_god_narration(
            f"警下玩家开始投票。候选人: {', '.join(str(p.seat_number)+'号' for p in candidates)}"
        )

        # 第一轮投票
        elected = self._collect_votes(voters, candidate_ids)
        if elected is not None:
            self.state.sheriff_id = elected
            elected_p = self.state.get_player(elected)
            self.cli.show_god_narration(f"{elected_p.seat_number if elected_p else elected}号玩家当选警长！")
            return

        # PK：平票的候选人再次发言
        # 简单处理：如果平票，宣布无警长
        self.cli.show_god_narration("警长竞选平票，本局没有警长。")

    # ------------------------------------------------------------------
    # 发言阶段
    # ------------------------------------------------------------------

    def _run_speech_phase(self) -> bool:
        """返回 False 表示狼人自爆。"""
        self.phase_manager.transition_to(GamePhase.DAY_SPEECH, SubPhase.SPEECH)

        # 确定发言方向（如果警长是LLM，由LLM决定）
        direction = None
        if self.state.sheriff_id:
            sheriff = self.state.get_player(self.state.sheriff_id)
            if sheriff and sheriff.is_alive:
                if sheriff.is_human:
                    direction = self.cli.prompt_sheriff_direction()
                else:
                    direction = self._llm_sheriff_direction(sheriff)

        # 构建发言顺序
        speech_order = self.turn_manager.build_speech_order(self.state, direction)
        total_speakers = len(speech_order)
        speech_context = f"共有{total_speakers}人发言。"

        for i, pid in enumerate(speech_order):
            player = self.state.get_player(pid)
            if not player:
                continue

            # 狼人自爆检查
            if isinstance(player.role, Werewolf) and not player.is_human:
                if self._check_self_explode(player, f"发言环节（第{i+1}位发言）"):
                    return False

            if player.is_human:
                speech = self.cli.prompt_human_speech(player.seat_number, "白天发言",
                    f"你是第{i+1}个发言的玩家。", self.state)
            else:
                system, user = self.prompt_builder.build_speech(
                    player, self.state, self.state.round_number,
                    speech_order=i + 1, speech_context=speech_context
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("speech", 0.8))
                parsed = parse_response(raw, expect_speech=True, expect_action=False)
                speech = parsed.speech or parsed.reasoning
                player.knowledge.add_thought(
                    self.state.round_number, "speech", parsed.reasoning
                )

            self.state.add_speech(pid, speech)
            self.cli.show_speech(player.seat_number, speech)

        return True

    def _llm_sheriff_direction(self, sheriff: PlayerState) -> Optional[str]:
        system, user = self.prompt_builder.build_sheriff_direction(sheriff, self.state)
        raw = self.llm.call(system, user, temperature=0.3)
        parsed = parse_response(raw, expect_speech=False, expect_action=True)
        action_type, value = parse_action_target(parsed.action)

        if value and "COUNTER" in str(value).upper():
            return "counterclockwise"
        return "clockwise"

    # ------------------------------------------------------------------
    # 投票阶段
    # ------------------------------------------------------------------

    def _run_vote_phase(self) -> bool:
        """返回 False 表示需要重新进入黑夜。"""
        self.phase_manager.transition_to(GamePhase.DAY_VOTE, SubPhase.VOTING)
        self.cli.show_phase_header("放逐投票", self.state.round_number)

        alive = self.state.get_alive_players()
        voters = [p for p in alive]

        # 第一轮投票
        votes = self._collect_day_votes(voters)
        tally = count_votes(votes, self.state)
        max_target, max_votes = find_max_vote_target(tally)

        # 狼人自爆检查：必须在显示投票结果之前，自爆则吞票
        if max_target:
            target_player = self.state.get_player(max_target)
            if target_player and isinstance(target_player.role, Werewolf):
                if not target_player.is_human:
                    if self._check_self_explode(target_player, "即将被放逐"):
                        return False

        # 显示投票结果（自爆则不显示）
        self.cli.show_vote_results(tally)

        if max_target is None:
            self.cli.show_god_narration("无人被放逐（所有人弃权），直接进入黑夜。")
        elif is_tie(tally):
            # PK
            self.cli.show_god_narration("投票平票，进入PK环节。")
            return self._handle_pk(tally, votes)
        else:
            self._execute_elimination(max_target, DeathCause.VOTE, is_daytime_vote=True)

        return True

    def _handle_pk(self, tally: dict, first_round_votes: list[VoteRecord]) -> bool:
        pk_ids = get_pk_players(tally)
        if not pk_ids:
            return True

        # PK发言
        self.phase_manager.transition_to(GamePhase.DAY_VOTE, SubPhase.TIE_PK_SPEECH)
        pk_order = sorted(pk_ids, key=lambda pid: self.state.get_player(pid).seat_number if self.state.get_player(pid) else pid)

        for pid in pk_order:
            player = self.state.get_player(pid)
            if not player:
                continue

            if isinstance(player.role, Werewolf) and not player.is_human:
                if self._check_self_explode(player, "PK发言中"):
                    return False

            if player.is_human:
                speech = self.cli.prompt_human_speech(player.seat_number, "PK发言")
            else:
                system, user = self.prompt_builder.build_speech(
                    player, self.state, self.state.round_number, 0,
                    speech_context="PK发言环节，请为自己辩护。"
                )
                raw = self.llm.call(system, user, temperature=self.temp.get("speech", 0.8))
                parsed = parse_response(raw, expect_speech=True, expect_action=False)
                speech = parsed.speech or parsed.reasoning
                player.knowledge.add_thought(self.state.round_number, "pk_speech", parsed.reasoning)
                self.cli.show_speech(player.seat_number, speech, is_pk=True)

        # PK投票（PK玩家不能投票，其他人重新投票）
        self.phase_manager.transition_to(GamePhase.DAY_VOTE, SubPhase.TIE_PK_VOTE)
        pk_ids_set = set(pk_ids)
        voters = [p for p in self.state.get_alive_players()
                  if p.player_id not in pk_ids_set]

        # 限投PK玩家
        second_votes = self._collect_day_votes(voters, allowed_targets=pk_ids_set)
        tally2 = count_votes(second_votes, self.state)
        max_target2, _ = find_max_vote_target(tally2)

        if max_target2 is None:
            self.cli.show_god_narration("PK再次平票，当天无人出局，直接进入黑夜。")
        else:
            # 再次平票检查
            valid2 = {k: v for k, v in tally2.items() if k is not None}
            if valid2:
                max_v2 = max(valid2.values())
                top2 = [k for k, v in valid2.items() if v == max_v2]
                if len(top2) > 1:
                    self.cli.show_god_narration("PK再次平票，当天无人出局，直接进入黑夜。")
                    return True

            self._execute_elimination(max_target2, DeathCause.VOTE, is_daytime_vote=True)

        return True

    # ------------------------------------------------------------------
    # 投票收集
    # ------------------------------------------------------------------

    def _collect_votes(
        self, voters: list[PlayerState], candidate_ids: set[int]
    ) -> Optional[int]:
        """收集投票，返回当选者或None（需PK）。"""
        votes = self._collect_day_votes(voters, allowed_targets=candidate_ids)
        tally = count_votes(votes, self.state)
        max_target, _ = find_max_vote_target(tally)

        if max_target is None or is_tie(tally):
            return None
        return max_target

    def _collect_day_votes(
        self, voters: list[PlayerState], allowed_targets: set[int] = None
    ) -> list[VoteRecord]:
        records = []

        for voter in voters:
            if voter.is_human:
                target = self.cli.prompt_human_vote(
                    voter.seat_number,
                    self.state.get_alive_players(),
                    allowed_targets
                )
            else:
                system, user = self.prompt_builder.build_vote(voter, self.state)
                raw = self.llm.call(system, user, temperature=self.temp.get("vote", 0.3))
                parsed = parse_response(raw, expect_speech=False, expect_action=True)
                action_type, target = parse_action_target(parsed.action)

                if action_type == "ABSTAIN":
                    target = None

                voter.knowledge.add_thought(
                    self.state.round_number, "vote",
                    f"投票{'弃权' if target is None else str(target)+'号'}。{parsed.reasoning[:200]}"
                )
                vote_result = f"投票弃权" if target is None else f"投票给{target}号"
                voter.knowledge.self_actions.append(SelfActionRecord(
                    round_number=self.state.round_number,
                    phase="day",
                    action_type="vote",
                    target_id=target,
                    result=vote_result
                ))
                self.cli.show_npc_action(f"{voter.seat_number}号投票", f"{target}号" if target else "弃权")

            # 验证目标是否在允许列表中
            if allowed_targets and target not in allowed_targets:
                target = None

            records.append(VoteRecord(
                voter_id=voter.player_id,
                target_id=target,
                round_number=self.state.round_number,
                weight=1.0,
                phase="vote",
            ))

        self.state.vote_history.extend(records)
        return records

    # ------------------------------------------------------------------
    # 放逐执行
    # ------------------------------------------------------------------

    def _execute_elimination(self, target_id: int, cause: DeathCause,
                              is_daytime_vote: bool = False):
        player = self.state.get_player(target_id)
        if not player:
            return

        self.state.announce_death(target_id, cause)
        self.cli.show_god_narration(f"{player.seat_number}号玩家被放逐出局。")

        # 猎人开枪
        if isinstance(player.role, Hunter):
            if player.knowledge.can_shoot:
                death_cause_str = "被放逐"
                self._trigger_hunter_shot(player, death_cause_str, is_daytime_vote)

    # ------------------------------------------------------------------
    # 猎人开枪
    # ------------------------------------------------------------------

    def _trigger_hunter_shot(self, hunter: PlayerState, cause_str: str,
                              is_public: bool = True):
        self.cli.show_god_narration(f"猎人{hunter.seat_number}号发动技能，可以开枪带走一名玩家！")

        if hunter.is_human:
            target = self.cli.prompt_human_hunter_shoot(self.state.get_alive_players())
            if target:
                self._process_hunter_shot(hunter, target)
        else:
            system, user = self.prompt_builder.build_hunter_shoot(hunter, self.state, cause_str)
            raw = self.llm.call(system, user, temperature=self.temp.get("night_action", 0.5))
            parsed = parse_response(raw, expect_speech=False, expect_action=True)
            action_type, target = parse_action_target(parsed.action)

            if target and target in self.state.alive_player_ids:
                hunter.knowledge.add_thought(self.state.round_number, "hunter_shoot", parsed.reasoning)
                self._process_hunter_shot(hunter, target)

    def _process_hunter_shot(self, hunter: PlayerState, target_id: int):
        valid, msg = game_rules.validate_night_action(
            ActionType.SHOOT, hunter.player_id, target_id, self.state
        )
        if not valid:
            self.cli.show_error(msg)
            return

        target_player = self.state.get_player(target_id)
        if target_player:
            self.state.announce_death(target_id, DeathCause.WEREWOLF_KILL)  # 视为类似狼刀
            self.cli.show_god_narration(f"猎人开枪带走了{target_player.seat_number}号玩家！")
            hunter.knowledge.self_actions.append(SelfActionRecord(
                round_number=self.state.round_number,
                phase="day",
                action_type="shoot",
                target_id=target_id,
                result=f"开枪带走了{target_id}号"
            ))

    # ------------------------------------------------------------------
    # 狼人自爆检查
    # ------------------------------------------------------------------

    def _check_self_explode(self, wolf: PlayerState, context: str) -> bool:
        """
        询问LLM狼人是否要自爆。返回True表示自爆了。
        自动控制概率：大多数时候不自爆。
        """
        system, user = self.prompt_builder.build_self_explode_check(wolf, self.state, context)
        raw = self.llm.call(system, user, temperature=0.3)
        parsed = parse_response(raw, expect_speech=False, expect_action=True)
        action_type, _ = parse_action_target(parsed.action)

        if action_type == "SELF_EXPLODE":
            wolf.knowledge.add_thought(self.state.round_number, "self_explode", parsed.reasoning)
            wolf.knowledge.self_actions.append(SelfActionRecord(
                round_number=self.state.round_number,
                phase="day",
                action_type="self_explode",
                target_id=None,
                result="自爆，直接进入黑夜"
            ))
            self.state.announce_death(wolf.player_id, DeathCause.SELF_EXPLODE)
            self.state.add_speech(0, f"【系统公告】{wolf.seat_number}号狼人自爆！直接进入黑夜。")
            self.cli.show_god_narration(f"狼人{wolf.seat_number}号自爆！直接进入黑夜。")
            return True
        return False

    # ------------------------------------------------------------------
    # 遗言
    # ------------------------------------------------------------------

    def _handle_last_words(self, after_night: bool = False, after_vote: bool = False):
        from ..game.rules import DeathCause
        rules_cfg = self.config.get("game", {}).get("rules", {})

        if after_night:
            # 首夜死亡有遗言，后续夜晚死亡无遗言
            if self.state.round_number == 1 and rules_cfg.get("dead_last_words", {}).get("first_night_death", True):
                for pid, cause in list(self.state.dead_player_ids.items()):
                    # 检查是否是刚刚死亡的
                    if cause != DeathCause.VOTE:
                        self._do_last_words(pid, cause)

        if after_vote:
            if rules_cfg.get("dead_last_words", {}).get("daytime_eliminated", True):
                for pid, cause in list(self.state.dead_player_ids.items()):
                    if cause == DeathCause.VOTE:
                        # 找到最后被放逐的玩家
                        self._do_last_words(pid, cause)

    def _do_last_words(self, player_id: int, cause: DeathCause):
        player = self.state.get_player(player_id)
        if not player:
            return

        cause_str = {
            DeathCause.WEREWOLF_KILL: "夜间死亡",
            DeathCause.SELF_EXPLODE: "自爆",
            DeathCause.POISON: "夜间死亡",
            DeathCause.GUARD_WITCH_CONFLICT: "夜间死亡",
            DeathCause.VOTE: "被放逐",
        }.get(cause, "死亡")

        # 终端不泄露死因（自爆和放逐是公开事件）
        public_cause = "自爆" if cause == DeathCause.SELF_EXPLODE else (
            "被放逐" if cause == DeathCause.VOTE else "死亡"
        )
        self.cli.show_god_narration(f"{player.seat_number}号玩家{public_cause}，发表遗言。")

        if player.is_human:
            speech = self.cli.prompt_human_last_words(player.seat_number)
        else:
            # 神职遗言专属提醒
            role_hint = ""
            if isinstance(player.role, Witch):
                role_hint = "你是女巫，请在遗言中清楚说明：你救了谁（银水）、毒了谁（毒口）。如果还没用药也要说明。"
            elif isinstance(player.role, Seer):
                role_hint = "你是预言家，请在遗言中清楚说明你所有的查验记录和结果。"
            elif isinstance(player.role, Guard):
                role_hint = "你是守卫，请在遗言中说明你每晚守护了谁，帮好人分析狼人的刀法。"
            elif isinstance(player.role, Hunter):
                role_hint = "你是猎人，请在遗言中说明你的判断和怀疑对象，如果还没开枪请留下开枪方向。"

            context = f"你{cause_str}，这是你的遗言。可以报出你的真实身份。{role_hint}"
            system, user = self.prompt_builder.build_speech(
                player, self.state, self.state.round_number, 0,
                speech_context=context
            )
            raw = self.llm.call(system, user, temperature=self.temp.get("speech", 0.8))
            parsed = parse_response(raw, expect_speech=True, expect_action=False)
            speech = parsed.speech or parsed.reasoning
            player.knowledge.add_thought(self.state.round_number, "last_words", parsed.reasoning)

        self.state.add_speech(player_id, f"[遗言] {speech}")
        self.cli.show_speech(player.seat_number, speech, is_last_words=True)

    # ------------------------------------------------------------------
    # 游戏结束
    # ------------------------------------------------------------------

    def _end_game(self, winner: Optional[Faction]):
        self.state.is_game_over = True
        self.state.winner = winner
        winner_str = "狼人阵营" if winner == Faction.WEREWOLF else "好人阵营" if winner == Faction.VILLAGER else "未知"
        self.cli.show_game_over(winner_str, self.state.players)

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------

    def set_cli(self, cli):
        self.cli = cli

    def _format_alive_seats(self) -> str:
        seats = sorted(p.seat_number for p in self.state.get_alive_players())
        return ", ".join(f"{s}号" for s in seats)
