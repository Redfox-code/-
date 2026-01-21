#!/usr/bin/env python3
"""
database_handler.py - SUMO仿真专用数据库处理器（项目适配版）
适配到 cloud/database 目录结构
"""

import json
import logging
import pymysql
from pymysql import cursors
from datetime import datetime  
from typing import Dict, List, Any, Optional
import threading
import time
import os
import sys

# 添加项目根目录到路径，确保可以导入其他模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    from common.logger import setup_logger
    # 调用 setup_logger 进行全局配置
    setup_logger()
    # 然后获取当前模块的logger
    logger = logging.getLogger("database_handler")
except ImportError:
    # 如果项目日志配置不可用，使用基本配置
    logger = logging.getLogger(__name__)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

try:
    from cloud.websocket.manage import WebSocketManager
    HAS_WEBSOCKET = True
except ImportError:
    HAS_WEBSOCKET = False
    WebSocketManager = None


class SUMODatabaseHandler:
    """SUMO仿真专用数据库处理器（项目适配版）"""
    
    def __init__(self, config: Dict[str, Any] = None, source: str = 'sumo_simulation', **kwargs):
        """
        初始化数据库连接
        
        Args:
            config: 数据库配置字典
            source: 数据来源标识
            **kwargs: 额外的配置参数
        """
        # 默认配置 - 从环境变量或配置文件读取
        self.default_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', '3306')),
            'user': os.getenv('DB_USER', 'root'),
            'password': os.getenv('DB_PASSWORD', '123456zz'),
            'database': os.getenv('DB_NAME', 'traffic_system'),
            'charset': 'utf8mb4',
            'cursorclass': cursors.DictCursor,
            'autocommit': False
        }
        
        # 合并配置
        merged_config = self.default_config.copy()
        
        if config:
            merged_config.update(config)
        
        if kwargs:
            merged_config.update(kwargs)
        
        self.config = merged_config
        self.source = source  # 数据来源标识
        self.connection = None
        self.is_connected = False
        self.lock = threading.RLock()
        
        # WebSocket管理器引用
        self.ws_manager = None
        
        # 连接到数据库
        self._connect()
        
    def set_websocket_manager(self, ws_manager: Optional[WebSocketManager] = None):
        """设置WebSocket管理器"""
        if HAS_WEBSOCKET and ws_manager:
            self.ws_manager = ws_manager
            logger.info("WebSocket管理器已设置")
        else:
            logger.warning("WebSocket管理器不可用或未提供")
    
    def _connect(self) -> bool:
        """连接到数据库"""
        try:
            with self.lock:
                # 关闭现有连接
                if self.connection:
                    try:
                        self.connection.close()
                    except Exception as e:
                        logger.debug(f"关闭现有连接时出错: {e}")
                
                # 建立新连接
                self.connection = pymysql.connect(**self.config)
                self.is_connected = True
                logger.info(f"数据库连接成功: {self.config['host']}:{self.config['port']}/{self.config['database']}")
                return True
                
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            self.is_connected = False
            self.connection = None
            return False
    
    def _ensure_connection(self) -> bool:
        """确保数据库连接有效"""
        if not self.is_connected or not self.connection:
            return self._connect()
        
        try:
            with self.lock:
                # 测试连接
                self.connection.ping(reconnect=True)
                return True
        except Exception as e:
            logger.warning(f"数据库连接测试失败，尝试重连: {e}")
            return self._connect()
    
    def save_frame_data(self, frame_data: Dict[str, Any]) -> bool:
        """
        保存完整的帧数据到数据库
        
        Args:
            frame_data: 包含车辆、信号灯等完整信息的帧数据
                格式示例:
                {
                    "frame_id": 1001,
                    "sim_time": 120.5,
                    "step_length": 1.0,
                    "sent_ts_ms": 1640995200000,
                    "vehicles": [
                        {
                            "id": "veh0",
                            "x": 100.5,
                            "y": 200.3,
                            "speed": 10.2,
                            "lane": "lane0",
                            "road": "road0"
                        }
                    ],
                    "tls": [
                        {
                            "tls_id": "tls0",
                            "phase": 1,
                            "state": "GGGrrr",
                            "phase_remaining": 20.5,
                            "lane_lights": [
                                {
                                    "from_lane": "lane_0",
                                    "lane_color": "g",
                                    "phase_remaining": 15.5
                                }
                            ]
                        }
                    ]
                }
            
        Returns:
            bool: 是否保存成功
        """
        if not self._ensure_connection():
            logger.warning("数据库未连接，无法保存数据")
            return False
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                # 1. 插入 frames 表
                frame_sql = """
                INSERT INTO frames
                    (source, frame_id, sim_time, step_length, sent_ts_ms, raw_json,
                     vehicle_count, tls_count, recv_ts, is_valid)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(3), 1)
                ON DUPLICATE KEY UPDATE
                    raw_json = VALUES(raw_json),
                    vehicle_count = VALUES(vehicle_count),
                    tls_count = VALUES(tls_count)
                """
                
                raw_json = json.dumps(frame_data, ensure_ascii=False)
                vehicles = frame_data.get("vehicles", [])
                tls_list = frame_data.get("tls", [])
                
                cursor.execute(frame_sql, (
                    self.source,
                    frame_data.get("frame_id"),
                    frame_data.get("sim_time"),
                    frame_data.get("step_length"),
                    frame_data.get("sent_ts_ms"),
                    raw_json,
                    len(vehicles),
                    len(tls_list)
                ))
                
                # 2. 处理车辆数据
                for vehicle in vehicles:
                    # 检查车辆是否已存在
                    check_sql = "SELECT id, last_sim_time FROM vehicles WHERE source = %s AND veh_id = %s"
                    cursor.execute(check_sql, (self.source, vehicle.get("id")))
                    existing = cursor.fetchone()
                    
                    if existing:
                        # 更新现有车辆
                        vehicle_sql = """
                        UPDATE vehicles SET
                            last_frame_id = %s,
                            last_sim_time = %s,
                            x = %s,
                            y = %s,
                            speed = %s,
                            lane = %s,
                            road = %s,
                            last_seen_sim_time = %s,
                            is_active = 1
                        WHERE source = %s AND veh_id = %s
                        """
                        
                        cursor.execute(vehicle_sql, (
                            frame_data.get("frame_id"),
                            frame_data.get("sim_time"),
                            vehicle.get("x"),
                            vehicle.get("y"),
                            vehicle.get("speed"),
                            vehicle.get("lane"),
                            vehicle.get("road"),
                            frame_data.get("sim_time"),
                            self.source,
                            vehicle.get("id")
                        ))
                    else:
                        # 插入新车辆
                        vehicle_sql = """
                        INSERT INTO vehicles
                            (source, veh_id, last_frame_id, last_sim_time, 
                             x, y, speed, lane, road,
                             birth_sim_time, last_seen_sim_time, is_active)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
                        """
                        
                        cursor.execute(vehicle_sql, (
                            self.source,
                            vehicle.get("id"),
                            frame_data.get("frame_id"),
                            frame_data.get("sim_time"),
                            vehicle.get("x"),
                            vehicle.get("y"),
                            vehicle.get("speed"),
                            vehicle.get("lane"),
                            vehicle.get("road"),
                            frame_data.get("sim_time"),  # 出生时间
                            frame_data.get("sim_time")   # 最后出现时间
                        ))
                
                # 3. 处理信号灯数据
                for tls in tls_list:
                    tls_id = tls.get("tls_id")
                    
                    # 插入/更新 tls 表
                    tls_sql = """
                    INSERT INTO tls
                        (source, tls_id, last_frame_id, last_sim_time, phase, state)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        last_frame_id = VALUES(last_frame_id),
                        last_sim_time = VALUES(last_sim_time),
                        phase = VALUES(phase),
                        state = VALUES(state)
                    """
                    
                    cursor.execute(tls_sql, (
                        self.source,
                        tls_id,
                        frame_data.get("frame_id"),
                        frame_data.get("sim_time"),
                        tls.get("phase"),
                        tls.get("state")
                    ))
                    
                    # 插入 tls_history 表
                    history_sql = """
                    INSERT INTO tls_history
                        (source, frame_id, sim_time, tls_id, phase, state, phase_remaining)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        phase = VALUES(phase),
                        state = VALUES(state),
                        phase_remaining = VALUES(phase_remaining)
                    """
                    
                    cursor.execute(history_sql, (
                        self.source,
                        frame_data.get("frame_id"),
                        frame_data.get("sim_time"),
                        tls_id,
                        tls.get("phase"),
                        tls.get("state"),
                        tls.get("phase_remaining")
                    ))
                    
                    # 插入 tls_lane_state 表（如果存在车道灯色信息）
                    lane_lights = tls.get("lane_lights", [])
                    for lane_light in lane_lights:
                        lane_sql = """
                        INSERT INTO tls_lane_state
                            (source, frame_id, sim_time, tls_id, from_lane, lane_color, phase_remaining)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            lane_color = VALUES(lane_color),
                            phase_remaining = VALUES(phase_remaining)
                        """
                        
                        cursor.execute(lane_sql, (
                            self.source,
                            frame_data.get("frame_id"),
                            frame_data.get("sim_time"),
                            tls_id,
                            lane_light.get("from_lane"),
                            lane_light.get("lane_color"),
                            lane_light.get("phase_remaining", tls.get("phase_remaining"))
                        ))
                
                self.connection.commit()
                
                # 记录统计信息
                total_lane_states = sum(len(tls.get('lane_lights', [])) for tls in tls_list)
                logger.debug(f"保存帧 {frame_data.get('frame_id')} 的数据: {len(vehicles)} 辆车, {len(tls_list)} 个信号灯, {total_lane_states} 条车道状态")
                
                # 通过WebSocket广播统计数据（如果可用）
                if self.ws_manager and HAS_WEBSOCKET:
                    try:
                        stats = {
                            "type": "database_update",
                            "frame_id": frame_data.get("frame_id"),
                            "vehicles": len(vehicles),
                            "traffic_lights": len(tls_list),
                            "lane_states": total_lane_states,
                            "timestamp": time.time()
                        }
                        self.ws_manager.broadcast(stats)
                    except Exception as e:
                        logger.warning(f"WebSocket广播失败: {e}")
                
                return True
                
        except Exception as e:
            logger.error(f"保存帧数据失败: {e}")
            if self.connection:
                self.connection.rollback()
            return False
        finally:
            if cursor:
                cursor.close()
    
    def save_traffic_light_data(self, tls_data: List[Dict[str, Any]], sim_time: float, frame_id: int = None) -> bool:
        """
        单独保存交通信号灯数据
        
        Args:
            tls_data: 信号灯数据列表
            sim_time: 仿真时间
            frame_id: 帧序号（可选，自动生成）
            
        Returns:
            bool: 是否保存成功
        """
        if frame_id is None:
            frame_id = int(time.time() * 1000)
        
        frame_data = {
            "frame_id": frame_id,
            "sim_time": sim_time,
            "step_length": 1.0,
            "sent_ts_ms": int(time.time() * 1000),
            "vehicles": [],  # 无车辆数据
            "tls": tls_data
        }
        
        return self.save_frame_data(frame_data)
    
    def save_vehicle_data(self, vehicle_data: List[Dict[str, Any]], sim_time: float, frame_id: int = None) -> bool:
        """
        保存车辆数据到数据库（兼容旧版本）
        
        Args:
            vehicle_data: 车辆数据列表
            sim_time: 仿真时间
            frame_id: 帧序号（可选，自动生成）
            
        Returns:
            bool: 是否保存成功
        """
        if frame_id is None:
            frame_id = int(time.time() * 1000)
        
        frame_data = {
            "frame_id": frame_id,
            "sim_time": sim_time,
            "step_length": 1.0,
            "sent_ts_ms": int(time.time() * 1000),
            "vehicles": vehicle_data,
            "tls": []  # 没有信号灯数据
        }
        
        return self.save_frame_data(frame_data)
    
    def update_inactive_vehicles(self, active_vehicle_ids: List[str], current_sim_time: float) -> bool:
        """
        更新非活跃车辆状态
        
        Args:
            active_vehicle_ids: 当前活跃车辆ID列表
            current_sim_time: 当前仿真时间
            
        Returns:
            bool: 是否更新成功
        """
        if not self._ensure_connection():
            return False
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                if active_vehicle_ids:
                    # 将活跃车辆ID列表转换为SQL参数格式
                    placeholders = ', '.join(['%s'] * len(active_vehicle_ids))
                    
                    # 标记非活跃车辆
                    update_sql = f"""
                    UPDATE vehicles 
                    SET is_active = 0, death_sim_time = %s 
                    WHERE source = %s 
                    AND veh_id NOT IN ({placeholders}) 
                    AND is_active = 1
                    """
                    
                    params = [current_sim_time, self.source] + active_vehicle_ids
                    cursor.execute(update_sql, params)
                else:
                    # 如果没有活跃车辆，将所有车辆标记为非活跃
                    update_sql = """
                    UPDATE vehicles 
                    SET is_active = 0, death_sim_time = %s 
                    WHERE source = %s AND is_active = 1
                    """
                    
                    cursor.execute(update_sql, (current_sim_time, self.source))
                
                self.connection.commit()
                updated_count = cursor.rowcount
                logger.debug(f"更新了 {updated_count} 辆非活跃车辆")
                return True
                
        except Exception as e:
            logger.error(f"更新非活跃车辆失败: {e}")
            if self.connection:
                self.connection.rollback()
            return False
        finally:
            if cursor:
                cursor.close()
    
    def get_database_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        if not self._ensure_connection():
            return {}
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                stats = {}
                
                # 获取总帧数
                cursor.execute("SELECT COUNT(*) as total_frames FROM frames WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['total_frames'] = result['total_frames'] if result else 0
                
                # 获取活跃车辆数
                cursor.execute("SELECT COUNT(*) as active_vehicles FROM vehicles WHERE source = %s AND is_active = 1", (self.source,))
                result = cursor.fetchone()
                stats['active_vehicles'] = result['active_vehicles'] if result else 0
                
                # 获取总车辆数
                cursor.execute("SELECT COUNT(*) as total_vehicles FROM vehicles WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['total_vehicles'] = result['total_vehicles'] if result else 0
                
                # 获取信号灯数量
                cursor.execute("SELECT COUNT(*) as tls_count FROM tls WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['tls_count'] = result['tls_count'] if result else 0
                
                # 获取信号灯历史记录数量
                cursor.execute("SELECT COUNT(*) as tls_history_count FROM tls_history WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['tls_history_count'] = result['tls_history_count'] if result else 0
                
                # 获取车道状态记录数量
                cursor.execute("SELECT COUNT(*) as lane_state_count FROM tls_lane_state WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['lane_state_count'] = result['lane_state_count'] if result else 0
                
                # 获取最新仿真时间
                cursor.execute("SELECT MAX(sim_time) as latest_sim_time FROM frames WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['latest_sim_time'] = float(result['latest_sim_time']) if result and result['latest_sim_time'] else 0
                
                # 获取最新帧ID
                cursor.execute("SELECT MAX(frame_id) as latest_frame FROM frames WHERE source = %s", (self.source,))
                result = cursor.fetchone()
                stats['latest_frame'] = result['latest_frame'] if result else 0
                
                # 获取数据来源
                stats['source'] = self.source
                
                return stats
                
        except Exception as e:
            logger.error(f"获取数据库统计信息失败: {e}")
            return {}
        finally:
            if cursor:
                cursor.close()
    
    def get_traffic_light_history(self, tls_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """
        获取交通信号灯历史数据
        
        Args:
            tls_id: 信号灯ID
            limit: 返回的记录数限制
            
        Returns:
            信号灯历史数据列表
        """
        if not self._ensure_connection():
            return []
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                sql = """
                SELECT * FROM tls_history 
                WHERE source = %s AND tls_id = %s 
                ORDER BY frame_id DESC 
                LIMIT %s
                """
                
                cursor.execute(sql, (self.source, tls_id, limit))
                result = cursor.fetchall()
                return result
                
        except Exception as e:
            logger.error(f"获取信号灯历史数据失败: {e}")
            return []
        finally:
            if cursor:
                cursor.close()
    
    def get_lane_states(self, tls_id: str, frame_id: int = None) -> List[Dict[str, Any]]:
        """
        获取车道状态数据
        
        Args:
            tls_id: 信号灯ID
            frame_id: 帧序号（可选，获取最新帧）
            
        Returns:
            车道状态数据列表
        """
        if not self._ensure_connection():
            return []
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                if frame_id is not None:
                    sql = """
                    SELECT * FROM tls_lane_state 
                    WHERE source = %s AND tls_id = %s AND frame_id = %s
                    ORDER BY from_lane
                    """
                    cursor.execute(sql, (self.source, tls_id, frame_id))
                else:
                    # 获取最新的车道状态
                    sql = """
                    SELECT tls.* FROM tls_lane_state tls
                    INNER JOIN (
                        SELECT MAX(frame_id) as max_frame 
                        FROM tls_lane_state 
                        WHERE source = %s AND tls_id = %s
                    ) latest 
                    ON tls.frame_id = latest.max_frame 
                    WHERE tls.source = %s AND tls.tls_id = %s
                    ORDER BY tls.from_lane
                    """
                    cursor.execute(sql, (self.source, tls_id, self.source, tls_id))
                
                result = cursor.fetchall()
                return result
                
        except Exception as e:
            logger.error(f"获取车道状态数据失败: {e}")
            return []
        finally:
            if cursor:
                cursor.close()
    
    def get_recent_vehicles(self, limit: int = 50) -> List[Dict[str, Any]]:
        """
        获取最近的车辆数据
        
        Args:
            limit: 返回的记录数限制
            
        Returns:
            车辆数据列表
        """
        if not self._ensure_connection():
            return []
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                sql = """
                SELECT * FROM vehicles 
                WHERE source = %s 
                ORDER BY last_seen_sim_time DESC 
                LIMIT %s
                """
                
                cursor.execute(sql, (self.source, limit))
                result = cursor.fetchall()
                return result
                
        except Exception as e:
            logger.error(f"获取最近车辆数据失败: {e}")
            return []
        finally:
            if cursor:
                cursor.close()
    
    def clear_old_data(self, max_age_hours: int = 24) -> bool:
        """
        清除旧数据
        
        Args:
            max_age_hours: 最大保留小时数
            
        Returns:
            bool: 是否清除成功
        """
        if not self._ensure_connection():
            return False
        
        cursor = None
        try:
            with self.lock:
                cursor = self.connection.cursor()
                
                # 清除旧帧数据
                delete_frames_sql = """
                DELETE FROM frames 
                WHERE source = %s AND recv_ts < DATE_SUB(NOW(), INTERVAL %s HOUR)
                """
                cursor.execute(delete_frames_sql, (self.source, max_age_hours))
                frames_deleted = cursor.rowcount
                
                # 清除旧车辆数据（非活跃且超过时间）
                delete_vehicles_sql = """
                DELETE FROM vehicles 
                WHERE source = %s AND is_active = 0 
                AND last_seen_sim_time < (SELECT MAX(sim_time) FROM frames WHERE source = %s) - 3600
                """
                cursor.execute(delete_vehicles_sql, (self.source, self.source))
                vehicles_deleted = cursor.rowcount
                
                self.connection.commit()
                logger.info(f"清除旧数据: {frames_deleted} 条帧记录, {vehicles_deleted} 条车辆记录")
                return True
                
        except Exception as e:
            logger.error(f"清除旧数据失败: {e}")
            if self.connection:
                self.connection.rollback()
            return False
        finally:
            if cursor:
                cursor.close()
    
    def close(self):
        """关闭数据库连接"""
        try:
            with self.lock:
                if self.connection:
                    self.connection.close()
                    self.is_connected = False
                    logger.info("数据库连接已关闭")
        except Exception as e:
            logger.error(f"关闭数据库连接失败: {e}")
    
    def get_data_time_range(self, source: str = None) -> Optional[Dict[str, datetime]]:
        """
        获取数据库中数据的时间范围
        
        Args:
            source: 数据来源，为None时查询所有数据
            
        Returns:
            dict: {'min_time': datetime, 'max_time': datetime} 或 None
        """
        try:
            cursor = self.conn.cursor()
            
            if source:
                query = """
                    SELECT 
                        MIN(recv_ts) as min_time,
                        MAX(recv_ts) as max_time
                    FROM frames
                    WHERE source = %s
                """
                cursor.execute(query, (source,))
            else:
                query = """
                    SELECT 
                        MIN(recv_ts) as min_time,
                        MAX(recv_ts) as max_time
                    FROM frames
                """
                cursor.execute(query)
            
            result = cursor.fetchone()
            cursor.close()
            
            if result and result[0] and result[1]:
                return {
                    'min_time': result[0],
                    'max_time': result[1]
                }
            else:
                return None
                
        except Exception as e:
            logger.error(f"获取数据时间范围失败: {e}")
            return None
    
    def __enter__(self):
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        self.close()


# 工厂函数 - 适配项目结构
def create_database_handler(config: Dict[str, Any] = None, source: str = 'sumo_simulation'):
    """创建数据库处理器"""
    return SUMODatabaseHandler(config=config, source=source)


# 兼容旧版本的工厂函数
def create_database_handler_legacy(host='localhost', port=3306, user='root', 
                                 password='123456zz', database='traffic_system'):
    """创建数据库处理器（兼容旧版本）"""
    config = {
        'host': host,
        'port': port,
        'user': user,
        'password': password,
        'database': database
    }
    return SUMODatabaseHandler(config=config)


# 测试代码
if __name__ == "__main__":
    print("测试数据库处理器初始化...")
    
    try:
        db = create_database_handler_legacy()
        
        # 测试保存完整的帧数据
        test_frame_data = {
            "frame_id": 1001,
            "sim_time": 120.5,
            "step_length": 1.0,
            "sent_ts_ms": 1640995200000,
            "vehicles": [
                {
                    "id": "test_veh_1",
                    "x": 100.5,
                    "y": 200.3,
                    "speed": 10.2,
                    "lane": "lane0",
                    "road": "road0"
                },
                {
                    "id": "test_veh_2",
                    "x": 150.2,
                    "y": 180.7,
                    "speed": 8.5,
                    "lane": "lane1",
                    "road": "road1"
                }
            ],
            "tls": [
                {
                    "tls_id": "test_tls_1",
                    "phase": 1,
                    "state": "GGGrrr",
                    "phase_remaining": 20.5,
                    "lane_lights": [
                        {
                            "from_lane": "lane_0_0",
                            "lane_color": "g",
                            "phase_remaining": 15.5
                        },
                        {
                            "from_lane": "lane_0_1",
                            "lane_color": "r",
                            "phase_remaining": 15.5
                        }
                    ]
                }
            ]
        }
        
        if db.save_frame_data(test_frame_data):
            print("✓ 帧数据保存成功")
        
        # 测试获取统计信息
        stats = db.get_database_stats()
        print(f"✓ 数据库统计: {stats}")
        
        # 测试获取信号灯历史数据
        tls_history = db.get_traffic_light_history("test_tls_1", 10)
        print(f"✓ 信号灯历史记录: {len(tls_history)} 条")
        
        # 测试获取车道状态数据
        lane_states = db.get_lane_states("test_tls_1")
        print(f"✓ 车道状态记录: {len(lane_states)} 条")
        
        # 测试获取最近车辆
        recent_vehicles = db.get_recent_vehicles(10)
        print(f"✓ 最近车辆记录: {len(recent_vehicles)} 条")
        
        db.close()
        
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()