"""
终端格式化输出：彩色文本、分隔线、提示框。
"""
import colorama
from colorama import Fore, Back, Style

colorama.init(autoreset=True)


def cyan(text: str) -> str:
    return f"{Fore.CYAN}{text}{Style.RESET_ALL}"


def green(text: str) -> str:
    return f"{Fore.GREEN}{text}{Style.RESET_ALL}"


def yellow(text: str) -> str:
    return f"{Fore.YELLOW}{text}{Style.RESET_ALL}"


def red(text: str) -> str:
    return f"{Fore.RED}{text}{Style.RESET_ALL}"


def magenta(text: str) -> str:
    return f"{Fore.MAGENTA}{text}{Style.RESET_ALL}"


def white_bold(text: str) -> str:
    return f"{Style.BRIGHT}{Fore.WHITE}{text}{Style.RESET_ALL}"


def blue(text: str) -> str:
    return f"{Fore.BLUE}{text}{Style.RESET_ALL}"


def dim(text: str) -> str:
    return f"{Style.DIM}{text}{Style.RESET_ALL}"


def divider(char: str = "=", width: int = 60) -> str:
    return dim(char * width)


def box(text: str, title: str = "") -> str:
    """将文本放入框中显示。"""
    lines = text.strip().split('\n')
    max_len = max(len(l) for l in lines) if lines else 0
    max_len = max(max_len, len(title)) + 4
    max_len = min(max_len, 80)

    result = []
    if title:
        result.append(dim("┌" + "─" * (max_len - 2) + "┐"))
        result.append(dim("│") + white_bold(f" {title:<{max_len - 3}}") + dim("│"))
        result.append(dim("├" + "─" * (max_len - 2) + "┤"))
    else:
        result.append(dim("┌" + "─" * (max_len - 2) + "┐"))

    for line in lines:
        result.append(dim("│") + f" {line:<{max_len - 3}}" + dim("│"))

    result.append(dim("└" + "─" * (max_len - 2) + "┘"))
    return "\n".join(result)


def god_say(text: str) -> str:
    """上帝播报格式。"""
    return magenta(f" [上帝] {text}")


def player_say(seat: int, text: str, context: str = "") -> str:
    """玩家发言格式。"""
    header = yellow(f" ┌─ {seat}号发言 ")
    if context:
        header += dim(f"({context})")
    header += yellow(" ─────────────────────")
    footer = yellow(" └" + "─" * 60)
    return f"\n{header}\n  {text}\n{footer}"


def wolf_action(seat: int, text: str) -> str:
    """狼人行动格式（仅人类狼人可见）。"""
    return dim(f" [狼人 {seat}号] {text}")


def phase_banner(phase_name: str, round_num: int) -> str:
    """阶段横幅。"""
    text = f" 第 {round_num} 天 · {phase_name} "
    line = "=" * 60
    return f"\n{white_bold(line)}\n{white_bold(text)}\n{white_bold(line)}\n"


def death_notice(seat: int, cause: str) -> str:
    """死亡通知。"""
    return red(f" {seat}号玩家 {cause}")


def vote_display(tally: dict) -> str:
    """投票结果显示。"""
    if not tally:
        return dim("  无人投票")

    results = []
    for target, count in sorted(tally.items(), key=lambda x: x[1], reverse=True):
        target_str = f"{target}号" if target is not None else "弃权"
        pct = f"{count:.1f}票" if isinstance(count, float) else f"{count}票"
        results.append(f"  {target_str}: {pct}")
    return "\n".join(results)
