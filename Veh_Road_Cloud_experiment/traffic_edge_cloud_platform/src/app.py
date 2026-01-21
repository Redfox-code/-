# app.py - 主FastAPI应用
import asyncio
import logging
import os
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from contextlib import asynccontextmanager
from datetime import datetime, timedelta  # 添加 timedelta 导入
from typing import Optional  # 添加 Optional 导入
import json

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 导入WebSocket管理器
try:
    from cloud.websocket.manage import ws_manager
    from cloud.websocket.routes import websocket_endpoint, get_websocket_status
except ImportError as e:
    logger.error(f"导入WebSocket模块失败: {e}")
    # 创建简易版本
    from typing import Dict, Any
    
    class SimpleWSManager:
        async def start(self):
            pass
        async def stop(self):
            pass
        def get_client_count(self):
            return 0
        def get_subscription_count(self):
            return 0
    
    ws_manager = SimpleWSManager()
    
    async def websocket_endpoint(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({"type": "error", "message": "WebSocket服务未正确初始化"})
        await websocket.close()
    
    async def get_websocket_status():
        return {"status": "unavailable", "message": "WebSocket服务未正确初始化"}

# app.py 中的 lifespan 函数
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("🚀 启动智能交通云控平台...")
    
    try:
        # 启动WebSocket管理器
        await ws_manager.start()
        logger.info("✅ WebSocket管理器已启动")
        
        # 启动实时数据服务
        try:
            # 尝试导入实时服务
            from cloud.websocket.realtime_service import RealtimeService
            realtime_service = RealtimeService(ws_manager)
            await realtime_service.start()
            app.state.realtime_service = realtime_service
            logger.info("✅ 实时数据服务已启动")
        except ImportError as e:
            logger.warning(f"实时数据服务导入失败，前端将显示模拟数据: {e}")
        except Exception as e:
            logger.error(f"启动实时数据服务失败: {e}")
        
        # 启动历史数据服务
        try:
            # 尝试导入历史服务
            from cloud.websocket.historical_service import HistoricalService
            historical_service = HistoricalService(ws_manager)
            await historical_service.start()
            app.state.historical_service = historical_service
            logger.info("✅ 历史数据服务已启动")
        except ImportError as e:
            logger.warning(f"历史数据服务导入失败，前端将显示模拟数据: {e}")
        except Exception as e:
            logger.error(f"启动历史数据服务失败: {e}")
        
        logger.info("✅ 服务初始化完成")
        
    except Exception as e:
        logger.error(f"❌ 服务启动失败: {e}")
    
    yield
    
    # 关闭时清理
    logger.info("🛑 关闭智能交通云控平台...")
    try:
        # 停止实时服务
        if hasattr(app.state, 'realtime_service'):
            await app.state.realtime_service.stop()
        
        # 停止历史服务
        if hasattr(app.state, 'historical_service'):
            await app.state.historical_service.stop()
            
        # 停止WebSocket管理器
        await ws_manager.stop()
    except Exception as e:
        logger.error(f"服务关闭异常: {e}")

# 创建FastAPI应用
app = FastAPI(
    title="智能交通云控平台",
    description="车-路-云一体化智能交通云控平台",
    version="1.0.0",
    lifespan=lifespan
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 允许所有来源
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有方法
    allow_headers=["*"],  # 允许所有头部
)

# 获取项目根目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

# 创建public目录（如果不存在）
if not os.path.exists(PUBLIC_DIR):
    os.makedirs(PUBLIC_DIR)
    logger.info(f"创建public目录: {PUBLIC_DIR}")

# 挂载静态文件
if os.path.exists(PUBLIC_DIR):
    app.mount("/static", StaticFiles(directory=PUBLIC_DIR), name="static")
    logger.info(f"静态文件目录已挂载: {PUBLIC_DIR}")

# WebSocket端点
@app.websocket("/ws")
async def websocket_route(websocket: WebSocket):
    """WebSocket连接端点"""
    await websocket_endpoint(websocket)

# API端点
@app.get("/api/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0",
        "services": {
            "websocket": True,
            "api": True,
            "simulation": False
        }
    }

@app.get("/api/websocket/status")
async def websocket_status_api():
    """获取WebSocket状态"""
    return await get_websocket_status()

@app.get("/api/websocket/topics")
async def get_available_topics():
    """获取可用的WebSocket主题"""
    topics = {
        "realtime/summary": "实时摘要指标",
        "realtime/tls_lane": "信号灯车道灯色",
        "realtime/vehicles": "车辆实时位置",
        "realtime/anomaly": "异常检测",
        "history/vehicle_count_trend": "历史车辆数趋势",
        "history/speed_trend": "历史速度趋势",
        "system/status": "系统状态"
    }
    
    return {
        "available_topics": topics,
        "subscription_stats": {
            "client_count": ws_manager.get_client_count(),
            "subscription_count": ws_manager.get_subscription_count()
        }
    }

@app.post("/api/emergency-stop")
async def emergency_stop():
    """紧急停止所有服务"""
    logger.warning("⚠️ 接收到紧急停止命令")
    
    # 这里可以实现停止仿真等操作
    return {
        "status": "success",
        "message": "紧急停止命令已发送",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/system/info")
async def get_system_info():
    """获取系统信息"""
    return {
        "name": "智能交通云控平台",
        "version": "1.0.0",
        "description": "车-路-云一体化实时监控系统",
        "timestamp": datetime.now().isoformat(),
        "endpoints": {
            "api_docs": "/docs",
            "websocket": "/ws",
            "health": "/api/health",
            "web_interface": "/"
        }
    }
    
# app.py 中添加
@app.get("/api/history/playback")
async def get_playback_data(
    source: str = "sumo_simulation",
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    max_frames: int = 100
):
    """获取历史回放数据
    
    默认时间范围：从数据库中最早的数据开始到现在（符合任务书要求）
    """
    try:
        # 如果有历史服务，使用它获取数据
        if hasattr(app.state, 'historical_service'):
            service = app.state.historical_service
            
            # 如果没有提供时间，查询数据库中的时间范围
            if not start_time or not end_time:
                try:
                    # 尝试从数据库获取时间范围
                    from cloud.database.database_handler import SUMODatabaseHandler
                    db = SUMODatabaseHandler()
                    time_range = db.get_data_time_range(source)
                    
                    if time_range:
                        if not start_time:
                            start_time = time_range['min_time'].isoformat()
                            logger.info(f"使用数据库最早时间: {start_time}")
                        if not end_time:
                            end_time = time_range['max_time'].isoformat()
                            logger.info(f"使用数据库最晚时间: {end_time}")
                    else:
                        # 数据库为空，使用默认时间
                        if not start_time:
                            start_time = (datetime.now() - timedelta(hours=1)).isoformat()
                        if not end_time:
                            end_time = datetime.now().isoformat()
                    
                    db.close()
                    
                except Exception as e:
                    logger.warning(f"获取数据库时间范围失败: {e}，使用默认时间")
                    if not start_time:
                        start_time = (datetime.now() - timedelta(hours=1)).isoformat()
                    if not end_time:
                        end_time = datetime.now().isoformat()
            
            data = await service.get_playback_data(source, start_time, end_time, stride=1)
            
            # 限制返回的帧数
            if data.get("frames") and len(data["frames"]) > max_frames:
                stride = len(data["frames"]) // max_frames
                data["frames"] = data["frames"][::stride][:max_frames]
                data["frame_count"] = len(data["frames"])
                data["stride"] = stride
            
            return data
        else:
            # 返回模拟数据
            if not start_time:
                start_time = (datetime.now() - timedelta(hours=1)).isoformat()
            if not end_time:
                end_time = datetime.now().isoformat()
                
            return {
                "source": source,
                "start_time": start_time,
                "end_time": end_time,
                "frame_count": 0,
                "frames": []
            }
            
    except Exception as e:
        logger.error(f"获取回放数据失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取回放数据失败: {str(e)}")

@app.get("/api/debug/websocket")
async def debug_websocket():
    """WebSocket调试端点"""
    try:
        from cloud.websocket.manage import ws_manager
        
        client_info = []
        with ws_manager._lock:
            for client_id, websocket in ws_manager.clients.items():
                subscriptions = list(ws_manager.subscriptions.get(client_id, []))
                client_info.append({
                    "client_id": client_id,
                    "subscriptions": subscriptions,
                    "connected": True
                })
        
        # 获取消息队列状态
        queue_size = 0
        if ws_manager.message_queue:
            queue_size = ws_manager.message_queue.qsize()
        
        return {
            "status": "ok",
            "clients": client_info,
            "client_count": len(client_info),
            "queue_size": queue_size,
            "subscription_count": ws_manager.get_subscription_count(),
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"WebSocket调试失败: {e}")
        return {"status": "error", "error": str(e)}

# 仿真控制API
@app.post("/api/simulation/pause")
async def pause_simulation():
    """暂停仿真"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'pause'):
                controller.pause()
                return {"status": "success", "message": "仿真已暂停"}
            else:
                return {"status": "error", "message": "仿真控制器不支持暂停操作"}
        return {"status": "error", "message": "仿真控制器不可用，请确保使用 --mode all 启动"}
    except Exception as e:
        logger.error(f"暂停仿真失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/simulation/resume")
async def resume_simulation():
    """恢复仿真"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'resume'):
                controller.resume()
                return {"status": "success", "message": "仿真已恢复"}
            else:
                return {"status": "error", "message": "仿真控制器不支持恢复操作"}
        return {"status": "error", "message": "仿真控制器不可用，请确保使用 --mode all 启动"}
    except Exception as e:
        logger.error(f"恢复仿真失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/simulation/tls/set_phase")
async def set_tls_phase(tls_id: str, phase_index: int):
    """设置信号灯相位"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'set_tls_phase'):
                result = controller.set_tls_phase(tls_id, phase_index)
                if result:
                    return {
                        "status": "success", 
                        "message": f"信号灯 {tls_id} 相位已设置为 {phase_index}"
                    }
                else:
                    return {"status": "error", "message": f"设置信号灯 {tls_id} 相位失败"}
            else:
                return {"status": "error", "message": "仿真控制器不支持相位设置"}
        return {"status": "error", "message": "仿真控制器不可用，请确保使用 --mode all 启动"}
    except Exception as e:
        logger.error(f"设置信号灯相位失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/simulation/status")
async def get_simulation_status():
    """获取仿真状态"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            return {
                "status": "running" if controller.is_running else "paused",
                "available": True,
                "current_step": getattr(controller, 'current_step', 0),
                "sim_time": getattr(controller, 'current_step', 0) * getattr(controller, 'step_length', 1.0)
            }
        return {
            "status": "unavailable", 
            "available": False,
            "message": "仿真控制器不可用，请使用 python main.py --mode all 启动"
        }
    except Exception as e:
        logger.error(f"获取仿真状态失败: {e}")
        return {"status": "error", "available": False, "error": str(e)}

@app.get("/api/simulation/tls")
async def get_all_tls():
    """获取所有信号灯ID"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'get_all_tls_states'):
                tls_states = controller.get_all_tls_states()
                return {
                    "status": "success",
                    "tls_list": tls_states,
                    "count": len(tls_states)
                }
        return {"status": "error", "message": "仿真控制器不可用", "tls_list": []}
    except Exception as e:
        logger.error(f"获取信号灯列表失败: {e}")
        return {"status": "error", "error": str(e), "tls_list": []}

@app.get("/api/debug/controller")
async def debug_controller():
    """调试端点：检查仿真控制器状态"""
    try:
        has_attr = hasattr(app.state, 'simulation_controller')
        controller = getattr(app.state, 'simulation_controller', None)
        
        if controller is None:
            return {
                "has_simulation_controller_attr": has_attr,
                "controller_is_none": True,
                "message": "仿真控制器未注入，请确认使用 --mode all 启动",
                "all_state_attrs": [attr for attr in dir(app.state) if not attr.startswith('_')]
            }
        
        return {
            "has_simulation_controller_attr": has_attr,
            "controller_is_none": False,
            "controller_type": type(controller).__name__,
            "is_running": getattr(controller, 'is_running', 'N/A'),
            "current_step": getattr(controller, 'current_step', 'N/A'),
            "has_pause": hasattr(controller, 'pause'),
            "has_resume": hasattr(controller, 'resume'),
            "has_set_tls_phase": hasattr(controller, 'set_tls_phase'),
            "has_set_vehicle_speed": hasattr(controller, 'set_vehicle_speed'),
            "message": "仿真控制器已注入并可用"
        }
    except Exception as e:
        return {"error": str(e)}

# 车辆速度控制API
@app.post("/api/simulation/vehicle/speed")
async def set_vehicle_speed(vehicle_id: str, speed: float):
    """设置单个车辆速度
    
    Args:
        vehicle_id: 车辆ID
        speed: 目标速度 (m/s)
    """
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'set_vehicle_speed'):
                result = controller.set_vehicle_speed(vehicle_id, speed)
                if result:
                    return {
                        "status": "success",
                        "message": f"车辆 {vehicle_id} 速度已设置为 {speed:.1f} m/s ({speed*3.6:.1f} km/h)"
                    }
                else:
                    return {"status": "error", "message": f"设置车辆 {vehicle_id} 速度失败，车辆可能不存在"}
            else:
                return {"status": "error", "message": "仿真控制器不支持车辆速度设置"}
        return {"status": "error", "message": "仿真控制器不可用"}
    except Exception as e:
        logger.error(f"设置车辆速度失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/simulation/vehicles/speed")
async def set_all_vehicles_speed(speed: float):
    """设置所有车辆速度
    
    Args:
        speed: 目标速度 (m/s)
    """
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'set_all_vehicles_speed'):
                result = controller.set_all_vehicles_speed(speed)
                if result.get('success'):
                    return {
                        "status": "success",
                        "message": f"已设置 {result['affected']}/{result['total']} 辆车的速度为 {speed:.1f} m/s ({speed*3.6:.1f} km/h)",
                        "total": result['total'],
                        "affected": result['affected']
                    }
                else:
                    return {"status": "error", "message": result.get('message', '设置失败')}
            else:
                return {"status": "error", "message": "仿真控制器不支持批量车辆速度设置"}
        return {"status": "error", "message": "仿真控制器不可用"}
    except Exception as e:
        logger.error(f"设置所有车辆速度失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/simulation/vehicles")
async def get_vehicle_list():
    """获取当前车辆列表"""
    try:
        if hasattr(app.state, 'simulation_controller') and app.state.simulation_controller is not None:
            controller = app.state.simulation_controller
            if hasattr(controller, 'get_vehicle_list'):
                vehicles = controller.get_vehicle_list()
                return {
                    "status": "success",
                    "vehicles": vehicles,
                    "count": len(vehicles)
                }
        return {"status": "error", "message": "仿真控制器不可用", "vehicles": []}
    except Exception as e:
        logger.error(f"获取车辆列表失败: {e}")
        return {"status": "error", "error": str(e), "vehicles": []}

# 前端页面
@app.get("/")
async def serve_frontend():
    """提供前端页面"""
    index_path = os.path.join(PUBLIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    else:
        # 返回一个简单的前端页面
        html_content = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>智能交通云控平台</title>
            <style>
                body {
                    font-family: Arial, sans-serif;
                    margin: 0;
                    padding: 20px;
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    min-height: 100vh;
                    color: white;
                }
                .container {
                    max-width: 800px;
                    margin: 0 auto;
                    text-align: center;
                    padding: 40px;
                    background: rgba(255, 255, 255, 0.1);
                    border-radius: 15px;
                    backdrop-filter: blur(10px);
                }
                h1 {
                    font-size: 2.5rem;
                    margin-bottom: 20px;
                }
                .status {
                    padding: 15px;
                    margin: 20px 0;
                    border-radius: 10px;
                    background: rgba(0, 0, 0, 0.2);
                }
                .btn {
                    padding: 10px 20px;
                    background: #4CAF50;
                    color: white;
                    border: none;
                    border-radius: 5px;
                    cursor: pointer;
                    margin: 5px;
                }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>智能交通云控平台</h1>
                <p>车-路-云一体化实时监控系统</p>
                
                <div class="status">
                    <p>状态：<span id="status">正在连接...</span></p>
                    <p>WebSocket连接：<span id="wsStatus">未连接</span></p>
                </div>
                
                <div>
                    <button class="btn" onclick="connectWS()">连接WebSocket</button>
                    <button class="btn" onclick="checkHealth()">检查健康状态</button>
                </div>
                
                <div id="result" style="margin-top: 20px;"></div>
            </div>
            
            <script>
                let ws = null;
                
                function connectWS() {
                    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                    const wsUrl = protocol + '//' + window.location.host + '/ws';
                    
                    ws = new WebSocket(wsUrl);
                    
                    ws.onopen = function() {
                        document.getElementById('wsStatus').textContent = '已连接';
                        document.getElementById('wsStatus').style.color = '#4CAF50';
                        document.getElementById('status').textContent = '已连接到服务器';
                        
                        // 订阅主题
                        ws.send(JSON.stringify({
                            op: 'subscribe',
                            topics: ['system/status']
                        }));
                    };
                    
                    ws.onmessage = function(event) {
                        const data = JSON.parse(event.data);
                        document.getElementById('result').innerHTML = 
                            '<p>收到消息: ' + JSON.stringify(data) + '</p>';
                    };
                    
                    ws.onclose = function() {
                        document.getElementById('wsStatus').textContent = '已断开';
                        document.getElementById('wsStatus').style.color = '#f44336';
                    };
                }
                
                async function checkHealth() {
                    try {
                        const response = await fetch('/api/health');
                        const data = await response.json();
                        document.getElementById('result').innerHTML = 
                            '<p>健康状态: ' + JSON.stringify(data) + '</p>';
                    } catch (error) {
                        document.getElementById('result').innerHTML = 
                            '<p style="color: red;">检查失败: ' + error + '</p>';
                    }
                }
            </script>
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)

# 启动应用
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )