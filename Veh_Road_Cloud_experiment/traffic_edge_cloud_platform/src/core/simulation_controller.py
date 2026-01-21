#!/usr/bin/env python3
"""
simulation_controller.py - SUMO仿真控制器（修复版）
修复了信号灯数据收集和数据库保存问题
"""

import sys
import os
import time
import logging
from pathlib import Path
import socket
import json
from datetime import datetime

# 在 simulation_controller.py 开头添加
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 添加src目录到Python路径
src_dir = Path(__file__).parent.parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

# 尝试导入数据库处理器
try:
    from src.cloud.database.database_handler import SUMODatabaseHandler
    DATABASE_AVAILABLE = True
    logger = logging.getLogger(__name__)
    logger.info("成功导入 SUMODatabaseHandler")
except ImportError as e:
    # 尝试使用相对路径导入
    try:
        from cloud.database.database_handler import SUMODatabaseHandler
        DATABASE_AVAILABLE = True
        logger = logging.getLogger(__name__)
        logger.info("成功导入 SUMODatabaseHandler (相对路径)")
    except ImportError:
        DATABASE_AVAILABLE = False
        logger = logging.getLogger(__name__)
        logger.warning(f"数据库模块不可用，错误: {e}")
        logger.warning("数据库功能将不可用，请检查模块路径或安装pymysql")
        
# 尝试导入SUMO模块
try:
    import traci
    import sumolib
    SUMO_AVAILABLE = True
except ImportError:
    SUMO_AVAILABLE = False
    logging.warning("SUMO模块未安装，将无法进行仿真")


