#!/usr/bin/env python3
"""
main.py - 车路云一体化交通仿真平台主入口

职责：
- 解析命令行参数
- 加载仿真配置
- 启动 SUMO 仿真控制器
- 启动 FastAPI 云端服务 (app.py)
- 根据模式协调「仿真 / 云端 / 二者同时」

说明：
- 具体的 HTTP / WebSocket / 前端页面逻辑在 app.py 和 cloud.websocket 模块中实现
- 具体的仿真逻辑在 core.simulation_controller.SUMOSimulationController 中实现
"""

import argparse
import logging
import sys
import time
import threading
import webbrowser
from pathlib import Path
from typing import Optional, Dict, Any

import yaml

from core.simulation_controller import SUMOSimulationController

# -------------------------------------
# 路径与日志
# -------------------------------------
BASE_DIR = Path(__file__).resolve().parent           # .../traffic_edge_cloud_platform/src
PROJECT_ROOT = BASE_DIR.parent                       # .../traffic_edge_cloud_platform


def setup_logging(level: int = logging.INFO) -> None:
    """配置基础日志输出到控制台和文件。"""
    logs_dir = PROJECT_ROOT / "logs"
    logs_dir.mkdir(exist_ok=True)

    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(str(logs_dir / "simulation.log"), encoding="utf-8"),
        ],
    )


# -------------------------------------
# 配置加载
# -------------------------------------
DEFAULT_SIMULATION_CONFIG: Dict[str, Any] = {
    "sumo_config_path": "simulation/simulation_config.sumocfg",
    "simulation_duration": 300,
    "step_length": 1.0,
    "gui_mode": True,
    "send_interval": 1.0,
    "send_mode": "both",
    "source": "sumo_simulator",
    "output_dir": "output/simulation",
    "save_detailed_data": True,
}


def _resolve_config_path(config_path: str) -> Path:
    """将配置路径解析为绝对路径。

    优先：项目根目录下的路径 (PROJECT_ROOT / config_path)
    其次：当前 src 目录下的路径 (BASE_DIR / config_path)
    最后：将传入路径视为绝对路径。
    """
    path = Path(config_path)
    if not path.is_absolute():
        candidate = PROJECT_ROOT / path
        if candidate.exists():
            return candidate
        candidate = BASE_DIR / path
        if candidate.exists():
            return candidate
    return path.resolve()


def load_config(config_path: str) -> Dict[str, Any]:
    """加载 YAML 配置文件，加载失败时使用默认配置。"""
    logger = logging.getLogger(__name__)
    cfg_file = _resolve_config_path(config_path)

    if not cfg_file.exists():
        logger.warning("配置文件不存在: %s，使用内置默认配置", cfg_file)
        return dict(DEFAULT_SIMULATION_CONFIG)

    try:
        with cfg_file.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        # 默认配置作为基底，文件中的配置进行覆盖
        merged = dict(DEFAULT_SIMULATION_CONFIG)
        merged.update(data)
        logger.info("已加载配置文件: %s", cfg_file)
        return merged
    except Exception as exc:  # noqa: BLE001
        logger.error("加载配置文件失败 %s: %s", cfg_file, exc)
        return dict(DEFAULT_SIMULATION_CONFIG)


# -------------------------------------
# 仿真相关
# -------------------------------------

def run_simulation(config: Dict[str, Any]) -> Optional[SUMOSimulationController]:
    """创建并启动 SUMO 仿真控制器。"""
    logger = logging.getLogger(__name__)

    print("\n" + "=" * 60)
    print("🚗 启动 SUMO 仿真 (simulation 模式)")
    print("=" * 60)
    print(f"仿真配置文件: {config.get('sumo_config_path', '未设置')}")
    print(f"仿真时长: {config.get('simulation_duration', 300)} 秒")
    print(f"仿真步长: {config.get('step_length', 1.0)} 秒")
    print(f"GUI 模式: {'启用' if config.get('gui_mode', True) else '禁用'}")
    print(f"数据发送模式: {config.get('send_mode', 'both')}")
    print("-" * 60)

    try:
        controller = SUMOSimulationController(config)
    except Exception as exc:  # noqa: BLE001
        logger.error("创建仿真控制器失败: %s", exc)
        return None

    if not controller.initialize():
        logger.error("仿真控制器初始化失败")
        return None

    if not controller.start():
        logger.error("启动仿真失败")
        return None

    print("✅ 仿真运行中... (按 Ctrl+C 停止)")
    return controller


def run_simulation_loop(controller: SUMOSimulationController) -> None:
    """运行仿真主循环，直到结束或被中断。支持暂停/恢复。"""
    logger = logging.getLogger(__name__)
    try:
        while True:
            if controller.is_running:
                # 仿真运行中，执行一步
                if not controller.run_step():
                    # 仿真结束
                    break
                # 小睡眠避免 CPU 打满
                time.sleep(0.001)
            else:
                # 仿真暂停中，等待恢复
                time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n收到中断信号，正在停止仿真...")
    except Exception as exc:  # noqa: BLE001
        logger.error("仿真运行错误: %s", exc)


# -------------------------------------
# 云端服务 (FastAPI + WebSocket)
# -------------------------------------

