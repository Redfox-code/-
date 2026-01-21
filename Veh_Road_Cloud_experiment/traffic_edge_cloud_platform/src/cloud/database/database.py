#!/usr/bin/env python3
"""
简化的数据库管理器
整合了 connection.py 和 db_handler.py 的功能
"""

import json
import logging
import pymysql
from contextlib import contextmanager
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

class TrafficDatabase:
    """交通系统数据库管理器"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.connection = None
        self.cursor = None
        
    @contextmanager
    def get_connection(self):
        """获取数据库连接（上下文管理器）"""
        conn = None
        try:
            conn = pymysql.connect(
                host=self.config.get('host', 'localhost'),
                port=self.config.get('port', 3306),
                user=self.config.get('user', 'root'),
                password=self.config.get('password', '123456zz'),
                database=self.config.get('database', 'traffic_system'),
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False
            )
            yield conn
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def insert_frame_data(self, source: str, frame_data: Dict[str, Any]) -> bool:
        """
        插入帧数据到所有相关表
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # 1. 插入 frames 表
                frame_sql = """
                INSERT INTO frames
                    (source, frame_id, sim_time, step_length, sent_ts_ms, raw_json,
                     vehicle_count, tls_count)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    raw_json = VALUES(raw_json),
                    vehicle_count = VALUES(vehicle_count),
                    tls_count = VALUES(tls_count)
                """
                
                raw_json = json.dumps(frame_data)
                vehicles = frame_data.get("vehicles", [])
                tls_list = frame_data.get("tls", [])
                
                cursor.execute(frame_sql, (
                    source,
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
                    vehicle_sql = """
                    INSERT INTO vehicles
                        (source, veh_id, last_frame_id, last_sim_time, 
                         x, y, speed, lane, road,
                         birth_sim_time, last_seen_sim_time, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
                    ON DUPLICATE KEY UPDATE
                        last_frame_id = VALUES(last_frame_id),
                        last_sim_time = VALUES(last_sim_time),
                        x = VALUES(x),
                        y = VALUES(y),
                        speed = VALUES(speed),
                        lane = VALUES(lane),
                        road = VALUES(road),
                        last_seen_sim_time = VALUES(last_seen_sim_time),
                        is_active = 1
                    """
                    
                    cursor.execute(vehicle_sql, (
                        source,
                        vehicle.get("id"),
                        frame_data.get("frame_id"),
                        frame_data.get("sim_time"),
                        vehicle.get("x"),
                        vehicle.get("y"),
                        vehicle.get("speed"),
                        vehicle.get("lane"),
                        vehicle.get("road"),
                        frame_data.get("sim_time"),
                        frame_data.get("sim_time")
                    ))
                
                # 3. 处理信号灯数据
                for tls in tls_list:
                    # 插入 tls 表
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
                        source,
                        tls.get("tls_id"),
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
                        source,
                        frame_data.get("frame_id"),
                        frame_data.get("sim_time"),
                        tls.get("tls_id"),
                        tls.get("phase"),
                        tls.get("state"),
                        tls.get("phase_remaining")
                    ))
                    
                    # 插入车道状态（如果存在）
                    lane_lights = tls.get("lane_lights", [])
                    for lane in lane_lights:
                        lane_sql = """
                        INSERT INTO tls_lane_state
                            (source, frame_id, sim_time, tls_id, from_lane, lane_color, phase_remaining)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """
                        
                        cursor.execute(lane_sql, (
                            source,
                            frame_data.get("frame_id"),
                            frame_data.get("sim_time"),
                            tls.get("tls_id"),
                            lane.get("from_lane"),
                            lane.get("lane_color"),
                            lane.get("phase_remaining")
                        ))
                
                conn.commit()
                logger.info(f"成功插入帧 {frame_data.get('frame_id')} 的数据")
                return True
                
        except Exception as e:
            logger.error(f"插入数据失败: {e}")
            return False
    
    def get_realtime_data(self, source: str, limit: int = 100) -> Dict[str, Any]:
        """获取实时数据"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # 获取最新帧
                cursor.execute("""
                    SELECT * FROM frames 
                    WHERE source = %s 
                    ORDER BY frame_id DESC 
                    LIMIT %s
                """, (source, limit))
                frames = cursor.fetchall()
                
                # 获取活跃车辆
                cursor.execute("""
                    SELECT * FROM vehicles 
                    WHERE source = %s AND is_active = 1
                """, (source,))
                vehicles = cursor.fetchall()
                
                # 获取信号灯状态
                cursor.execute("""
                    SELECT * FROM tls 
                    WHERE source = %s
                """, (source,))
                tls = cursor.fetchall()
                
                return {
                    'frames': frames,
                    'vehicles': vehicles,
                    'tls': tls,
                    'timestamp': datetime.now()
                }
                
        except Exception as e:
            logger.error(f"获取实时数据失败: {e}")
            return {}