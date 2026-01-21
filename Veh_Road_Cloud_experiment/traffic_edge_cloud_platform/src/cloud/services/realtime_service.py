#!/usr/bin/env python3
"""
实时数据服务 - 从数据库获取实时数据并发布到WebSocket
"""

import asyncio
import json
import logging
import time
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

try:
    from ..database.database_handler import create_database_handler
    from .manage import WebSocketManager
    HAS_DATABASE = True
except ImportError as e:
    logger.error(f"导入模块失败: {e}")
    HAS_DATABASE = False
    WebSocketManager = None


class RealtimeService:
    """实时数据服务"""
    
    def __init__(self, ws_manager: WebSocketManager):
        self.ws_manager = ws_manager
        self.is_running = False
        self.update_interval = 1.0  # 更新间隔（秒）
        self.task: Optional[asyncio.Task] = None
        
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
        
        # 缓存最近的数据
        self.last_stats = {}
        self.last_vehicles = []
        self.last_tls_state = []
        self.last_lane_states = []
        
    async def start(self):
        """启动实时服务"""
        if not self.is_running:
            self.is_running = True
            self.task = asyncio.create_task(self._run())
            logger.info("实时数据服务已启动")
    
    async def stop(self):
        """停止实时服务"""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
            logger.info("实时数据服务已停止")
    
    async def _run(self):
        """实时服务主循环"""
        while self.is_running:
            try:
                # 获取实时数据
                await self._publish_realtime_data()
                
                # 等待下一次更新
                await asyncio.sleep(self.update_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"实时服务运行错误: {e}")
                await asyncio.sleep(5)  # 错误后等待5秒
    
    async def _publish_realtime_data(self):
        """发布实时数据"""
        try:
            # 1. 发布实时摘要
            await self._publish_summary()
            
            # 2. 发布实时车辆数据
            await self._publish_vehicles()
            
            # 3. 发布实时信号灯状态
            await self._publish_traffic_lights()
            
            # 4. 发布车道灯色状态
            await self._publish_lane_states()
            
            # 5. 发布异常检测（如果有的话）
            await self._publish_anomalies()
            
        except Exception as e:
            logger.error(f"发布实时数据失败: {e}")
    
    async def _publish_summary(self):
        """发布实时摘要"""
        try:
            if not self.db_handler:
                # 如果没有数据库连接，使用模拟数据
                await self._publish_summary_mock()
                return
                
            # 从数据库获取统计数据
            stats = self.db_handler.get_database_stats()
            
            if not stats:
                await self._publish_summary_mock()
                return
            
            # 获取活跃车辆数
            active_vehicles = stats.get('active_vehicles', 0)
            
            # 获取平均速度 - 需要从车辆表计算
            avg_speed = await self._get_average_speed()
            
            # 获取信号灯状态数
            tls_count = stats.get('tls_count', 0)
            
            # 获取最新仿真时间
            latest_sim_time = stats.get('latest_sim_time', 0)
            
            # 构建摘要消息
            summary = {
                "timestamp": time.time(),
                "sim_time": latest_sim_time,
                "vehicle_count": active_vehicles,
                "active_vehicles": active_vehicles,
                "average_speed": round(avg_speed, 2) if avg_speed else 0,
                "traffic_lights": tls_count,
                "last_update": datetime.now().isoformat(),
                "source": "database"
            }
            
            # 缓存统计数据
            self.last_stats = summary
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/summary", summary)
            
        except Exception as e:
            logger.error(f"发布实时摘要失败: {e}")
            # 失败时使用模拟数据
            await self._publish_summary_mock()
    
    async def _get_average_speed(self) -> float:
        """从数据库获取平均速度"""
        try:
            if not self.db_handler:
                return 25.5
            
            # 获取最近活动的车辆
            recent_vehicles = self.db_handler.get_recent_vehicles(limit=50)
            
            if not recent_vehicles:
                return 0.0
            
            # 计算平均速度
            speeds = [v.get('speed', 0) for v in recent_vehicles if v.get('speed') is not None]
            
            if speeds:
                return sum(speeds) / len(speeds)
            else:
                return 0.0
                
        except Exception as e:
            logger.error(f"获取平均速度失败: {e}")
            return 25.5
    
    async def _publish_summary_mock(self):
        """发布模拟摘要数据"""
        try:
            # 构建模拟摘要消息
            summary = {
                "timestamp": time.time(),
                "sim_time": time.time() % 3600,  # 模拟仿真时间
                "vehicle_count": 15,
                "active_vehicles": 15,
                "average_speed": 25.5,
                "traffic_lights": 3,
                "last_update": datetime.now().isoformat(),
                "source": "mock",
                "test": True
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/summary", summary)
            
        except Exception as e:
            logger.error(f"发布模拟摘要失败: {e}")
    
    async def _publish_vehicles(self):
        """发布实时车辆数据"""
        try:
            if not self.db_handler:
                # 如果没有数据库连接，使用模拟数据
                await self._publish_vehicles_mock()
                return
            
            # 从数据库获取活跃车辆
            active_vehicles = self.db_handler.get_recent_vehicles(limit=100)
            
            if not active_vehicles:
                await self._publish_vehicles_mock()
                return
            
            # 转换数据格式
            vehicle_data = []
            for vehicle in active_vehicles:
                # 检查车辆是否活跃
                if vehicle.get('is_active', 0) == 1:
                    vehicle_data.append({
                        "id": vehicle.get("veh_id"),
                        "x": vehicle.get("x"),
                        "y": vehicle.get("y"),
                        "speed": vehicle.get("speed"),
                        "lane": vehicle.get("lane"),
                        "road": vehicle.get("road"),
                        "last_seen": vehicle.get("last_seen_sim_time")
                    })
            
            # 如果没有活跃车辆，使用模拟数据
            if not vehicle_data:
                await self._publish_vehicles_mock()
                return
            
            # 缓存车辆数据
            self.last_vehicles = vehicle_data
            
            # 构建消息
            message = {
                "timestamp": time.time(),
                "vehicle_count": len(vehicle_data),
                "vehicles": vehicle_data[:50],  # 限制返回前50辆车
                "source": "database"
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/vehicles", message)
            
        except Exception as e:
            logger.error(f"发布车辆数据失败: {e}")
            # 失败时使用模拟数据
            await self._publish_vehicles_mock()
    
    async def _publish_vehicles_mock(self):
        """发布模拟车辆数据"""
        try:
            # 生成模拟车辆数据
            vehicle_data = []
            for i in range(15):
                vehicle_data.append({
                    "id": f"veh_{i}",
                    "x": 100 + i * 10,
                    "y": 200 + i * 5,
                    "speed": 20 + i * 2,
                    "lane": f"lane_{i % 3}",
                    "road": "road_1",
                    "last_seen": time.time() - i
                })
            
            # 构建消息
            message = {
                "timestamp": time.time(),
                "vehicle_count": len(vehicle_data),
                "vehicles": vehicle_data,
                "source": "mock",
                "test": True
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/vehicles", message)
            
        except Exception as e:
            logger.error(f"发布模拟车辆数据失败: {e}")
    
    async def _publish_traffic_lights(self):
        """发布实时信号灯状态"""
        try:
            if not self.db_handler:
                # 如果没有数据库连接，使用模拟数据
                await self._publish_traffic_lights_mock()
                return
            
            # 获取数据库统计数据中的信号灯列表
            stats = self.db_handler.get_database_stats()
            tls_count = stats.get('tls_count', 0)
            
            if tls_count == 0:
                await self._publish_traffic_lights_mock()
                return
            
            # 从数据库获取最新的车道状态
            tls_list = []
            
            try:
                # 获取所有唯一的信号灯ID
                # 这里我们需要从数据库查询所有唯一的tls_id
                # 直接使用数据库处理器的连接
                if not self.db_handler._ensure_connection():
                    logger.error("数据库连接失败")
                    await self._publish_traffic_lights_mock()
                    return
                
                # 使用数据库处理器的连接执行查询
                with self.db_handler.lock:
                    cursor = self.db_handler.connection.cursor()
                    try:
                        cursor.execute("SELECT DISTINCT tls_id FROM tls WHERE source = 'sumo_simulation' ORDER BY tls_id")
                        tls_ids = [row['tls_id'] for row in cursor.fetchall()]
                        
                        for tls_id in tls_ids:
                            # 获取该信号灯的最新状态
                            cursor.execute("""
                                SELECT t.* FROM tls t
                                WHERE t.source = 'sumo_simulation' AND t.tls_id = %s
                                ORDER BY t.last_frame_id DESC LIMIT 1
                            """, (tls_id,))
                            tls_data = cursor.fetchone()
                            
                            if tls_data:
                                tls_list.append({
                                    "tls_id": tls_id,
                                    "state": tls_data.get('state', 'G'),
                                    "phase": tls_data.get('phase', 1),
                                    "phase_remaining": tls_data.get('phase_remaining', 30),
                                    "timestamp": time.time()
                                })
                    finally:
                        cursor.close()
            
            except Exception as e:
                logger.error(f"获取信号灯状态失败: {e}")
            
            # 如果没有获取到信号灯状态，使用模拟数据
            if not tls_list:
                await self._publish_traffic_lights_mock()
                return
            
            # 缓存信号灯状态
            self.last_tls_state = tls_list
            
            # 构建消息 - 发布到 tls_state 主题
            message = {
                "timestamp": time.time(),
                "traffic_lights": tls_list,
                "source": "database"
            }
            
            # 发布到WebSocket - 注意：前端订阅的是 tls_lane，但这里发布的是 tls_state
            # 让我们同时发布到两个主题以确保兼容性
            self.ws_manager.publish("realtime/tls_state", message)
            
            # 同时发布到 tls_lane 主题
            self.ws_manager.publish("realtime/tls_lane", message)
            
        except Exception as e:
            logger.error(f"发布信号灯状态失败: {e}")
            # 失败时使用模拟数据
            await self._publish_traffic_lights_mock()
    
    async def _publish_traffic_lights_mock(self):
        """发布模拟信号灯数据"""
        try:
            # 模拟信号灯状态
            tls_list = [
                {
                    "tls_id": "tls_0",
                    "state": "G",
                    "phase_remaining": 15,
                    "timestamp": time.time()
                },
                {
                    "tls_id": "tls_1", 
                    "state": "R",
                    "phase_remaining": 25,
                    "timestamp": time.time()
                },
                {
                    "tls_id": "tls_2",
                    "state": "Y",
                    "phase_remaining": 5,
                    "timestamp": time.time()
                }
            ]
            
            # 构建消息
            message = {
                "timestamp": time.time(),
                "traffic_lights": tls_list,
                "source": "mock",
                "test": True
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/tls_state", message)
            
        except Exception as e:
            logger.error(f"发布模拟信号灯状态失败: {e}")
    
    async def _publish_lane_states(self):
        """发布车道灯色状态"""
        try:
            if not self.db_handler:
                # 如果没有数据库连接，使用模拟数据
                await self._publish_lane_states_mock()
                return
            
            # 从数据库获取车道状态
            lane_states = []
            
            # 获取所有信号灯的车道状态
            try:
                # 首先获取所有信号灯ID
                if not self.db_handler._ensure_connection():
                    logger.error("数据库连接失败")
                    await self._publish_lane_states_mock()
                    return
                
                with self.db_handler.lock:
                    cursor = self.db_handler.connection.cursor()
                    try:
                        cursor.execute("SELECT DISTINCT tls_id FROM tls WHERE source = 'sumo_simulation' LIMIT 10")
                        tls_ids = [row['tls_id'] for row in cursor.fetchall()]
                        
                        for tls_id in tls_ids:
                            # 使用数据库处理器的方法获取车道状态
                            states = self.db_handler.get_lane_states(tls_id, frame_id=None)
                            
                            for state in states:
                                lane_states.append({
                                    "tls_id": tls_id,
                                    "from_lane": state.get("from_lane"),
                                    "lane_color": state.get("lane_color"),
                                    "lane_light": state.get("lane_color", "g").upper(),
                                    "phase_remaining": state.get("phase_remaining", 30)
                                })
                    finally:
                        cursor.close()
            
            except Exception as e:
                logger.error(f"获取车道状态失败: {e}")
            
            # 如果没有获取到车道状态，使用模拟数据
            if not lane_states:
                await self._publish_lane_states_mock()
                return
            
            # 缓存车道状态
            self.last_lane_states = lane_states
            
            # 构建消息
            message = {
                "timestamp": time.time(),
                "lane_states": lane_states,
                "source": "database"
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/tls_lane", message)
            
        except Exception as e:
            logger.error(f"发布车道状态失败: {e}")
            # 失败时使用模拟数据
            await self._publish_lane_states_mock()
    
    async def _publish_lane_states_mock(self):
        """发布模拟车道状态数据"""
        try:
            # 模拟车道状态
            lane_states = []
            colors = ['g', 'y', 'r']
            
            for tls_id in ["tls_0", "tls_1", "tls_2"]:
                for lane_num in range(1, 4):  # 每个信号灯3个车道
                    lane_states.append({
                        "tls_id": tls_id,
                        "from_lane": f"{tls_id}_lane_{lane_num}",
                        "lane_color": colors[(lane_num + int(time.time())) % 3],
                        "lane_light": colors[(lane_num + int(time.time())) % 3].upper(),
                        "phase_remaining": 30 - (lane_num * 5)
                    })
            
            # 构建消息
            message = {
                "timestamp": time.time(),
                "lane_states": lane_states,
                "source": "mock",
                "test": True
            }
            
            # 发布到WebSocket
            self.ws_manager.publish("realtime/tls_lane", message)
            
        except Exception as e:
            logger.error(f"发布模拟车道状态失败: {e}")
    
    async def _publish_anomalies(self):
        """发布异常检测"""
        try:
            # 这里可以实现异常检测逻辑
            # 例如，检测超速、拥堵等
            
            # 从缓存中获取数据
            if self.last_stats and self.last_vehicles:
                anomalies = []
                
                # 检测超速车辆
                speed_limit = 60.0  # 限速60 km/h
                for vehicle in self.last_vehicles[:10]:  # 检查前10辆车
                    speed = vehicle.get("speed", 0)
                    if speed > speed_limit:
                        anomalies.append({
                            "type": "overspeed",
                            "vehicle_id": vehicle.get("id"),
                            "speed": speed,
                            "limit": speed_limit,
                            "location": f"({vehicle.get('x', 0):.1f}, {vehicle.get('y', 0):.1f})",
                            "timestamp": time.time()
                        })
                
                # 检测拥堵（车辆过多）
                vehicle_count = self.last_stats.get("vehicle_count", 0)
                if vehicle_count > 30:
                    anomalies.append({
                        "type": "congestion",
                        "location": "main_intersection",
                        "vehicle_count": vehicle_count,
                        "avg_speed": self.last_stats.get("average_speed", 0),
                        "timestamp": time.time()
                    })
                
                if anomalies:
                    # 构建异常消息
                    message = {
                        "timestamp": time.time(),
                        "anomalies": anomalies[:5],  # 最多5个异常
                        "source": "realtime_detection"
                    }
                    
                    # 发布到WebSocket
                    self.ws_manager.publish("realtime/anomaly", message)
                    
        except Exception as e:
            logger.error(f"发布异常检测失败: {e}")
    
    def on_frame_received(self, frame_data: Dict[str, Any]):
        """
        当接收到新的帧数据时调用
        可以从UDP接收器或数据库写入器调用
        """
        try:
            # 这里可以根据实际数据更新状态
            logger.info(f"接收到帧数据: {frame_data.get('frame_id')}")
            
            # 提取数据
            frame_id = frame_data.get("frame_id")
            sim_time = frame_data.get("sim_time", time.time())
            vehicles = frame_data.get("vehicles", [])
            tls_list = frame_data.get("tls", [])
            
            # 发布实时摘要
            summary = {
                "frame_id": frame_id,
                "sim_time": sim_time,
                "vehicle_count": len(vehicles),
                "tls_count": len(tls_list),
                "timestamp": time.time()
            }
            self.ws_manager.publish("realtime/summary", summary)
            
            # 发布车辆数据
            if vehicles:
                vehicle_message = {
                    "frame_id": frame_id,
                    "sim_time": sim_time,
                    "vehicles": vehicles[:20],  # 限制数量
                    "timestamp": time.time()
                }
                self.ws_manager.publish("realtime/vehicles", vehicle_message)
            
            # 发布信号灯数据
            if tls_list:
                tls_message = {
                    "frame_id": frame_id,
                    "sim_time": sim_time,
                    "traffic_lights": tls_list,
                    "timestamp": time.time()
                }
                self.ws_manager.publish("realtime/tls_state", tls_message)
                
                # 提取并发布车道灯色
                lane_data = []
                for tls in tls_list:
                    tls_id = tls.get("tls_id")
                    lane_lights = tls.get("lane_lights", [])
                    for lane in lane_lights:
                        lane_data.append({
                            "tls_id": tls_id,
                            "from_lane": lane.get("from_lane"),
                            "lane_color": lane.get("lane_color"),
                            "lane_light": lane.get("lane_color", "g").upper(),
                            "phase_remaining": lane.get("phase_remaining")
                        })
                
                if lane_data:
                    lane_message = {
                        "frame_id": frame_id,
                        "sim_time": sim_time,
                        "lane_states": lane_data,
                        "timestamp": time.time()
                    }
                    self.ws_manager.publish("realtime/tls_lane", lane_message)
                    
        except Exception as e:
            logger.error(f"处理帧数据回调失败: {e}")