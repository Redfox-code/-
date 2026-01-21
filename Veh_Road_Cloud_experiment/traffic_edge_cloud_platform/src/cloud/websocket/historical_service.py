#!/usr/bin/env python3
"""
历史数据服务 - 从数据库获取历史数据并发布趋势分析
"""

import asyncio
import json
import logging
import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

try:
    from ..database.database_handler import create_database_handler
    from .manage import WebSocketManager
    HAS_DATABASE = True
except ImportError as e:
    logger.error(f"导入模块失败: {e}")
    HAS_DATABASE = False
    WebSocketManager = None


class HistoricalService:
    """历史数据服务"""
    
    def __init__(self, ws_manager: WebSocketManager):
        self.ws_manager = ws_manager
        self.is_running = False
        self.update_interval = 30.0  # 更新间隔（秒）
        self.task: Optional[asyncio.Task] = None
        self.history_window = 3600  # 历史窗口（秒）
        
        # 初始化数据库处理器
        if HAS_DATABASE:
            try:
                self.db_handler = create_database_handler()
                logger.info("数据库处理器已初始化")
            except Exception as e:
                logger.error(f"初始化数据库处理器失败: {e}")
                self.db_handler = None
        else:
            self.db_handler = None
            logger.warning("数据库模块不可用，将使用模拟数据")
        
        # 历史数据缓存
        self.history_cache = {}
        self.cache_expiry = 300  # 缓存过期时间（秒）
        
    async def start(self):
        """启动历史服务"""
        if not self.is_running:
            self.is_running = True
            self.task = asyncio.create_task(self._run())
            logger.info("历史数据服务已启动")
    
    async def stop(self):
        """停止历史服务"""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
            logger.info("历史数据服务已停止")
    
    async def _run(self):
        """历史服务主循环"""
        while self.is_running:
            try:
                # 发布历史趋势数据
                await self._publish_historical_trends()
                
                # 等待下一次更新
                await asyncio.sleep(self.update_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"历史服务运行错误: {e}")
                await asyncio.sleep(60)  # 错误后等待60秒
    
    async def _publish_historical_trends(self):
        """发布历史趋势数据"""
        try:
            # 1. 发布车辆数量趋势
            await self._publish_vehicle_trend()
            
            # 2. 发布平均速度趋势
            await self._publish_speed_trend()
            
            # 3. 发布信号灯历史
            await self._publish_traffic_light_history()
            
            # 4. 发布历史摘要
            await self._publish_history_summary()
            
        except Exception as e:
            logger.error(f"发布历史趋势失败: {e}")
    
    async def _publish_vehicle_trend(self):
        """发布车辆数量趋势（仅使用数据库真实数据）"""
        try:
            cache_key = "vehicle_trend"
            cache_data = self._get_cached_data(cache_key)
            
            if cache_data and not self._is_cache_expired(cache_key):
                self.ws_manager.publish("history/vehicle_count_trend", cache_data)
                logger.debug("使用缓存的车辆趋势数据")
                return
            
            if not self.db_handler:
                logger.warning("车辆趋势：数据库处理器不可用，跳过发布")
                return
            
            # 基于 frames 表统计指定时间窗口内的车辆数趋势
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=self.history_window)
            
            if not self.db_handler._ensure_connection():
                logger.error("车辆趋势：数据库连接不可用")
                return
            
            data_points = []
            cursor = None
            try:
                with self.db_handler.lock:
                    cursor = self.db_handler.connection.cursor()
                    cursor.execute(
                        """
                        SELECT recv_ts, vehicle_count
                        FROM frames
                        WHERE source = %s
                          AND recv_ts BETWEEN %s AND %s
                        ORDER BY recv_ts ASC
                        """,
                        (self.db_handler.source, start_time, end_time),
                    )
                    rows = cursor.fetchall()
            finally:
                if cursor:
                    cursor.close()
            
            if not rows:
                logger.debug("车辆趋势：时间窗口内无帧数据，跳过发布")
                return
            
            # 控制点数，避免前端过多点，最多约 120 个
            total = len(rows)
            stride = max(1, total // 120) if total > 120 else 1
            for index, row in enumerate(rows):
                if index % stride != 0:
                    continue
                recv_ts = row["recv_ts"]
                if hasattr(recv_ts, "isoformat"):
                    ts_str = recv_ts.isoformat()
                else:
                    try:
                        ts_str = datetime.fromtimestamp(float(recv_ts)).isoformat()
                    except Exception:
                        ts_str = datetime.now().isoformat()
                data_points.append({
                    "timestamp": ts_str,
                    "value": row.get("vehicle_count", 0),
                })
            
            if not data_points:
                logger.debug("车辆趋势：采样后无数据点，跳过发布")
                return
            
            trend_data = {
                "timestamp": time.time(),
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "interval": self.history_window,
                "data_points": data_points,
                "points": data_points,  # 兼容前端 index.html 的字段名
                "type": "vehicle_count",
                "source": "database",
            }
            
            self._set_cached_data(cache_key, trend_data)
            self.ws_manager.publish("history/vehicle_count_trend", trend_data)
        except Exception as e:
            logger.error(f"发布车辆趋势失败: {e}")
            return
    
    async def _publish_vehicle_trend_mock(self):
        """发布模拟车辆趋势数据（暂保留未使用）"""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=self.history_window)
            
            # 生成模拟数据点
            data_points = []
            for i in range(60, 0, -1):
                timestamp = time.time() - i * 60
                data_points.append({
                    "timestamp": timestamp,
                    "value": 15 + (i % 15)
                })
            
            trend_data = {
                "timestamp": time.time(),
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "interval": 60,
                "data_points": data_points,
                "type": "vehicle_count",
                "source": "mock",
                "test": True
            }
            
            self.ws_manager.publish("history/vehicle_count_trend", trend_data)
            
        except Exception as e:
            logger.error(f"发布模拟车辆趋势失败: {e}")
    
    async def _publish_speed_trend(self):
        """发布平均速度趋势（仅使用数据库真实数据）"""
        try:
            cache_key = "speed_trend"
            cache_data = self._get_cached_data(cache_key)
            
            if cache_data and not self._is_cache_expired(cache_key):
                self.ws_manager.publish("history/speed_trend", cache_data)
                logger.debug("使用缓存的速度趋势数据")
                return
            
            if not self.db_handler:
                logger.warning("速度趋势：数据库处理器不可用，跳过发布")
                return
            
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=self.history_window)
            
            if not self.db_handler._ensure_connection():
                logger.error("速度趋势：数据库连接不可用")
                return
            
            cursor = None
            rows = []
            try:
                with self.db_handler.lock:
                    cursor = self.db_handler.connection.cursor()
                    cursor.execute(
                        """
                        SELECT recv_ts, raw_json
                        FROM frames
                        WHERE source = %s
                          AND recv_ts BETWEEN %s AND %s
                        ORDER BY recv_ts ASC
                        """,
                        (self.db_handler.source, start_time, end_time),
                    )
                    rows = cursor.fetchall()
            finally:
                if cursor:
                    cursor.close()
            
            if not rows:
                logger.debug("速度趋势：时间窗口内无帧数据，跳过发布")
                return
            
            data_points = []
            # 采样控制
            total = len(rows)
            stride = max(1, total // 120) if total > 120 else 1
            for index, row in enumerate(rows):
                if index % stride != 0:
                    continue
                try:
                    frame = json.loads(row["raw_json"]) if row.get("raw_json") else {}
                except Exception:
                    frame = {}
                vehicles = frame.get("vehicles", []) or []
                speeds = [v.get("speed", 0) for v in vehicles if v.get("speed") is not None]
                if not speeds:
                    avg_speed = 0.0
                else:
                    avg_speed = sum(speeds) / len(speeds)
                recv_ts = row["recv_ts"]
                if hasattr(recv_ts, "isoformat"):
                    ts_str = recv_ts.isoformat()
                else:
                    try:
                        ts_str = datetime.fromtimestamp(float(recv_ts)).isoformat()
                    except Exception:
                        ts_str = datetime.now().isoformat()
                data_points.append({
                    "timestamp": ts_str,
                    "value": avg_speed,
                })
            
            if not data_points:
                logger.debug("速度趋势：采样后无数据点，跳过发布")
                return
            
            trend_data = {
                "timestamp": time.time(),
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "interval": self.history_window,
                "data_points": data_points,
                "points": data_points,  # 兼容前端 index.html 的字段名
                "type": "average_speed",
                "source": "database",
            }
            
            self._set_cached_data(cache_key, trend_data)
            self.ws_manager.publish("history/speed_trend", trend_data)
        except Exception as e:
            logger.error(f"发布速度趋势失败: {e}")
            return
    
    async def _publish_speed_trend_mock(self):
        """发布模拟速度趋势数据（暂保留未使用）"""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=self.history_window)
            
            # 生成模拟数据点
            data_points = []
            for i in range(60, 0, -1):
                timestamp = time.time() - i * 60
                data_points.append({
                    "timestamp": timestamp,
                    "value": 20.0 + (i % 15)
                })
            
            trend_data = {
                "timestamp": time.time(),
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "interval": 60,
                "data_points": data_points,
                "type": "average_speed",
                "source": "mock",
                "test": True
            }
            
            self.ws_manager.publish("history/speed_trend", trend_data)
            
        except Exception as e:
            logger.error(f"发布模拟速度趋势失败: {e}")
    
    async def _publish_traffic_light_history(self):
        """发布信号灯历史记录（仅使用数据库真实数据）"""
        try:
            cache_key = "tls_history"
            cache_data = self._get_cached_data(cache_key)
                
            if cache_data and not self._is_cache_expired(cache_key):
                self.ws_manager.publish("history/tls_history", cache_data)
                logger.debug("使用缓存的信号灯历史数据")
                return
                
            if not self.db_handler:
                logger.warning("信号灯历史：数据库处理器不可用，跳过发布")
                return
                
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=300)  # 最近5分钟
                
            try:
                tls_history: List[Dict[str, Any]] = []
                # 简化：先用固定的几个 tls_id，从数据库取真实历史
                tls_ids = ["tls_0", "tls_1", "tls_2"]
                    
                for tls_id in tls_ids:
                    history = self.db_handler.get_traffic_light_history(tls_id, limit=10)
                    for record in history:
                        tls_history.append({
                            "tls_id": tls_id,
                            "timestamp": record.get("sim_time", time.time()),
                            "state": record.get("state", "G"),
                            "phase": record.get("phase", 1),
                            "phase_remaining": record.get("phase_remaining", 30)
                        })
                    
                if not tls_history:
                    logger.debug("信号灯历史：数据库未返回信号灯历史记录，跳过发布")
                    return
                    
                history_data = {
                    "timestamp": time.time(),
                    "start_time": start_time.isoformat(),
                    "end_time": end_time.isoformat(),
                    "records": tls_history,
                    "type": "traffic_light_history",
                    "source": "database"
                }
                    
                self._set_cached_data(cache_key, history_data)
                self.ws_manager.publish("history/tls_history", history_data)
                    
            except Exception as e:
                logger.error(f"从数据库获取信号灯历史失败: {e}")
                return
                
        except Exception as e:
            logger.error(f"发布信号灯历史失败: {e}")
            return
        
    async def _publish_traffic_light_history_mock(self):
        """发布模拟信号灯历史数据（暂保留未使用）"""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(seconds=300)
                
            tls_history = []
            states = ["G", "Y", "R"]
                
            for tls_id in ["tls_0", "tls_1", "tls_2"]:
                for i in range(5):
                    record_time = time.time() - (i * 60)
                    tls_history.append({
                        "tls_id": tls_id,
                        "timestamp": record_time,
                        "state": states[(i + int(tls_id[-1])) % 3],
                        "phase": (i % 4) + 1,
                        "phase_remaining": 30 - (i * 5)
                    })
                
            history_data = {
                "timestamp": time.time(),
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
                "records": tls_history,
                "type": "traffic_light_history",
                "source": "mock",
                "test": True
            }
                
            self.ws_manager.publish("history/tls_history", history_data)
                
        except Exception as e:
            logger.error(f"发布模拟信号灯历史失败: {e}")
    
    async def _publish_history_summary(self):
        """发布历史数据摘要（仅使用数据库真实数据）"""
        try:
            cache_key = "history_summary"
            cache_data = self._get_cached_data(cache_key)
            
            if cache_data and not self._is_cache_expired(cache_key):
                self.ws_manager.publish("history/summary", cache_data)
                logger.debug("使用缓存的历史摘要数据")
                return
            
            if not self.db_handler:
                logger.warning("历史摘要：数据库处理器不可用，跳过发布")
                return
            
            # 从数据库获取历史摘要
            try:
                stats = self.db_handler.get_database_stats()
                if not stats:
                    logger.debug("历史摘要：数据库未返回统计信息，跳过发布")
                    return
                
                summary = {
                    "timestamp": time.time(),
                    "total_frames": stats.get('total_frames', 0),
                    "total_vehicles": stats.get('total_vehicles', 0),
                    "active_vehicles": stats.get('active_vehicles', 0),
                    "tls_count": stats.get('tls_count', 0),
                    "latest_sim_time": stats.get('latest_sim_time', 0),
                    "latest_frame": stats.get('latest_frame', 0),
                    "source": stats.get('source', 'unknown'),
                    "type": "history_summary",
                    "data_source": "database"
                }
                
                self._set_cached_data(cache_key, summary)
                self.ws_manager.publish("history/summary", summary)
                
            except Exception as e:
                logger.error(f"从数据库获取历史摘要失败: {e}")
                return
            
        except Exception as e:
            logger.error(f"发布历史摘要失败: {e}")
            return
    
    async def _publish_history_summary_mock(self):
        """发布模拟历史摘要数据（暂保留未使用）"""
        try:
            summary = {
                "timestamp": time.time(),
                "total_frames": 1000,
                "total_vehicles": 150,
                "active_vehicles": 15,
                "tls_count": 3,
                "latest_sim_time": time.time() % 3600,
                "latest_frame": 1000,
                "source": "sumo_simulation",
                "type": "history_summary",
                "data_source": "mock",
                "test": True
            }
            
            self.ws_manager.publish("history/summary", summary)
            
        except Exception as e:
            logger.error(f"发布模拟历史摘要失败: {e}")
    
    async def _publish_history_summary_mock(self):
        """发布模拟历史摘要数据"""
        try:
            summary = {
                "timestamp": time.time(),
                "total_frames": 1000,
                "total_vehicles": 150,
                "active_vehicles": 15,
                "tls_count": 3,
                "latest_sim_time": time.time() % 3600,
                "latest_frame": 1000,
                "source": "sumo_simulation",
                "type": "history_summary",
                "data_source": "mock",
                "test": True
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("history/summary", summary)
            
        except Exception as e:
            logger.error(f"发布模拟历史摘要失败: {e}")
    
    async def get_playback_data(self, source: str, start_time: str, 
                                end_time: str, stride: int = 1) -> Dict[str, Any]:
        """获取回放数据（基于 frames 表的真实数据切片）"""
        try:
            if not self.db_handler:
                logger.warning("历史回放：数据库处理器不可用，返回空结果")
                return {
                    "source": source,
                    "start_time": start_time,
                    "end_time": end_time,
                    "stride": stride,
                    "frame_count": 0,
                    "frames": [],
                    "data_source": "none",
                }
            
            from datetime import datetime as _dt
            try:
                start_dt = _dt.fromisoformat(start_time.replace("Z", "+00:00"))
                end_dt = _dt.fromisoformat(end_time.replace("Z", "+00:00"))
            except Exception:
                logger.debug("历史回放：时间解析失败，使用最近 10 分钟窗口")
                end_dt = _dt.now()
                start_dt = end_dt - timedelta(minutes=10)
            
            if not self.db_handler._ensure_connection():
                logger.error("历史回放：数据库连接不可用")
                return {
                    "source": source,
                    "start_time": start_time,
                    "end_time": end_time,
                    "stride": stride,
                    "frame_count": 0,
                    "frames": [],
                    "data_source": "error",
                }
            
            cursor = None
            rows = []
            try:
                with self.db_handler.lock:
                    cursor = self.db_handler.connection.cursor()
                    cursor.execute(
                        """
                        SELECT frame_id, sim_time, vehicle_count, tls_count, raw_json, recv_ts
                        FROM frames
                        WHERE source = %s
                          AND recv_ts BETWEEN %s AND %s
                        ORDER BY recv_ts ASC
                        """,
                        (self.db_handler.source, start_dt, end_dt),
                    )
                    rows = cursor.fetchall()
            finally:
                if cursor:
                    cursor.close()
            
            if not rows:
                logger.debug("历史回放：时间窗口内无帧数据")
                return {
                    "source": source,
                    "start_time": start_time,
                    "end_time": end_time,
                    "stride": stride,
                    "frame_count": 0,
                    "frames": [],
                    "data_source": "database",
                }
            
            if stride < 1:
                stride = 1
            selected_rows = rows[::stride]
            frames: List[Dict[str, Any]] = []
            for row in selected_rows:
                try:
                    frame_obj = json.loads(row["raw_json"]) if row.get("raw_json") else {}
                except Exception:
                    frame_obj = {}
                vehicles = frame_obj.get("vehicles", []) or []
                speeds = [v.get("speed", 0) for v in vehicles if v.get("speed") is not None]
                if speeds:
                    avg_speed = sum(speeds) / len(speeds)
                else:
                    avg_speed = 0.0
                ts = row["recv_ts"].timestamp() if hasattr(row["recv_ts"], "timestamp") else time.time()
                frame_dict = {
                    "frame_id": row.get("frame_id"),
                    "sim_time": float(row.get("sim_time", 0)),
                    "vehicle_count": row.get("vehicle_count") or len(vehicles),
                    "avg_speed": avg_speed,
                    "vehicles": vehicles,
                    "timestamp": ts,
                }
                frames.append(frame_dict)
            
            return {
                "source": source,
                "start_time": start_time,
                "end_time": end_time,
                "stride": stride,
                "frame_count": len(frames),
                "frames": frames,
                "data_source": "database",
            }
        except Exception as e:
            logger.error(f"获取回放数据失败: {e}")
            return {
                "source": source,
                "start_time": start_time,
                "end_time": end_time,
                "stride": stride,
                "frame_count": 0,
                "frames": [],
                "data_source": "error",
            }
    
    def _get_playback_data_mock(self, source: str, start_time: str, 
                                end_time: str, stride: int = 1) -> Dict[str, Any]:
        """获取模拟回放数据（暂保留未使用）"""
        try:
            # 生成模拟回放数据
            frames = []
            frame_count = 100
            
            for i in range(0, frame_count, stride):
                frame_time = time.time() - (frame_count - i)
                
                vehicle_count = 10 + (i % 15)
                vehicles = []
                for j in range(min(vehicle_count, 10)):
                    vehicles.append({
                        "id": f"veh_{j}",
                        "x": 100 + j * 10 + (i % 5),
                        "y": 200 + j * 5 + (i % 3),
                        "speed": 20 + (j % 10) + (i % 5),
                        "lane": f"lane_{j % 3}",
                        "road": "road_1",
                        "last_seen_sim_time": frame_time
                    })
                
                frames.append({
                    "frame_id": i,
                    "sim_time": frame_time,
                    "vehicle_count": vehicle_count,
                    "avg_speed": 25.0 + (i % 10),
                    "vehicles": vehicles,
                    "timestamp": frame_time
                })
            
            return {
                "source": source,
                "start_time": start_time,
                "end_time": end_time,
                "stride": stride,
                "frame_count": len(frames),
                "frames": frames,
                "data_source": "mock"
            }
            
        except Exception as e:
            logger.error(f"生成模拟回放数据失败: {e}")
            return {}
    
    def _get_cached_data(self, key: str):
        """获取缓存数据"""
        if key in self.history_cache:
            data, timestamp = self.history_cache[key]
            return data
        return None
    
    def _set_cached_data(self, key: str, data: Any):
        """设置缓存数据"""
        self.history_cache[key] = (data, time.time())
    
    def _is_cache_expired(self, key: str) -> bool:
        """检查缓存是否过期"""
        if key in self.history_cache:
            data, timestamp = self.history_cache[key]
            return (time.time() - timestamp) > self.cache_expiry
        return True