def run_uvicorn_server(port: int = 8000, controller: Optional[SUMOSimulationController] = None) -> threading.Thread:
    """在后台线程中启动 FastAPI 应用 (src/app.py)。
    
    Args:
        port: API服务端口
        controller: SUMO仿真控制器实例，用于注入到app.state
    """
    # 在主线程中导入app，确保使用同一个实例
    from app import app
    
    # 在启动服务器之前注入控制器
    if controller:
        app.state.simulation_controller = controller
        logger = logging.getLogger(__name__)
        logger.info(f"✅ simulation_controller已注入到app.state, is_running={controller.is_running}")
    else:
        logger = logging.getLogger(__name__)
        logger.warning("⚠️ controller为None，未注入仿真控制器")

    def _run() -> None:
        import uvicorn  # 延迟导入，避免无关模式下的依赖
        
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=port,
            log_level="info",
            access_log=False,
        )

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    # 等待服务启动一小会儿，方便后续打开浏览器
    time.sleep(3)
    return thread


def open_browser(url: str, delay: int = 2) -> threading.Thread:
    """延时在浏览器中打开指定 URL。"""

    def _open() -> None:
        time.sleep(delay)
        try:
            webbrowser.open(url)
            print(f"✅ 已在浏览器中打开: {url}")
        except Exception as exc:  # noqa: BLE001
            print(f"⚠️ 无法自动打开浏览器: {exc}")

    t = threading.Thread(target=_open, daemon=True)
    t.start()
    return t


# -------------------------------------
# 命令行参数 & 主流程
# -------------------------------------

def parse_arguments() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="车路云一体化交通仿真平台",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""示例:
  python -m src.main                     # 默认启动仿真
  python -m src.main --mode cloud        # 启动云端 API 和前端
  python main.py --mode all --open-browser          # 同时启动仿真和云端服务
  python -m src.main --mode simulation   # 只启动仿真
  python -m src.main --config config/simulation_config.yaml  # 指定配置文件
        """,
    )

    parser.add_argument(
        "--mode",
        choices=["simulation", "cloud", "all"],
        default="simulation",
        help="启动模式: simulation(仿真), cloud(云端), all(全部)",
    )
    parser.add_argument(
        "--config",
        default="config/simulation_config.yaml",
        help="仿真配置文件路径 (相对项目根目录)",
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="启动后自动打开浏览器访问云端页面",
    )
    parser.add_argument(
        "--api-port",
        type=int,
        default=8001,
        help="云端 API 服务端口",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="禁用 SUMO GUI 模式",
    )

    return parser.parse_args()


def main() -> int:
    """主入口函数，根据命令行参数协调仿真与云端服务。"""
    args = parse_arguments()
    setup_logging()
    logger = logging.getLogger(__name__)

    print("=" * 60)
    print("🚀 车路云一体化交通仿真平台")
    print("=" * 60)
    print(f"启动模式: {args.mode}")
    print(f"配置文件: {args.config}")
    print("=" * 60)

    # 加载仿真配置
    config = load_config(args.config)
    if args.no_gui:
        config["gui_mode"] = False

    simulation_controller: Optional[SUMOSimulationController] = None
    api_thread: Optional[threading.Thread] = None

    try:
        if args.mode == "simulation":
            # 仅运行 SUMO 仿真
            simulation_controller = run_simulation(config)
            if not simulation_controller:
                return 1
            run_simulation_loop(simulation_controller)

        elif args.mode == "cloud":
            # 仅运行云端 FastAPI / WebSocket / 前端
            print("\n" + "=" * 60)
            print("☁️  启动云端 API / WebSocket / 前端服务")
            print("=" * 60)

            api_thread = run_uvicorn_server(args.api_port)

            print("✅ FastAPI 服务器已启动")
            print(f"📡 WebSocket 端点: ws://localhost:{args.api_port}/ws")
            print(f"🌐 前端页面: http://localhost:{args.api_port}")
            print(f"📚 API 文档: http://localhost:{args.api_port}/docs")

            if args.open_browser:
                open_browser(f"http://localhost:{args.api_port}")

            print("\n" + "=" * 60)
            print("☁️  云端服务运行中... (按 Ctrl+C 停止)")
            print("=" * 60)
            while True:
                time.sleep(1)

        elif args.mode == "all":
            # 同时运行云端服务 + 仿真
            print("\n" + "=" * 60)
            print("🚗☁️  同时启动仿真和云端服务")
            print("=" * 60)

            # 先创建仿真控制器
            simulation_controller = run_simulation(config)
            
            # 启动API服务并注入controller
            api_thread = run_uvicorn_server(args.api_port, controller=simulation_controller)

            print("✅ FastAPI 服务器已启动")
            print(f"📡 WebSocket 端点: ws://localhost:{args.api_port}/ws")
            print(f"🌐 前端页面: http://localhost:{args.api_port}")
            print(f"📚 API 文档: http://localhost:{args.api_port}/docs")

            if args.open_browser:
                open_browser(f"http://localhost:{args.api_port}")

            if simulation_controller:
                run_simulation_loop(simulation_controller)
            else:
                print("⚠️ 仿真启动失败，仅继续运行云端服务")
                print("\n" + "=" * 60)
                print("☁️  云端服务运行中... (按 Ctrl+C 停止)")
                print("=" * 60)
                while True:
                    time.sleep(1)

    except KeyboardInterrupt:
        print("\n\n🛑 收到中断信号，正在停止服务...")
    except Exception as exc:  # noqa: BLE001
        logger.error("运行过程中发生错误: %s", exc)
        import traceback

        traceback.print_exc()
    finally:
        if simulation_controller:
            try:
                simulation_controller.stop()
                print("✅ 仿真已停止")
            except Exception:  # noqa: BLE001
                pass

        print("\n" + "=" * 60)
        print("👋 车路云一体化交通仿真平台已停止")
        print("=" * 60)

    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
