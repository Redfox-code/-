"""
repository 模块
@created: 20251224_220544
"""
#!/usr/bin/env python3
"""
数据库仓库 - 封装数据库操作
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
import pymysql

from .database import TrafficDatabase

logger = logging.getLogger(__name__)


class TrafficRepository:
    """交通数据仓库"""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.db = TrafficDatabase(config or {})
    
    async def get_active_vehicle_count(self) -> int:
        """获取活跃车辆数量"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT COUNT(*) as count 
                    FROM vehicles 
                    WHERE is_active = 1
                """)
                result = cursor.fetchone()
                return result['count'] if result else 0
        except Exception as e:
            logger.error(f"获取活跃车辆数量失败: {e}")
            return 0
    
    async def get_average_speed(self) -> Optional[float]:
        """获取平均速度"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT AVG(speed) as avg_speed 
                    FROM vehicles 
                    WHERE is_active = 1 AND speed > 0
                """)
                result = cursor.fetchone()
                return result['avg_speed'] if result else None
        except Exception as e:
            logger.error(f"获取平均速度失败: {e}")
            return None
    
    async def get_traffic_light_count(self) -> int:
        """获取信号灯数量"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) as count FROM tls")
                result = cursor.fetchone()
                return result['count'] if result else 0
        except Exception as e:
            logger.error(f"获取信号灯数量失败: {e}")
            return 0
    
    async def get_active_vehicles(self) -> List[Dict[str, Any]]:
        """获取活跃车辆列表"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT veh_id, x, y, speed, lane, road, last_seen_sim_time
                    FROM vehicles 
                    WHERE is_active = 1
                    ORDER BY last_seen_sim_time DESC
                    LIMIT 100
                """)
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取活跃车辆列表失败: {e}")
            return []
    
    async def get_traffic_light_states(self) -> List[Dict[str, Any]]:
        """获取信号灯状态"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT tls_id, phase, state, last_sim_time
                    FROM tls
                    ORDER BY last_sim_time DESC
                """)
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取信号灯状态失败: {e}")
            return []
    
    async def get_latest_lane_states(self) -> List[Dict[str, Any]]:
        """获取最新的车道状态"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT tls_id, from_lane, lane_color, sim_time
                    FROM tls_lane_state
                    WHERE sim_time = (
                        SELECT MAX(sim_time) FROM tls_lane_state
                    )
                    ORDER BY tls_id, from_lane
                """)
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取车道状态失败: {e}")
            return []
    
    async def get_latest_simulation_time(self) -> Optional[float]:
        """获取最新的仿真时间"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT MAX(sim_time) as latest_time 
                    FROM frames
                """)
                result = cursor.fetchone()
                return result['latest_time'] if result else None
        except Exception as e:
            logger.error(f"获取最新仿真时间失败: {e}")
            return None
    
    async def get_vehicle_count_trend(self, start_time: datetime, 
                                     end_time: datetime, 
                                     interval: int = 60) -> List[Dict[str, Any]]:
        """获取车辆数量趋势"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                # 按时间间隔分组统计车辆数量
                cursor.execute("""
                    SELECT 
                        FLOOR(sim_time / %s) * %s as time_bucket,
                        AVG(vehicle_count) as avg_count,
                        MIN(vehicle_count) as min_count,
                        MAX(vehicle_count) as max_count
                    FROM frames
                    WHERE recv_ts BETWEEN %s AND %s
                    GROUP BY time_bucket
                    ORDER BY time_bucket
                """, (interval, interval, start_time, end_time))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取车辆趋势失败: {e}")
            return []
    
    async def get_speed_trend(self, start_time: datetime, 
                             end_time: datetime, 
                             interval: int = 60) -> List[Dict[str, Any]]:
        """获取速度趋势"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                # 这里需要根据实际数据结构调整
                # 假设可以从车辆表中获取历史速度
                cursor.execute("""
                    SELECT 
                        FLOOR(last_seen_sim_time / %s) * %s as time_bucket,
                        AVG(speed) as avg_speed,
                        MIN(speed) as min_speed,
                        MAX(speed) as max_speed
                    FROM vehicles
                    WHERE last_seen_sim_time BETWEEN %s AND %s
                        AND speed > 0
                    GROUP BY time_bucket
                    ORDER BY time_bucket
                """, (interval, interval, start_time.timestamp(), end_time.timestamp()))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取速度趋势失败: {e}")
            return []
    
    async def get_traffic_light_history(self, start_time: datetime, 
                                       end_time: datetime) -> List[Dict[str, Any]]:
        """获取信号灯历史"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT tls_id, phase, state, sim_time, phase_remaining
                    FROM tls_history
                    WHERE sim_time BETWEEN %s AND %s
                    ORDER BY sim_time DESC
                    LIMIT 100
                """, (start_time.timestamp(), end_time.timestamp()))
                return cursor.fetchall()
        except Exception as e:
            logger.error(f"获取信号灯历史失败: {e}")
            return []
    
    async def get_frames_for_playback(self, source: str, start_time: datetime,
                                     end_time: datetime, stride: int = 1) -> List[Dict[str, Any]]:
        """获取用于回放的帧数据"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT frame_id, sim_time, raw_json
                    FROM frames
                    WHERE source = %s 
                        AND sim_time BETWEEN %s AND %s
                        AND frame_id %% %s = 0
                    ORDER BY frame_id
                    LIMIT 1000
                """, (source, start_time.timestamp(), end_time.timestamp(), stride))
                
                frames = cursor.fetchall()
                
                # 解析raw_json中的车辆数据
                result = []
                for frame in frames:
                    try:
                        raw_data = json.loads(frame['raw_json'])
                        vehicles = raw_data.get('vehicles', [])
                        
                        result.append({
                            'frame_id': frame['frame_id'],
                            'sim_time': frame['sim_time'],
                            'vehicles': vehicles
                        })
                    except:
                        continue
                
                return result
                
        except Exception as e:
            logger.error(f"获取回放帧数据失败: {e}")
            return []