#!/usr/bin/env python3
"""
数据库连接和初始化脚本 - 连接到现有数据库并初始化表结构

功能：
1. 测试数据库连接
2. 执行SQL文件初始化表结构
3. 显示数据库统计信息
4. 验证表结构是否正确创建
"""

import sys
import os
from pathlib import Path
import pymysql
import yaml
import logging
import argparse
import re

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def setup_logging(verbose: bool = False):
    """设置日志"""
    log_level = logging.DEBUG if verbose else logging.INFO
    
    # 创建logs目录（如果不存在）
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # 配置日志
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_dir / 'database_init.log', encoding='utf-8')
        ]
    )
    
    return logging.getLogger(__name__)

def load_config(config_file: str):
    """加载配置文件"""
    config_path = Path(config_file)
    
    if not config_path.exists():
        # 尝试在项目根目录下查找
        root_config = project_root / config_file
        if root_config.exists():
            config_path = root_config
        else:
            raise FileNotFoundError(f"配置文件不存在: {config_file}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    logger = logging.getLogger(__name__)
    logger.debug(f"加载配置文件: {config_path}")
    
    return config

def extract_table_name(create_table_sql: str) -> str:
    """从CREATE TABLE语句中提取表名"""
    # 匹配 CREATE TABLE 表名 的模式
    pattern = r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"]?(\w+)[`"]?'
    match = re.search(pattern, create_table_sql, re.IGNORECASE)
    
    if match:
        return match.group(1)
    return None

def execute_sql_file(cursor, sql_path: Path, existing_tables: list, skip_existing: bool = True):
    """执行SQL文件"""
    logger = logging.getLogger(__name__)
    
    try:
        with open(sql_path, 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        # 移除MySQL特定的注释和SET语句
        sql_content = re.sub(r'/\*.*?\*/', '', sql_content, flags=re.DOTALL)
        sql_content = re.sub(r'--.*?\n', '\n', sql_content)
        
        # 分割SQL语句（使用分号作为分隔符）
        sql_statements = []
        current_statement = []
        
        for line in sql_content.split('\n'):
            line = line.strip()
            
            # 跳过空行
            if not line:
                continue
            
            current_statement.append(line)
            
            # 如果行以分号结束，说明一个语句结束
            if line.endswith(';'):
                statement = ' '.join(current_statement)
                sql_statements.append(statement)
                current_statement = []
        
        # 处理最后可能没有分号的语句
        if current_statement:
            statement = ' '.join(current_statement)
            if not statement.endswith(';'):
                statement += ';'
            sql_statements.append(statement)
        
        # 执行所有SQL语句
        executed_count = 0
        error_count = 0
        
        for i, statement in enumerate(sql_statements):
            try:
                # 检查是否是创建表语句
                if statement.upper().startswith('CREATE TABLE'):
                    # 提取表名
                    table_name = extract_table_name(statement)
                    if table_name and skip_existing and table_name in existing_tables:
                        logger.info(f"表 '{table_name}' 已存在，跳过创建")
                        continue
                
                # 检查是否是删除表语句
                elif statement.upper().startswith('DROP TABLE'):
                    if skip_existing:
                        logger.debug(f"跳过DROP TABLE语句: {statement[:50]}...")
                        continue
                
                # 执行SQL语句
                logger.debug(f"执行SQL语句 {i+1}/{len(sql_statements)}")
                cursor.execute(statement)
                executed_count += 1
                
            except Exception as e:
                error_count += 1
                logger.warning(f"执行SQL语句时出错（第{i+1}条）: {e}")
                logger.debug(f"问题语句: {statement[:200]}...")
        
        logger.info(f"SQL文件执行完成: 成功 {executed_count} 条，失败 {error_count} 条")
        return executed_count, error_count
        
    except Exception as e:
        logger.error(f"读取或执行SQL文件失败: {e}")
        return 0, 1

def test_connection(config: dict) -> bool:
    """测试数据库连接"""
    logger = logging.getLogger(__name__)
    primary_config = config.get('primary', {})
    
    host = primary_config.get('host', 'localhost')
    port = primary_config.get('port', 3306)
    user = primary_config.get('user', 'root')
    password = primary_config.get('password', '123456zz')
    database = primary_config.get('database', 'traffic_system')
    
    logger.info(f"测试连接到: {user}@{host}:{port}/{database}")
    
    try:
        # 测试连接（不指定数据库）
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            charset='utf8mb4'
        )
        
        cursor = conn.cursor()
        cursor.execute("SELECT 1 as test_value")
        result = cursor.fetchone()
        
        # 检查数据库是否存在
        cursor.execute("SHOW DATABASES LIKE %s", (database,))
        db_exists = cursor.fetchone() is not None
        
        cursor.close()
        conn.close()
        
        if result and result[0] == 1:
            if db_exists:
                logger.info(f"✅ 数据库连接测试成功，数据库 '{database}' 存在")
                return True
            else:
                logger.error(f"❌ 数据库 '{database}' 不存在")
                logger.info(f"请创建数据库: CREATE DATABASE {database} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;")
                return False
        else:
            logger.error("❌ 数据库连接测试失败: 返回结果异常")
            return False
            
    except pymysql.err.OperationalError as e:
        if e.args[0] == 1045:  # 访问被拒绝
            logger.error(f"❌ 数据库访问被拒绝: {e}")
            logger.info("请检查用户名和密码是否正确")
        elif e.args[0] == 2003:  # 无法连接到服务器
            logger.error(f"❌ 无法连接到MySQL服务器: {e}")
            logger.info("请确保MySQL服务正在运行")
        else:
            logger.error(f"❌ 数据库连接失败: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ 数据库连接测试失败: {e}")
        return False