class SUMOSimulationController:
    """SUMO仿真控制器（修复版）"""
    
    def __init__(self, config=None):
        """初始化仿真控制器"""
        self.logger = logging.getLogger(__name__)
        self.config = config or {}
        self.is_running = False
        self.current_step = 0
        self.connection = None
        self.db_handler = None
        self.udp_socket = None
        self.last_frame_id = 0  # 用于生成帧ID
        
        # 从配置中提取SUMO配置路径
        self.sumo_config_path = self._get_sumo_config_path()
        
        # 解析其他配置
        self.simulation_duration = self.config.get('simulation_duration', 300)
        self.step_length = self.config.get('step_length', 1.0)
        self.gui_mode = self.config.get('gui_mode', True)
        self.send_interval = self.config.get('send_interval', 1.0)
        self.send_mode = self.config.get('send_mode', 'both')
        self.output_dir = Path(self.config.get('output_dir', 'output/simulation'))
        
        # 设置UDP
        udp_config = self.config.get('udp', {})
        self.udp_enabled = udp_config.get('enabled', False)
        self.udp_host = udp_config.get('target_host', '127.0.0.1')
        self.udp_port = udp_config.get('target_port', 9999)
        
        # 初始化数据库连接
        self._init_database()
        
        self.logger.info("SUMO仿真控制器初始化完成")
    
    def _get_sumo_config_path(self):
        """获取SUMO配置文件路径"""
        # 从配置中获取路径
        sumo_config = self.config.get('sumo_config_path', '')
        
        if not sumo_config:
            # 如果没有配置，使用默认路径
            project_root = Path(__file__).parent.parent.parent
            default_path = project_root / "simulation" / "simulation_config.sumocfg"
            self.logger.info(f"使用默认SUMO配置文件路径: {default_path}")
            return default_path
        
        # 将路径转换为Path对象
        config_path = Path(sumo_config)
        
        # 如果不是绝对路径，转换为相对于项目根目录的路径
        if not config_path.is_absolute():
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / config_path
        
        self.logger.info(f"SUMO配置文件路径: {config_path}")
        return config_path
    
    def _init_database(self):
        """初始化数据库连接"""
        try:
            if DATABASE_AVAILABLE:
                db_config = self.config.get('database', {})
                if db_config.get('enabled', True):
                    # 从配置中提取数据库连接信息
                    db_params = {
                        'host': db_config.get('host', 'localhost'),
                        'port': db_config.get('port', 3306),
                        'user': db_config.get('user', 'root'),
                        'password': db_config.get('password', '123456zz'),
                        'database': db_config.get('database', 'traffic_system'),
                        'charset': 'utf8mb4'
                    }
                    self.db_handler = SUMODatabaseHandler(**db_params)
                    self.logger.info("数据库处理器初始化成功")
                else:
                    self.logger.info("数据库功能已禁用")
            else:
                self.logger.warning("数据库模块不可用")
        except Exception as e:
            self.logger.error(f"初始化数据库失败: {e}")
    
    def _init_udp(self):
        """初始化UDP连接"""
        if self.udp_enabled:
            try:
                self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.logger.info(f"UDP发送器已连接到 {self.udp_host}:{self.udp_port}")
                return True
            except Exception as e:
                self.logger.error(f"UDP连接失败: {e}")
                return False
        return True
    
    def initialize(self):
        """初始化仿真"""
        self.logger.info("初始化SUMO仿真控制器...")
        
        # 检查SUMO配置文件是否存在
        if not self.sumo_config_path.exists():
            self.logger.error(f"SUMO配置文件不存在: {self.sumo_config_path}")
            return False
        
        # 初始化UDP
        if not self._init_udp():
            self.logger.warning("UDP初始化失败，将继续使用其他方式")
        
        self.logger.info("仿真控制器初始化完成")
        return True
    
    def start(self):
        """启动仿真"""
        if not SUMO_AVAILABLE:
            self.logger.error("SUMO模块未安装，无法启动仿真")
            return False
        
        try:
            # 设置SUMO命令
            sumo_binary = "sumo-gui" if self.gui_mode else "sumo"
            sumo_cmd = [sumo_binary, "-c", str(self.sumo_config_path)]
            
            # 启动SUMO仿真
            traci.start(sumo_cmd)
            self.connection = traci
            
            self.is_running = True
            self.current_step = 0
            
            self.logger.info(f"SUMO仿真已启动 (GUI: {self.gui_mode})")
            return True
            
        except Exception as e:
            self.logger.error(f"启动SUMO仿真失败: {e}")
            return False
    
    def run_step(self):
        """执行一个仿真步"""
        if not self.is_running or not self.connection:
            return False
        
        try:
            # 执行一个仿真步
            self.connection.simulationStep()
            self.current_step += 1
            
            # 获取当前仿真时间
            sim_time = self.connection.simulation.getTime()
            
            # 每隔一段时间发送数据
            if sim_time % self.send_interval < self.step_length:
                self._collect_and_send_data(sim_time)
            
            # 检查是否达到仿真时长
            if sim_time >= self.simulation_duration:
                self.logger.info(f"仿真已达到最大时长: {sim_time}/{self.simulation_duration}")
                return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"执行仿真步失败: {e}")
            return False
    
    def _collect_traffic_light_data(self, sim_time):
        """
        收集信号灯数据
        
        Args:
            sim_time: 仿真时间
            
        Returns:
            信号灯数据列表
        """
        tls_data = []
        
        try:
            # 获取所有信号灯ID
            tls_ids = self.connection.trafficlight.getIDList()
            
            for tls_id in tls_ids:
                try:
                    # 获取信号灯当前状态
                    current_state = self.connection.trafficlight.getRedYellowGreenState(tls_id)
                    current_phase = self.connection.trafficlight.getPhase(tls_id)
                    
                    # 获取相位持续时间
                    try:
                        phase_duration = self.connection.trafficlight.getPhaseDuration(tls_id)
                        # 获取信号灯程序
                        program = self.connection.trafficlight.getProgram(tls_id)
                        # 获取当前相位剩余时间
                        try:
                            # 尝试获取剩余时间
                            phase_remaining = self.connection.trafficlight.getNextSwitch(tls_id) - sim_time
                        except:
                            # 如果无法获取，使用相位持续时间
                            phase_remaining = phase_duration
                    except:
                        # 如果无法获取相位信息，设置默认值
                        phase_duration = 30.0
                        phase_remaining = 30.0
                    
                    # 获取被控制的车道
                    try:
                        controlled_lanes = self.connection.trafficlight.getControlledLanes(tls_id)
                    except:
                        controlled_lanes = []
                    
                    # 构建车道灯色数据
                    lane_lights = []
                    for i, lane_id in enumerate(controlled_lanes):
                        if i < len(current_state):
                            # 转换灯色字符：r=红, g=绿, y=黄
                            state_char = current_state[i].lower()
                            if state_char in ['g', 'y', 'r']:
                                lane_color = state_char
                            elif state_char == 'g':  # SUMO中的大写G
                                lane_color = 'g'
                            elif state_char == 'y':
                                lane_color = 'y'
                            else:
                                lane_color = 'r'  # 默认红色
                            
                            lane_lights.append({
                                "from_lane": lane_id,
                                "lane_color": lane_color,
                                "phase_remaining": phase_remaining
                            })
                    
                    # 构建信号灯数据
                    tls_info = {
                        "tls_id": tls_id,
                        "phase": current_phase,
                        "state": current_state,
                        "phase_remaining": phase_remaining,
                        "lane_lights": lane_lights
                    }
                    
                    tls_data.append(tls_info)
                    
                except Exception as e:
                    self.logger.warning(f"获取信号灯 {tls_id} 数据失败: {e}")
                    continue
            
        except Exception as e:
            self.logger.error(f"收集信号灯数据失败: {e}")
        
        return tls_data
    
    def _collect_vehicle_data(self):
        """
        收集车辆数据
        
        Returns:
            车辆数据列表
        """
        vehicle_data = []
        
        try:
            # 收集车辆数据
            vehicle_ids = self.connection.vehicle.getIDList()
            
            for veh_id in vehicle_ids:
                try:
                    # 获取车辆位置
                    position = self.connection.vehicle.getPosition(veh_id)
                    x, y = position if position else (0, 0)
                    
                    # 获取车辆速度
                    speed = self.connection.vehicle.getSpeed(veh_id)
                    
                    # 获取车道和道路信息
                    lane_id = self.connection.vehicle.getLaneID(veh_id)
                    
                    # 从车道ID提取道路ID（通常道路ID是车道ID的一部分）
                    road_id = lane_id
                    if '_' in lane_id:
                        road_id = lane_id.split('_')[0]
                    
                    veh_data = {
                        'id': veh_id,
                        'x': float(x),
                        'y': float(y),
                        'speed': float(speed),
                        'lane': lane_id,
                        'road': road_id
                    }
                    vehicle_data.append(veh_data)
                    
                except Exception as e:
                    self.logger.debug(f"获取车辆 {veh_id} 数据失败: {e}")
                    continue
                    
        except Exception as e:
            self.logger.error(f"收集车辆数据失败: {e}")
        
        return vehicle_data
    
    def _collect_and_send_data(self, sim_time):
        """收集并发送数据到数据库、WebSocket 和 UDP"""
        try:
            # 收集车辆数据
            vehicle_data = self._collect_vehicle_data()
            
            # 收集信号灯数据
            tls_data = self._collect_traffic_light_data(sim_time)
            
            # 生成帧ID
            frame_id = self.current_step
            
            # 构建完整的帧数据
            frame_data = {
                "frame_id": frame_id,
                "sim_time": float(sim_time),
                "step_length": float(self.step_length),
                "sent_ts_ms": int(time.time() * 1000),
                "vehicles": vehicle_data,
                "tls": tls_data,
            }
            
            # 发送数据到数据库（使用新的save_frame_data方法）
            if self.db_handler and self.send_mode in ["both", "database"]:
                try:
                    # 先保存帧数据
                    success = self.db_handler.save_frame_data(frame_data)
                    
                    if success:
                        # 然后更新非活跃车辆状态
                        active_vehicle_ids = [veh["id"] for veh in vehicle_data]
                        self.db_handler.update_inactive_vehicles(active_vehicle_ids, float(sim_time))
                        
                        self.logger.debug(
                            f"✓ 帧 {frame_id} 数据保存到数据库成功: {len(vehicle_data)} 辆车, {len(tls_data)} 个信号灯"
                        )
                    else:
                        self.logger.error(f"✗ 帧 {frame_id} 数据保存到数据库失败")
                except Exception as e:  # noqa: BLE001
                    self.logger.error(f"保存数据到数据库失败: {e}")
                    # 如果save_frame_data失败，尝试使用旧的save_vehicle_data方法
                    try:
                        self.db_handler.save_vehicle_data(vehicle_data, float(sim_time), frame_id)
                        self.logger.debug(f"使用旧方法保存车辆数据成功: {len(vehicle_data)} 辆车")
                    except Exception as e2:  # noqa: BLE001
                        self.logger.error(f"旧方法也失败: {e2}")
            
            # 直接通过 WebSocket 推送仿真实时数据（供前端实时订阅）
            try:
                from cloud.websocket.manage import ws_manager  # 延迟导入，避免纯仿真模式报错
                
                # 1. 实时摘要
                speeds = [v.get("speed", 0.0) for v in vehicle_data if v.get("speed") is not None]
                avg_speed = sum(speeds) / len(speeds) if speeds else 0.0
                tls_count = len(tls_data)
                summary_payload = {
                    "timestamp": time.time(),
                    "sim_time": float(sim_time),
                    "vehicle_count": len(vehicle_data),
                    "active_vehicles": len(vehicle_data),
                    "average_speed": avg_speed,
                    "avg_speed": avg_speed,
                    "traffic_lights": tls_count,
                    "tls_count": tls_count,
                    "last_update": datetime.now().isoformat(),
                    "source": "sumo_simulation",
                    "test": False,
                }
                ws_manager.publish("realtime/summary", summary_payload)
                
                # 2. 实时车辆位置
                vehicles_payload = {
                    "timestamp": time.time(),
                    "vehicle_count": len(vehicle_data),
                    "vehicles": vehicle_data[:50],
                    "source": "sumo_simulation",
                }
                ws_manager.publish("realtime/vehicles", vehicles_payload)
                
                # 3. 车道灯色（信号灯车道状态）
                lane_rows = []
                for tls in tls_data:
                    tls_id = tls.get("tls_id")
                    lane_lights = tls.get("lane_lights", []) or []
                    for lane in lane_lights:
                        color_char = (lane.get("lane_color") or "g").upper()
                        # 映射为前端使用的 G/Y/R
                        if color_char not in {"G", "Y", "R"}:
                            color_char = "R"
                        lane_rows.append(
                            {
                                "tls_id": tls_id,
                                "from_lane": lane.get("from_lane"),
                                "color": color_char,
                                "remaining_s": float(lane.get("phase_remaining", 0.0)),
                            }
                        )
                if lane_rows:
                    tls_lane_payload = {
                        "timestamp": time.time(),
                        "lane_states": lane_rows,
                        "rows": lane_rows,
                        "source": "sumo_simulation",
                    }
                    ws_manager.publish("realtime/tls_lane", tls_lane_payload)
            except Exception as e:  # noqa: BLE001
                # WebSocket 发布失败不影响仿真主流程
                self.logger.debug(f"通过WebSocket发布实时数据失败: {e}")
            
            # 发送数据到UDP（可选，保持原有功能）
            if self.udp_socket and self.send_mode in ["both", "udp"]:
                try:
                    data_packet = {
                        "timestamp": time.time(),
                        "sim_time": sim_time,
                        "vehicle_count": len(vehicle_data),
                        "tls_count": len(tls_data),
                        "vehicles": vehicle_data,
                        "tls": tls_data,
                    }
                    message = json.dumps(data_packet).encode("utf-8")
                    self.udp_socket.sendto(message, (self.udp_host, self.udp_port))
                    self.logger.debug(
                        f"数据发送到UDP成功: {len(vehicle_data)} 辆车, {len(tls_data)} 个信号灯"
                    )
                except Exception as e:  # noqa: BLE001
                    self.logger.error(f"发送数据到UDP失败: {e}")
            
            # 每隔一段时间记录日志
            if sim_time % 10 < self.step_length:
                self.logger.info(
                    f"仿真时间: {sim_time:.1f}s, 帧: {frame_id}, 车辆: {len(vehicle_data)}, 信号灯: {len(tls_data)}"
                )
        except Exception as e:  # noqa: BLE001
            self.logger.error(f"收集和发送数据失败: {e}")
    
    def stop(self):
        """停止仿真"""
        if self.connection:
            try:
                self.connection.close()
                self.logger.info("SUMO连接已关闭")
            except:
                pass
        
        if self.udp_socket:
            self.udp_socket.close()
        
        if self.db_handler:
            try:
                # 获取数据库统计信息
                stats = self.db_handler.get_database_stats()
                self.logger.info(f"数据库统计: {stats}")
                
                self.db_handler.close()
            except:
                pass
        
        self.is_running = False
        self.logger.info("仿真已停止")
    
    def pause(self):
        """暂停仿真（停止执行但保持连接）"""
        self.is_running = False
        self.logger.info("仿真已暂停")
    
    def resume(self):
        """恢复仿真"""
        if self.connection:
            self.is_running = True
            self.logger.info("仿真已恢复")
        else:
            self.logger.error("无法恢复，SUMO连接不存在")
    
    def set_tls_phase(self, tls_id: str, phase_index: int):
        """设置信号灯相位"""
        if not self.connection:
            self.logger.error("无法设置信号灯相位，SUMO连接不存在")
            return False
        
        try:
            self.connection.trafficlight.setPhase(tls_id, phase_index)
            self.logger.info(f"信号灯 {tls_id} 相位已设置为 {phase_index}")
            return True
        except Exception as e:
            self.logger.error(f"设置信号灯相位失败: {e}")
            return False
    
    def get_all_tls_states(self):
        """获取所有信号灯的当前状态"""
        if not self.connection:
            return []
        
        tls_states = []
        try:
            tls_ids = self.connection.trafficlight.getIDList()
            for tls_id in tls_ids:
                state = self.connection.trafficlight.getRedYellowGreenState(tls_id)
                phase = self.connection.trafficlight.getPhase(tls_id)
                tls_states.append({
                    'tls_id': tls_id,
                    'state': state,
                    'phase': phase
                })
        except Exception as e:
            self.logger.error(f"获取信号灯状态失败: {e}")
        
        return tls_states
    
    def get_status(self):
        """获取仿真状态"""
        return {
            'running': self.is_running,
            'current_step': self.current_step,
            'simulation_duration': self.simulation_duration,
            'sumo_config': str(self.sumo_config_path)
        }
    
    def set_vehicle_speed(self, vehicle_id: str, speed: float):
        """设置车辆速度
        
        Args:
            vehicle_id: 车辆ID
            speed: 目标速度 (m/s)
            
        Returns:
            bool: 是否成功
        """
        if not self.connection:
            self.logger.error("无法设置车辆速度，SUMO连接不存在")
            return False
        
        try:
            # 检查车辆是否存在
            vehicle_ids = self.connection.vehicle.getIDList()
            if vehicle_id not in vehicle_ids:
                self.logger.error(f"车辆 {vehicle_id} 不存在")
                return False
            
            # 设置车辆速度
            self.connection.vehicle.setSpeed(vehicle_id, speed)
            self.logger.info(f"车辆 {vehicle_id} 速度已设置为 {speed:.1f} m/s")
            return True
        except Exception as e:
            self.logger.error(f"设置车辆速度失败: {e}")
            return False
    
    def set_all_vehicles_speed(self, speed: float):
        """设置所有车辆的速度
        
        Args:
            speed: 目标速度 (m/s)
            
        Returns:
            dict: 操作结果
        """
        if not self.connection:
            self.logger.error("无法设置车辆速度，SUMO连接不存在")
            return {'success': False, 'message': 'SUMO连接不存在'}
        
        try:
            vehicle_ids = self.connection.vehicle.getIDList()
            success_count = 0
            
            for veh_id in vehicle_ids:
                try:
                    self.connection.vehicle.setSpeed(veh_id, speed)
                    success_count += 1
                except Exception:
                    pass
            
            self.logger.info(f"已设置 {success_count}/{len(vehicle_ids)} 辆车的速度为 {speed:.1f} m/s")
            return {
                'success': True,
                'total': len(vehicle_ids),
                'affected': success_count,
                'speed': speed
            }
        except Exception as e:
            self.logger.error(f"设置所有车辆速度失败: {e}")
            return {'success': False, 'message': str(e)}
    
    def get_vehicle_list(self):
        """获取当前所有车辆列表
        
        Returns:
            list: 车辆ID列表
        """
        if not self.connection:
            return []
        
        try:
            return list(self.connection.vehicle.getIDList())
        except Exception as e:
            self.logger.error(f"获取车辆列表失败: {e}")
            return []


