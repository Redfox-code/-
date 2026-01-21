"""
src/core/simulation_controller.py
云边协同平台 - 仿真控制器模块
"""

import traci
import asyncio
import numpy as np
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime
import logging
from pathlib import Path

from src.common.logger import setup_logger
from src.common.data_models import TrafficDataMessage

logger = setup_logger("simulation_controller")

class SimulationController:
    """仿真控制器 - 适配云边协同平台"""
    
    def __init__(self, config: Dict[str, Any]):
        """初始化"""
        self.config = config
        self.sumo_config_path = config.get("sumo_config_path")
        self.is_running = False
        self.current_step = 0
        self.start_time = None
        
        # 仿真参数
        self.simulation_duration = config.get("simulation_duration", 3600)
        self.step_length = config.get("step_length", 1.0)
        self.gui_mode = config.get("gui_mode", False)
        
        # 数据收集
        self.traffic_data_buffer = []
        self.max_buffer_size = config.get("max_buffer_size", 100)
        
        # 回调系统
        self.callbacks = {
            "data": [],      # 数据回调
            "step": [],      # 步进回调
            "error": [],     # 错误回调
        }
        
        # 边缘控制器引用（用于数据传递）
        self.edge_controller = None
    
    async def initialize(self):
        """初始化仿真控制器"""
        logger.info("初始化仿真控制器...")
        
        if not Path(self.sumo_config_path).exists():
            logger.error(f"SUMO配置文件不存在: {self.sumo_config_path}")
            return False
        
        logger.info(f"加载仿真配置: {self.sumo_config_path}")
        return True
    
    async def start(self):
        """启动仿真"""
        if self.is_running:
            logger.warning("仿真已经在运行")
            return
        
        logger.info("启动SUMO仿真...")
        
        try:
            # 构建SUMO命令
            sumo_binary = "sumo-gui" if self.gui_mode else "sumo"
            sumo_cmd = [
                sumo_binary,
                "-c", self.sumo_config_path,
                "--step-length", str(self.step_length),
                "--random"
            ]
            
            # 添加额外参数
            if self.config.get("verbose", False):
                sumo_cmd.append("--verbose")
            
            if self.config.get("no_warnings", False):
                sumo_cmd.append("--no-warnings")
            
            # 连接SUMO
            traci.start(sumo_cmd)
            self.is_running = True
            self.start_time = datetime.now()
            self.current_step = 0
            
            logger.info("SUMO仿真已启动")
            await self._trigger_callbacks("step", {"action": "start"})
            
            return True
            
        except Exception as e:
            logger.error(f"启动SUMO仿真失败: {e}")
            await self._trigger_callbacks("error", {"error": str(e), "action": "start"})
            return False
    
    async def stop(self):
        """停止仿真"""
        if not self.is_running:
            return
        
        logger.info("停止SUMO仿真...")
        
        try:
            self.is_running = False
            
            # 保存最后的数据
            await self._flush_data_buffer()
            
            # 关闭连接
            traci.close()
            
            # 触发停止回调
            await self._trigger_callbacks("step", {"action": "stop"})
            
            logger.info("SUMO仿真已停止")
            
        except Exception as e:
            logger.error(f"停止仿真失败: {e}")
            await self._trigger_callbacks("error", {"error": str(e), "action": "stop"})
    
    async def run_simulation_step(self) -> bool:
        """执行一个仿真步"""
        if not self.is_running:
            return False
        
        try:
            # 执行仿真步
            traci.simulationStep()
            self.current_step += 1
            
            # 获取当前时间
            sim_time = traci.simulation.getTime()
            
            # 收集数据
            traffic_data = await self._collect_simulation_data(sim_time)
            
            # 缓冲数据
            self.traffic_data_buffer.append(traffic_data)
            
            # 触发数据回调
            await self._trigger_callbacks("data", traffic_data)
            
            # 触发步进回调
            await self._trigger_callbacks("step", {
                "step": self.current_step,
                "time": sim_time,
                "action": "step"
            })
            
            # 定期处理数据缓冲区
            if len(self.traffic_data_buffer) >= self.max_buffer_size:
                await self._flush_data_buffer()
            
            # 检查仿真结束条件
            if sim_time >= self.simulation_duration:
                logger.info("仿真达到预设时长")
                return False
            
            if traci.simulation.getMinExpectedNumber() <= 0:
                logger.info("没有更多车辆")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"仿真步执行错误: {e}")
            await self._trigger_callbacks("error", {"error": str(e), "action": "step"})
            return False
    
    async def _collect_simulation_data(self, timestamp: float) -> Dict[str, Any]:
        """收集仿真数据"""
        try:
            # 获取车辆数据
            vehicle_ids = traci.vehicle.getIDList()
            vehicles = []
            
            for veh_id in vehicle_ids:
                try:
                    vehicle_data = {
                        "id": veh_id,
                        "type": traci.vehicle.getTypeID(veh_id),
                        "speed": traci.vehicle.getSpeed(veh_id),
                        "position": traci.vehicle.getPosition(veh_id),
                        "lane": traci.vehicle.getLaneID(veh_id),
                        "waiting_time": traci.vehicle.getWaitingTime(veh_id),
                        "co2_emission": traci.vehicle.getCO2Emission(veh_id),
                        "route": traci.vehicle.getRouteID(veh_id)
                    }
                    vehicles.append(vehicle_data)
                except:
                    pass
            
            # 获取车道数据
            lane_ids = traci.lane.getIDList()
            lanes = []
            
            for lane_id in lane_ids:
                try:
                    lane_data = {
                        "id": lane_id,
                        "occupancy": traci.lane.getLastStepOccupancy(lane_id),
                        "mean_speed": traci.lane.getLastStepMeanSpeed(lane_id),
                        "vehicle_count": traci.lane.getLastStepVehicleNumber(lane_id),
                        "waiting_time": traci.lane.getWaitingTime(lane_id)
                    }
                    lanes.append(lane_data)
                except:
                    pass
            
            # 获取信号灯数据
            tls_ids = traci.trafficlight.getIDList()
            traffic_lights = {}
            
            for tls_id in tls_ids:
                try:
                    traffic_lights[tls_id] = {
                        "state": traci.trafficlight.getRedYellowGreenState(tls_id),
                        "phase": traci.trafficlight.getPhase(tls_id),
                        "phase_duration": traci.trafficlight.getPhaseDuration(tls_id)
                    }
                except:
                    pass
            
            # 计算统计信息
            statistics = self._calculate_statistics(vehicles, lanes)
            
            # 构建数据包
            traffic_data = {
                "timestamp": timestamp,
                "simulation_step": self.current_step,
                "vehicles": vehicles,
                "lanes": lanes,
                "traffic_lights": traffic_lights,
                "statistics": statistics,
                "edge_id": self.config.get("edge_id", "unknown"),
                "intersection_id": self.config.get("intersection_id", "unknown")
            }
            
            return traffic_data
            
        except Exception as e:
            logger.error(f"收集数据失败: {e}")
            return {}
    
    def _calculate_statistics(self, vehicles: List[Dict], lanes: List[Dict]) -> Dict[str, Any]:
        """计算统计信息"""
        if not vehicles:
            return {
                "vehicle_count": 0,
                "avg_speed": 0,
                "total_waiting_time": 0,
                "lane_occupancy": 0
            }
        
        try:
            speeds = [v.get("speed", 0) for v in vehicles]
            waiting_times = [v.get("waiting_time", 0) for v in vehicles]
            
            return {
                "vehicle_count": len(vehicles),
                "avg_speed": float(np.mean(speeds)),
                "max_speed": float(np.max(speeds)),
                "min_speed": float(np.min(speeds)),
                "total_waiting_time": float(np.sum(waiting_times)),
                "lane_occupancy": float(np.mean([l.get("occupancy", 0) for l in lanes if lanes])),
                "total_lanes": len(lanes)
            }
        except:
            return {}
    
    async def _flush_data_buffer(self):
        """处理数据缓冲区"""
        if not self.traffic_data_buffer:
            return
        
        try:
            # 如果有关联的边缘控制器，将数据传递过去
            if self.edge_controller and hasattr(self.edge_controller, 'process_traffic_data'):
                for data in self.traffic_data_buffer:
                    # 转换为标准消息格式
                    message = TrafficDataMessage(
                        msg_id=f"sim_{int(datetime.now().timestamp() * 1000)}",
                        msg_type="traffic_data",
                        timestamp=datetime.now(),
                        source=self.config.get("edge_id", "simulation"),
                        data=data
                    )
                    
                    # 异步处理
                    await self.edge_controller.process_traffic_data(message)
            
            # 清空缓冲区
            self.traffic_data_buffer.clear()
            
            logger.debug(f"数据缓冲区已处理，共 {len(self.traffic_data_buffer)} 条记录")
            
        except Exception as e:
            logger.error(f"处理数据缓冲区失败: {e}")
    
    async def _trigger_callbacks(self, callback_type: str, data: Any):
        """触发回调函数"""
        if callback_type not in self.callbacks:
            return
        
        for callback in self.callbacks[callback_type]:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"回调函数执行错误: {e}")
    
    # 公共接口
    def register_callback(self, callback_type: str, callback: Callable):
        """注册回调函数"""
        if callback_type in self.callbacks:
            self.callbacks[callback_type].append(callback)
            logger.debug(f"注册 {callback_type} 回调函数")
    
    def set_edge_controller(self, edge_controller):
        """设置边缘控制器"""
        self.edge_controller = edge_controller
        logger.info("设置边缘控制器引用")
    
    def get_status(self) -> Dict[str, Any]:
        """获取控制器状态"""
        return {
            "is_running": self.is_running,
            "current_step": self.current_step,
            "simulation_time": self.current_step * self.step_length,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "config": {
                "sumo_config_path": self.sumo_config_path,
                "simulation_duration": self.simulation_duration,
                "step_length": self.step_length,
                "gui_mode": self.gui_mode
            }
        }