def show_database_stats(conn, database_name: str):
    """显示数据库统计信息"""
    logger = logging.getLogger(__name__)
    
    try:
        cursor = conn.cursor(pymysql.cursors.DictCursor)
        
        # 获取表数量和记录数
        cursor.execute("""
            SELECT 
                table_name,
                table_rows,
                data_length,
                index_length,
                create_time,
                update_time
            FROM information_schema.tables 
            WHERE table_schema = %s
            ORDER BY table_name
        """, (database_name,))
        
        tables = cursor.fetchall()
        
        logger.info("=" * 60)
        logger.info("数据库统计信息")
        logger.info("=" * 60)
        
        total_rows = 0
        total_size = 0
        
        for table in tables:
            rows = table['table_rows'] or 0
            size = ((table['data_length'] or 0) + (table['index_length'] or 0)) / (1024 * 1024)  # MB
            
            total_rows += rows
            total_size += size
            
            logger.info(f"{table['table_name']:20s} | 行数: {rows:8,d} | 大小: {size:6.2f} MB")
        
        logger.info("-" * 60)
        logger.info(f"总计: {len(tables):2d} 个表 | {total_rows:,d} 行 | {total_size:.2f} MB")
        logger.info("=" * 60)
        
        cursor.close()
        
    except Exception as e:
        logger.warning(f"获取数据库统计信息失败: {e}")

def validate_table_structure(conn, expected_tables: list):
    """验证表结构是否正确创建"""
    logger = logging.getLogger(__name__)
    
    try:
        cursor = conn.cursor()
        
        # 检查所有表是否都存在
        cursor.execute("SHOW TABLES")
        existing_tables = [row[0] for row in cursor.fetchall()]
        
        missing_tables = set(expected_tables) - set(existing_tables)
        extra_tables = set(existing_tables) - set(expected_tables)
        
        if missing_tables:
            logger.error(f"❌ 缺少以下表: {', '.join(missing_tables)}")
            return False
        
        logger.info(f"✅ 所有 {len(expected_tables)} 个表都已创建")
        
        # 检查每个表的结构
        for table in expected_tables:
            try:
                cursor.execute(f"DESCRIBE {table}")
                columns = cursor.fetchall()
                logger.info(f"  表 {table}: {len(columns)} 个字段")
            except Exception as e:
                logger.warning(f"检查表 {table} 结构失败: {e}")
        
        if extra_tables:
            logger.warning(f"⚠️  数据库中有额外表: {', '.join(extra_tables)}")
        
        cursor.close()
        return True
        
    except Exception as e:
        logger.error(f"验证表结构失败: {e}")
        return False

