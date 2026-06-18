"""
狼人杀 LLM 模拟游戏 - 入口
用法: python main.py
设置环境变量 DEEPSEEK_API_KEY 后运行。
"""
import os
import yaml
import logging

from src.engine.game_engine import GameEngine
from src.ui.cli import CLI
from src.ui import display as disp

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    # 替换环境变量
    llm_cfg = config.get("llm", {})
    api_key = llm_cfg.get("api_key", "")
    if "${DEEPSEEK_API_KEY}" in api_key:
        env_key = os.environ.get("DEEPSEEK_API_KEY", "")
        if not env_key:
            print(disp.red("错误: 未设置 DEEPSEEK_API_KEY 环境变量！"))
            print(disp.dim("请在终端中运行: set DEEPSEEK_API_KEY=your_api_key  (Windows CMD)"))
            print(disp.dim("或: $env:DEEPSEEK_API_KEY='your_api_key'  (PowerShell)"))
            raise SystemExit(1)
        config["llm"]["api_key"] = env_key

    return config


def main():
    print(disp.cyan("正在加载配置..."))
    config = load_config()

    print(disp.cyan("正在初始化游戏引擎..."))
    engine = GameEngine(config)

    cli = CLI()
    engine.set_cli(cli)

    print(disp.cyan("正在分配角色..."))
    engine.setup_game()

    # 向人类玩家展示角色信息
    human = engine.state.get_player(engine.human_seat)
    if human:
        cli.show_role_reveal(human)
        cli._wait()

    print(disp.cyan("游戏开始！"))
    engine.run()


if __name__ == "__main__":
    main()
