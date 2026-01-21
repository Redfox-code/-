#!/usr/bin/env python3
"""
检查现有数据库结构并适配
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pymysql
import yaml
import logging

def setup_logging():
    """设置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    return logging.getLogger(__name__)

def check_database_structure():
    """检查数据库结构"""
    logger = setup_logging()
    
    print("=" * 60)
    print("检查现有数据库结构")
    print("=" * 60)
    
    # 数据库配置
    config = {
        'host': 'localhost',
        'port': 3306,
        'user': 'root',
        'password': '123456zz',
        'database': 'traffic_system',
        'charset': 'utf8mb4'
    }
    
    try:
        # 连接数据库
        conn = pymysql.connect(**config)
        cursor = conn.cursor()
        
        print(f"✅ 成功连接到数据库: {config['database']}")
        
        # 1. 检查所有表
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()
        
        print(f"\n数据库中有 {len(tables)} 个表:")
        for table in tables:
            table_name = table[0]
            print(f"  - {table_name}")
            
            # 检查表结构
            cursor.execute(f"DESCRIBE {table_name}")
            columns = cursor.fetchall()
            
            print(f"    列数: {len(columns)}")
            for col in columns:
                col_name, col_type = col[0], col[1]
                print(f"      {col_name}: {col_type}")
        
        print("\n" + "=" * 60)
        print("数据库结构分析")
        print("=" * 60)
        
        # 2. 分析表差异
        required_tables = ['frames', 'vehicles', 'tls', 'tls_history', 'tls_lane_state']
        existing_tables = [t[0] for t in tables]
        
        missing_tables = set(required_tables) - set(existing_tables)
        extra_tables = set(existing_tables) - set(required_tables)
        
        if missing_tables:
            print(f"❌ 缺少表: {', '.join(missing_tables)}")
        else:
            print("✅ 所有必需的表都存在")
        
        if extra_tables:
            print(f"⚠️  额外表: {', '.join(extra_tables)}")
        
        # 3. 检查 frames 表结构
        print("\n检查 frames 表结构:")
        if 'frames' in existing_tables:
            cursor.execute("""
                SELECT column_name, data_type, is_nullable, column_default, column_comment
                FROM information_schema.columns 
                WHERE table_schema = %s AND table_name = 'frames'
                ORDER BY ordinal_position
            """, (config['database'],))
            
            columns_info = cursor.fetchall()
            print(f"frames 表有 {len(columns_info)} 列:")
            
            for col in columns_info:
                name, data_type, nullable, default, comment = col
                print(f"  {name}: {data_type} | 可空: {nullable} | 默认: {default} | 注释: {comment}")
        
        # 4. 检查索引
        print("\n检查索引:")
        for table in required_tables:
            if table in existing_tables:
                cursor.execute(f"SHOW INDEX FROM {table}")
                indexes = cursor.fetchall()
                
                if indexes:
                    print(f"{table} 表索引:")
                    for idx in indexes:
                        idx_name = idx[2]
                        column_name = idx[4]
                        unique = "唯一" if idx[1] == 0 else "非唯一"
                        print(f"  - {idx_name}: {column_name} ({unique})")
        
        # 5. 检查数据
        print("\n检查现有数据:")
        for table in required_tables:
            if table in existing_tables:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                print(f"  {table}: {count} 条记录")
        
        cursor.close()
        conn.close()
        
        print("\n" + "=" * 60)
        print("检查完成")
        print("=" * 60)
        
        return True
        
    except Exception as e:
        logger.error(f"检查数据库失败: {e}")
        return False

def fix_database_structure():
    """修复数据库结构（如果需要）"""
    logger = setup_logging()
    
    print("=" * 60)
    print("修复数据库结构")
    print("=" * 60)
    
    config = {
        'host': 'localhost',
        'port': 3306,
        'user': 'root',
        'password': '123456zz',
        'database': 'traffic_system',
        'charset': 'utf8mb4'
    }
    
    try:
        conn = pymysql.connect(**config)
        cursor = conn.cursor()
        
        # 1. 检查并添加缺失的字段
        print("1. 检查字段...")
        
        # frames 表缺少的字段
        frames_alter_sql = """
        ALTER TABLE frames 
        MODIFY COLUMN raw_json LONGTEXT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci COMMENT '原始JSON数据',
        MODIFY COLUMN recv_ts TIMESTAMP(3) NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '接收时间',
        MODIFY COLUMN is_valid TINYINT(1) NULL DEFAULT 1 COMMENT '是否有效',
        MODIFY COLUMN drop_reason VARCHAR(200) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL DEFAULT NULL COMMENT '丢弃原因';
        """
        
        try:
            cursor.execute(frames_alter_sql)
            print("✅ frames 表字段已更新")
        except Exception as e:
            print(f"⚠️  frames 表字段更新失败: {e}")
        
        # 2. 检查索引
        print("\n2. 检查索引...")
        
        # 确保 frames 表有正确的索引
        try:
            # 检查是否已存在 idx_sim_time 索引
            cursor.execute("""
                SELECT COUNT(*) 
                FROM information_schema.statistics 
                WHERE table_schema = %s 
                AND table_name = 'frames' 
                AND index_name = 'idx_sim_time'
            """, (config['database'],))
            
            if cursor.fetchone()[0] == 0:
                cursor.execute("CREATE INDEX idx_sim_time ON frames(sim_time)")
                print("✅ 创建了 idx_sim_time 索引")
            else:
                print("✅ idx_sim_time 索引已存在")
        except Exception as e:
            print(f"⚠️  索引操作失败: {e}")
        
        # 3. 添加 recv_ts 索引
        try:
            cursor.execute("""
                SELECT COUNT(*) 
                FROM information_schema.statistics 
                WHERE table_schema = %s 
                AND table_name = 'frames' 
                AND index_name = 'idx_recv_ts'
            """, (config['database'],))
            
            if cursor.fetchone()[0] == 0:
                cursor.execute("CREATE INDEX idx_recv_ts ON frames(recv_ts)")
                print("✅ 创建了 idx_recv_ts 索引")
            else:
                print("✅ idx_recv_ts 索引已存在")
        except Exception as e:
            print(f"⚠️  recv_ts 索引操作失败: {e}")
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print("\n✅ 数据库结构修复完成")
        return True
        
    except Exception as e:
        logger.error(f"修复数据库失败: {e}")
        return False

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="检查并修复数据库结构")
    parser.add_argument("--check-only", action="store_true", help="仅检查，不修复")
    parser.add_argument("--fix", action="store_true", help="修复数据库结构")
    
    args = parser.parse_args()
    
    if args.check_only:
        return 0 if check_database_structure() else 1
    elif args.fix:
        success = check_database_structure()
        if success:
            print("\n" + "=" * 60)
            confirm = input("是否要修复数据库结构？(y/N): ")
            if confirm.lower() == 'y':
                return 0 if fix_database_structure() else 1
        return 0
    else:
        # 默认只检查
        return 0 if check_database_structure() else 1

if __name__ == "__main__":
    sys.exit(main())