def connect_and_init_database(config: dict, sql_file: str = None, force_recreate: bool = False):
    """
    连接到现有数据库并初始化表结构
    
    Args:
        config: 数据库配置
        sql_file: SQL初始化文件路径
        force_recreate: 是否强制重新创建表
        
    Returns:
        bool: 是否成功
    """
    logger = logging.getLogger(__name__)
    primary_config = config.get('primary', {})
    
    # 提取连接参数
    host = primary_config.get('host', 'localhost')
    port = primary_config.get('port', 3306)
    user = primary_config.get('user', 'root')
    password = primary_config.get('password', '123456zz')
    database = primary_config.get('database', 'traffic_system')
    
    logger.info(f"尝试连接到MySQL数据库: {database} @ {host}:{port}")
    
    try:
        # 连接到指定数据库
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        
        cursor = conn.cursor()
        
        # 检查数据库连接
        cursor.execute("SELECT DATABASE() as db_name, VERSION() as version")
        db_info = cursor.fetchone()
        
        logger.info(f"✅ 成功连接到数据库: {db_info['db_name']}")
        logger.info(f"✅ MySQL版本: {db_info['version']}")
        
        # 检查表是否存在
        cursor.execute("SHOW TABLES")
        existing_tables = [list(row.values())[0] for row in cursor.fetchall()]
        
        logger.info(f"当前数据库中有 {len(existing_tables)} 个表:")
        for table in existing_tables:
            logger.info(f"  - {table}")
        
        # 如果需要强制重新创建，先删除现有表
        if force_recreate and existing_tables:
            logger.warning(f"⚠️  强制重新创建表，将删除 {len(existing_tables)} 个现有表")
            
            # 禁用外键检查
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            
            # 删除所有表
            for table in existing_tables:
                try:
                    cursor.execute(f"DROP TABLE IF EXISTS `{table}`")
                    logger.info(f"  删除表: {table}")
                except Exception as e:
                    logger.error(f"删除表 {table} 失败: {e}")
            
            # 启用外键检查
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
            conn.commit()
            
            # 清空现有表列表
            existing_tables = []
        
        # 如果指定了SQL文件，执行初始化
        if sql_file:
            sql_path = Path(sql_file)
            
            # 尝试查找SQL文件
            if not sql_path.exists():
                # 尝试在项目根目录下查找
                root_sql = project_root / sql_file
                if root_sql.exists():
                    sql_path = root_sql
                else:
                    logger.warning(f"SQL文件不存在: {sql_file}")
                    sql_path = None
            
            if sql_path and sql_path.exists():
                logger.info(f"执行SQL初始化文件: {sql_path}")
                
                skip_existing = not force_recreate
                executed, errors = execute_sql_file(cursor, sql_path, existing_tables, skip_existing)
                
                if errors > 0:
                    logger.warning(f"SQL文件执行过程中出现 {errors} 个错误")
                else:
                    logger.info(f"✅ SQL文件执行成功，执行了 {executed} 条语句")
                
                conn.commit()
            elif sql_file:
                logger.warning(f"❌ SQL文件不存在: {sql_file}")
        
        # 重新检查表结构
        cursor.execute("SHOW TABLES")
        final_tables = [list(row.values())[0] for row in cursor.fetchall()]
        new_tables = set(final_tables) - set(existing_tables)
        
        if new_tables:
            logger.info(f"新增了 {len(new_tables)} 个表:")
            for table in sorted(new_tables):
                logger.info(f"  - {table}")
        
        # 显示数据库统计
        show_database_stats(conn, database)
        
        # 验证关键表是否存在
        expected_tables = ['frames', 'vehicles', 'tls', 'tls_history', 'tls_lane_state']
        validation_success = validate_table_structure(conn, expected_tables)
        
        cursor.close()
        conn.close()
        
        if validation_success:
            logger.info("✅ 数据库连接和初始化完成!")
        else:
            logger.warning("⚠️  数据库初始化完成，但存在警告!")
            
        return validation_success
        
    except pymysql.err.OperationalError as e:
        if e.args[0] == 1049:  # 数据库不存在
            logger.error(f"❌ 数据库 '{database}' 不存在")
            logger.info("请按以下步骤操作:")
            logger.info("1. 使用MySQL命令行或其他工具创建数据库:")
            logger.info(f"   CREATE DATABASE {database} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;")
            logger.info("2. 然后重新运行此脚本")
        elif e.args[0] == 1045:  # 访问被拒绝
            logger.error(f"❌ 数据库访问被拒绝: {e}")
            logger.info("请检查用户名和密码是否正确")
        else:
            logger.error(f"❌ 数据库连接失败: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ 连接数据库时发生错误: {e}")
        return False

