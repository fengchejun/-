"""
命令行交互界面：人类玩家的所有输入输出。
"""
from typing import Optional, List, Set
from ..state.game_state import GameState
from ..state.player_state import PlayerState
from ..game.actions import Faction
from . import display as disp


class CLI:
    def __init__(self):
        self._waiting_for_enter = True  # 每个NPC发言后等待按回车

    # ------------------------------------------------------------------
    # 人类玩家输入
    # ------------------------------------------------------------------

    def prompt_human_input(self, prompt: str, validator=None) -> str:
        while True:
            try:
                raw = input(f"\n{disp.green('>>> ')}{prompt}\n{disp.green('>>> ')}")
                if validator and not validator(raw):
                    print(disp.red("输入无效，请重新输入。"))
                    continue
                return raw.strip()
            except (EOFError, KeyboardInterrupt):
                print("\n游戏终止。")
                raise SystemExit(0)

    def prompt_human_yes_no(self, question: str, default: bool = False) -> bool:
        default_str = "Y/n" if default else "y/N"
        prompt = f"{question} ({default_str})"
        raw = self.prompt_human_input(prompt)
        if not raw:
            return default
        return raw.lower() in ("y", "yes", "是")

    def prompt_human_speech(
        self, seat: int, context: str = "", extra_info: str = "", state: GameState = None
    ) -> str:
        print(disp.yellow(f"\n现在轮到你（{seat}号）发言了。{context}"))
        if extra_info:
            print(disp.dim(extra_info))
        if state:
            self._show_speech_context(state)

        return self.prompt_human_input("请输入你的发言内容（支持多行，空行结束）:",
            validator=None)  # TODO: 支持多行输入

    def prompt_human_vote(
        self, seat: int, alive_players: list[PlayerState],
        allowed_targets: Set[int] = None
    ) -> Optional[int]:
        print(disp.yellow(f"\n现在轮到你（{seat}号）投票放逐。"))
        print("存活玩家:", ", ".join(
            disp.white_bold(f"{p.seat_number}号") for p in alive_players
        ))
        if allowed_targets:
            print("可选目标:", ", ".join(str(t) + "号" for t in sorted(allowed_targets)))
        print("输入 '0' 弃权")

        def validate(s: str) -> bool:
            s = s.strip()
            if s == "0":
                return True
            try:
                t = int(s)
                if allowed_targets:
                    return t in allowed_targets
                return any(p.seat_number == t for p in alive_players)
            except ValueError:
                return False

        raw = self.prompt_human_input("请投票（输入座位号或0弃权）:", validator=validate)
        target = int(raw.strip())
        return None if target == 0 else target

    def prompt_human_night_action(
        self, role_name: str, description: str,
        valid_targets: list[PlayerState],
        allow_skip: bool = False
    ) -> Optional[int]:
        print(disp.yellow(f"\n夜间行动 - {role_name}: {description}"))
        print("可选目标:", ", ".join(
            disp.white_bold(f"{p.seat_number}号") for p in valid_targets
        ))

        skip_hint = " 或 0 跳过" if allow_skip else ""
        prompt = f"请选择目标（输入座位号{skip_hint}）:"

        def validate(s: str) -> bool:
            s = s.strip()
            if allow_skip and s == "0":
                return True
            try:
                t = int(s)
                return any(p.seat_number == t and p.is_alive for p in valid_targets)
            except ValueError:
                return False

        raw = self.prompt_human_input(prompt, validator=validate)
        target = int(raw.strip())
        return None if target == 0 else target

    def prompt_human_werewolf_kill(
        self, alive_players: list[PlayerState],
        teammates: Set[int],
        round1_transcript: str = "",
        round2_transcript: str = "",
    ) -> Optional[int]:
        print(disp.yellow("\n狼人夜间行动 - 选择今晚要刀的目标。"))
        print("你的狼同伴:", ", ".join(disp.green(f"{s}号") for s in sorted(teammates)))
        print("存活玩家:", ", ".join(f"{p.seat_number}号" for p in alive_players))

        if round1_transcript:
            print(disp.dim(f"\n--- 第一轮讨论 ---"))
            print(disp.dim(round1_transcript))
        if round2_transcript:
            print(disp.dim(f"\n--- 第二轮讨论 ---"))
            print(disp.dim(round2_transcript))

        valid = [p for p in alive_players
                 if p.player_id not in teammates and p.is_alive]

        def validate(s: str) -> bool:
            try:
                t = int(s.strip())
                return t not in teammates and any(p.seat_number == t for p in alive_players)
            except ValueError:
                return False

        raw = self.prompt_human_input("请投票选择刀人目标:", validator=validate)
        return int(raw.strip())

    def prompt_werewolf_discuss_speech(
        self, round_num: int, prior_speeches: str,
        teammates: Set[int], alive_players: list[PlayerState],
        round1_transcript: str = "",
    ) -> str:
        """人类狼人在讨论轮次中的发言。"""
        if round_num == 1:
            print(disp.yellow("\n=== 狼队夜间讨论 第一轮 ==="))
        else:
            print(disp.yellow("\n=== 狼队夜间讨论 第二轮 ==="))

        print("你的狼同伴:", ", ".join(disp.green(f"{s}号") for s in sorted(teammates)))
        print("存活玩家:", ", ".join(f"{p.seat_number}号" for p in alive_players))

        if round_num == 2 and round1_transcript:
            print(disp.dim(f"\n--- 第一轮讨论记录 ---"))
            print(disp.dim(round1_transcript))

        if prior_speeches:
            print(disp.dim(f"\n--- 本轮之前同伴发言 ---"))
            print(disp.dim(prior_speeches))

        print(disp.dim("\n现在轮到你发言，说出你的想法和战术："))
        return self.prompt_human_input("请输入你的发言:")

    def prompt_human_hunter_shoot(self, alive_players: list[PlayerState]) -> Optional[int]:
        print(disp.yellow("\n你（猎人）即将死亡，可以开枪带走一名玩家！"))
        print("存活玩家:", ", ".join(f"{p.seat_number}号" for p in alive_players))

        def validate(s: str) -> bool:
            s = s.strip()
            if s == "0":
                return True
            try:
                t = int(s)
                return any(p.seat_number == t for p in alive_players)
            except ValueError:
                return False

        raw = self.prompt_human_input("选择开枪目标（0=不开枪）:", validator=validate)
        target = int(raw.strip())
        return None if target == 0 else target

    def prompt_human_last_words(self, seat: int) -> str:
        return self.prompt_human_input(f"你即将出局，请输入遗言（{seat}号）:")

    def prompt_sheriff_direction(self) -> Optional[str]:
        print(disp.yellow("\n你是警长，请选择发言方向:"))
        print("  1. 顺时针（从左手边开始）")
        print("  2. 逆时针（从右手边开始）")

        choice = self.prompt_human_input("请选择 (1/2):")
        if choice == "2":
            return "counterclockwise"
        return "clockwise"

    # ------------------------------------------------------------------
    # 显示方法
    # ------------------------------------------------------------------

    def show_game_start(self):
        print(disp.cyan("""
╔══════════════════════════════════════════════════════╗
║         狼人杀 · LLM Edition                        ║
║         配置：预女猎守 | 12人局                      ║
╚══════════════════════════════════════════════════════╝
"""))

    def show_role_reveal(self, player: PlayerState):
        """向人类玩家展示他的角色。"""
        role_color = disp.red if player.knowledge.own_faction == Faction.WEREWOLF else disp.green
        print(disp.box(
            f"座位号: {player.seat_number}号\n"
            f"身份: {role_color(player.role.display_name if player.role else '未知')}\n"
            f"阵营: {role_color('狼人阵营' if player.knowledge.own_faction == Faction.WEREWOLF else '好人阵营')}\n"
            f"能力: {player.role.description if player.role else '无'}\n"
            f"性格: {player.personality.description if player.personality else '普通玩家'}",
            title="你的身份"
        ))

        if player.knowledge.werewolf_teammates:
            mates = ", ".join(f"{s}号" for s in sorted(player.knowledge.werewolf_teammates))
            print(disp.red(f"  你的狼同伴: {mates}"))

    def show_phase_header(self, phase: str, round_num: int):
        print(disp.phase_banner(phase, round_num))

    def show_god_narration(self, text: str):
        print(disp.god_say(text))
        self._wait()

    def show_npc_action(self, actor: str, action: str):
        print(disp.dim(f"  [{actor}] {action}"))

    def show_speech(self, seat: int, speech: str,
                     is_sheriff_election: bool = False,
                     is_pk: bool = False,
                     is_last_words: bool = False):
        context = ""
        if is_sheriff_election:
            context = "警长竞选"
        elif is_pk:
            context = "PK发言"
        elif is_last_words:
            context = "遗言"

        print(disp.player_say(seat, speech, context))
        self._wait()

    def show_seer_result(self, target: int, alignment: str):
        result = "狼人" if alignment == "WEREWOLF" else "非狼人"
        print(disp.blue(f"  [预言家查验] {target}号是 {result}"))
        self._wait()

    def show_death_announcement(self, seat: int, cause: str):
        print(disp.death_notice(seat, cause))
        self._wait()

    def show_vote_results(self, tally: dict):
        print(disp.cyan("\n投票结果:"))
        print(disp.vote_display(tally))

    def show_error(self, msg: str):
        print(disp.red(f"  [错误] {msg}"))

    def show_game_over(self, winner_str: str, players: list[PlayerState]):
        print(disp.phase_banner("游戏结束", 0))
        print(disp.white_bold(f"  {winner_str}获胜！"))

        print(disp.cyan("\n\n===== 身份公布 ====="))
        for p in sorted(players, key=lambda x: x.seat_number):
            role_color = disp.red if (p.role and p.knowledge.own_faction == Faction.WEREWOLF) else disp.green
            alive_str = disp.green("存活") if p.is_alive else disp.red("死亡")
            print(f"  {p.seat_number}号: {role_color(p.role.display_name if p.role else '?')}  [{alive_str}]  {p.personality.name if p.personality else ''}")

        print(disp.cyan("\n感谢游戏！\n"))

    # ------------------------------------------------------------------
    # 辅助
    # ------------------------------------------------------------------

    def _show_speech_context(self, state: GameState):
        """显示发言前的上下文。"""
        alive = sorted(p.seat_number for p in state.get_alive_players())
        print(disp.dim(f"存活玩家: {', '.join(str(s)+'号' for s in alive)}"))

        if state.dead_player_ids:
            dead = sorted(state.dead_player_ids.keys())
            print(disp.dim(f"已死亡: {', '.join(str(s)+'号' for s in dead)}"))

    def _wait(self):
        """在NPC行动之间等待用户确认，实现逐步显示。"""
        if self._waiting_for_enter:
            input(disp.dim("\n按 Enter 继续..."))
