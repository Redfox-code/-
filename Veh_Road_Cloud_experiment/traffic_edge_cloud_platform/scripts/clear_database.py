#!/usr/bin/env python3
"""
clear_database.py - 清空 traffic_system 数据库中所有表的数据（保留表结构）

用法：
  python clear_database.py                # 使用默认配置 config/database_config.yaml
  python clear_database.py --config path  # 指定其它数据库配置文件

注意：
- 本脚本只执行 TRUNCATE/DELETE，不会 DROP 表，也不会删除数据库本身。
- 会暂时关闭 FOREIGN_KEY_CHECKS，以避免外键约束导致的删除失败。
- 操作具有破坏性，请在确认无重要数据后再运行。
"""

import sys
import os
from pathlib import Path
import argparse
import logging

import pymysql
import yaml

# 保持与 init_database.py 一致的项目根路径处理
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def setup_logging() -> logging.Logger:
    """配置简单的控制台日志。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    return logging.getLogger(__name__)


def load_config(config_file: str) -> dict:
    """加载 YAML 数据库配置文件。"""
    logger = logging.getLogger(__name__)
    config_path = Path(config_file)

    if not config_path.exists():
        # 尝试从项目根目录下加载相对路径
        root_config = PROJECT_ROOT / config_file
        if root_config.exists():
            config_path = root_config
        else:
            raise FileNotFoundError(f"配置文件不存在: {config_file}")

    with config_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    logger.info("使用数据库配置文件: %s", config_path)
    return cfg


def build_connection_params(config: dict) -> dict:
    """从配置中构造 pymysql 连接参数。"""
    primary = config.get("primary", {})
    return {
        "host": primary.get("host", "localhost"),
        "port": primary.get("port", 3306),
        "user": primary.get("user", "root"),
        "password": primary.get("password", "123456zz"),
        "database": primary.get("database", "traffic_system"),
        "charset": primary.get("charset", "utf8mb4"),
    }


def clear_all_tables(conn, database_name: str) -> None:
    """清空指定数据库中所有表的数据（保留表结构）。"""
    logger = logging.getLogger(__name__)
    cursor = conn.cursor()

    logger.info("开始清空数据库 '%s' 中的所有表数据", database_name)

    # 关闭外键检查
    cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")

    # 查询所有表名
    cursor.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
        (database_name,),
    )
    tables = [row[0] for row in cursor.fetchall()]

    if not tables:
        logger.warning("数据库 '%s' 中没有任何表，无需清理", database_name)
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
        cursor.close()
        return

    logger.info("共找到 %d 个表: %s", len(tables), ", ".join(tables))

    # 逐表执行 TRUNCATE
    for table in tables:
        try:
            logger.info("TRUNCATE TABLE %s", table)
            cursor.execute(f"TRUNCATE TABLE `{table}`;")
        except Exception as exc:  # noqa: BLE001
            logger.error("清空表 %s 失败: %s", table, exc)
            # 某个表失败不影响其它表，继续尝试

    # 恢复外键检查
    cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
    conn.commit()
    cursor.close()

    logger.info("所有表数据清空完成")


def main() -> int:
    parser = argparse.ArgumentParser(description="清空 traffic_system 数据库中所有表的数据（保留表结构）")
    parser.add_argument(
        "--config",
        default="config/database_config.yaml",
        help="数据库配置文件路径（默认: config/database_config.yaml）",
    )
    args = parser.parse_args()

    logger = setup_logging()

    try:
        cfg = load_config(args.config)
        params = build_connection_params(cfg)

        logger.info(
            "准备连接数据库: %s@%s:%s/%s",
            params["user"],
            params["host"],
            params["port"],
            params["database"],
        )

        conn = pymysql.connect(**params)

        # 二次确认
        print("=" * 60)
        print(f"警告：即将清空数据库 '{params['database']}' 中所有表的数据（保留表结构）")
        confirm = input("确认继续？请输入 YES （大写）以继续：")
        if confirm.strip() != "YES":
            print("操作已取消")
            conn.close()
            return 0

        clear_all_tables(conn, params["database"])
        conn.close()
        logger.info("数据库清理完成")
        return 0

    except FileNotFoundError as exc:
        logger.error("配置文件错误: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        logger.error("执行过程中发生错误: %s", exc)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