def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="数据库连接和初始化脚本 - 连接到现有数据库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python init_database.py                    # 连接并初始化表结构
  python init_database.py --test-only        # 仅测试连接
  python init_database.py --force-recreate   # 强制重新创建所有表
  python init_database.py --sql-file traffic_system1.sql  # 使用自定义SQL文件
        """
    )
    
    parser.add_argument("--config", default="..\\config\\database_config.yaml", 
                       help="配置文件路径 (默认: ..\\config\\database_config.yaml)")
    parser.add_argument("--sql-file", default="traffic_system1.sql",
                       help="SQL初始化文件路径 (默认: traffic_system1.sql)")
    parser.add_argument("--test-only", action="store_true",
                       help="仅测试数据库连接，不执行初始化")
    parser.add_argument("--force-recreate", action="store_true",
                       help="强制重新创建所有表（删除现有表）")
    parser.add_argument("--verbose", "-v", action="store_true",
                       help="显示详细输出")
    parser.add_argument("--quiet", "-q", action="store_true",
                       help="静默模式，只显示错误")
    
    args = parser.parse_args()
    
    # 设置日志级别
    if args.quiet:
        log_level = logging.ERROR
    elif args.verbose:
        log_level = logging.DEBUG
    else:
        log_level = logging.INFO
        
    # 临时设置日志级别，然后重新配置
    logging.getLogger().setLevel(log_level)
    
    # 重新配置日志（确保控制台输出正确级别）
    for handler in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(handler)
    
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    logging.getLogger().addHandler(console_handler)
    
    # 添加文件处理器
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    file_handler = logging.FileHandler(log_dir / 'database_init.log', encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    logging.getLogger().addHandler(file_handler)
    
    logger = logging.getLogger(__name__)
    
    print("=" * 60)
    print("车路云一体化交通仿真平台 - 数据库初始化工具")
    print("=" * 60)
    
    try:
        # 加载配置
        config = load_config(args.config)
        
        if args.test_only:
            # 仅测试连接
            success = test_connection(config)
            return 0 if success else 1
        
        # 连接到数据库并初始化
        sql_file = args.sql_file if not args.test_only else None
        success = connect_and_init_database(config, sql_file, args.force_recreate)
        
        if success:
            print("\n✅ 数据库连接和初始化成功!")
            print("\n下一步操作:")
            print("1. 启动仿真平台: python src/main.py 或运行您的应用程序")
            print("2. 检查数据库状态: SELECT * FROM frames LIMIT 5;")
            print("3. 查看表结构: DESCRIBE frames;")
        else:
            print("\n❌ 数据库连接或初始化失败!")
            print("\n请检查:")
            print("1. MySQL服务是否运行 (sudo systemctl status mysql)")
            print("2. 数据库配置是否正确")
            print(f"   配置文件: {args.config}")
            print("3. 数据库是否已创建")
            db_name = config.get('primary', {}).get('database', 'traffic_system')
            print(f"   命令: CREATE DATABASE {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;")
            print("4. 用户名和密码是否正确")
        
        return 0 if success else 1
        
    except FileNotFoundError as e:
        logger.error(f"配置文件错误: {e}")
        print("\n请创建配置文件: config/database_config.yaml")
        print("或使用 --config 参数指定配置文件路径")
        
        # 创建示例配置文件
        example_config = """
# database_config.yaml 配置文件
# 数据库配置文件 - 连接到现有数据库

primary:
  host: "localhost"           # 数据库主机
  port: 3306                  # 数据库端口
  user: "root"                # 数据库用户名
  password: "123456zz"        # 数据库密码（修改为您的密码）
  database: "traffic_system"  # 现有数据库名
  charset: "utf8mb4"          # 字符集
  pool_size: 10               # 连接池大小
        """
        
        print("\n示例配置文件内容:")
        print(example_config)
        
        return 1
    except Exception as e:
        logger.error(f"连接数据库失败: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())