# 测试函数
def test_simulation():
    """测试仿真控制器"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("测试SUMO仿真控制器...")
    
    # 配置
    config = {
        'sumo_config_path': 'simulation/simulation_config.sumocfg',
        'simulation_duration': 60,  # 60秒
        'step_length': 1.0,
        'gui_mode': False,  # 非GUI模式
        'send_interval': 1.0,
        'send_mode': 'database',
        'database': {
            'enabled': True,
            'host': 'localhost',
            'port': 3306,
            'user': 'root',
            'password': '123456zz',
            'database': 'traffic_system'
        },
        'udp': {
            'enabled': False
        }
    }
    
    # 创建仿真控制器
    controller = SUMOSimulationController(config)
    
    if not controller.initialize():
        print("初始化失败")
        return
    
    # 启动仿真
    if not controller.start():
        print("启动仿真失败")
        return
    
    print("仿真运行中...")
    
    try:
        # 运行仿真
        while controller.run_step():
            time.sleep(0.1)  # 减慢仿真速度，便于观察
            
        print("仿真完成")
        
    except KeyboardInterrupt:
        print("用户中断仿真")
    except Exception as e:
        print(f"仿真错误: {e}")
    finally:
        # 停止仿真
        controller.stop()
        
        # 获取数据库统计
        if controller.db_handler:
            stats = controller.db_handler.get_database_stats()
            print("\n数据库统计:")
            for key, value in stats.items():
                print(f"  {key}: {value}")
        
        print("测试完成")


if __name__ == "__main__":
    test_simulation()