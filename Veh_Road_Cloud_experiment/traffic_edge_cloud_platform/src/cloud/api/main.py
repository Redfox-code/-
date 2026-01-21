#!/usr/bin/env python3
"""
FastAPI主应用 - 集成WebSocket
"""

import asyncio
import sys
import os
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

# 修复Windows上的asyncio事件循环问题
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# 导入WebSocket管理器
try:
    from cloud.websocket.manage import ws_manager
    print("✅ WebSocket管理器导入成功")
except ImportError as e:
    print(f"❌ 导入WebSocket管理器失败: {e}")
    # 创建虚拟的WebSocket管理器
    class DummyWebSocketManager:
        def __init__(self):
            self.clients = {}
            self.subscriptions = {}
        
        async def start(self):
            print("⚠️  WebSocket管理器启动（虚拟模式）")
        
        async def stop(self):
            print("⚠️  WebSocket管理器停止（虚拟模式）")
        
        async def add_client(self, client_id, websocket):
            self.clients[client_id] = websocket
            self.subscriptions[client_id] = set()
            print(f"⚠️  虚拟添加客户端: {client_id}")
        
        async def remove_client(self, client_id):
            if client_id in self.clients:
                del self.clients[client_id]
            if client_id in self.subscriptions:
                del self.subscriptions[client_id]
            print(f"⚠️  虚拟移除客户端: {client_id}")
        
        async def subscribe(self, client_id, topics):
            if client_id in self.subscriptions:
                self.subscriptions[client_id].update(topics)
                print(f"⚠️  虚拟订阅: {client_id} -> {topics}")
        
        async def unsubscribe(self, client_id, topics):
            if client_id in self.subscriptions:
                for topic in topics:
                    self.subscriptions[client_id].discard(topic)
                print(f"⚠️  虚拟取消订阅: {client_id} -> {topics}")
        
        def publish(self, topic, payload):
            print(f"⚠️  虚拟发布消息: {topic} - {payload}")
        
        def get_client_count(self):
            return len(self.clients)
        
        def get_subscription_count(self):
            total = 0
            for subs in self.subscriptions.values():
                total += len(subs)
            return total
    
    ws_manager = DummyWebSocketManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理
    """
    # 启动时
    print("🚀 启动交通云控平台...")
    
    # 启动WebSocket管理器
    await ws_manager.start()
    
    # 启动定期广播任务（发送模拟数据）
    async def broadcast_simulation_data():
        import random
        while True:
            try:
                # 发布模拟交通数据
                sim_data = {
                    "vehicle_count": random.randint(5, 30),
                    "avg_speed": random.uniform(10.0, 60.0),
                    "tls_count": random.randint(1, 8),
                    "sim_time": random.uniform(0, 3600),
                    "timestamp": asyncio.get_event_loop().time()
                }
                ws_manager.publish("realtime/summary", sim_data)
                
                # 发布系统状态
                sys_status = {
                    "status": "running",
                    "connected_clients": ws_manager.get_client_count(),
                    "subscriptions": ws_manager.get_subscription_count(),
                    "timestamp": asyncio.get_event_loop().time()
                }
                ws_manager.publish("system/status", sys_status)
                
                await asyncio.sleep(2)  # 每2秒发送一次
                
            except Exception as e:
                print(f"广播任务错误: {e}")
                await asyncio.sleep(5)
    
    broadcast_task = asyncio.create_task(broadcast_simulation_data())
    
    yield
    
    # 关闭时
    print("🛑 停止交通云控平台...")
    
    # 停止广播任务
    broadcast_task.cancel()
    
    # 停止WebSocket管理器
    await ws_manager.stop()


# 创建FastAPI应用
app = FastAPI(
    title="智能交通云控平台",
    description="车-路-云一体化智能交通云控平台API",
    version="1.0.0",
    lifespan=lifespan
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 定义WebSocket端点
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket端点"""
    # 接受WebSocket连接
    await websocket.accept()
    
    # 生成客户端ID
    client_id = str(uuid.uuid4())
    
    # 将客户端添加到管理器
    await ws_manager.add_client(client_id, websocket)
    print(f"✅ WebSocket客户端已连接: {client_id}")
    
    # 发送欢迎消息
    await websocket.send_json({
        "type": "welcome",
        "client_id": client_id,
        "message": "欢迎连接到交通云控平台WebSocket服务"
    })
    
    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            print(f"收到来自 {client_id} 的消息: {data}")
            
            # 处理消息
            try:
                import json
                message = json.loads(data)
                
                # 处理订阅请求
                if message.get("op") == "subscribe":
                    topics = message.get("topics", [])
                    if isinstance(topics, str):
                        topics = [topics]
                    
                    await ws_manager.subscribe(client_id, topics)
                    
                    # 发送确认
                    await websocket.send_json({
                        "type": "subscription_confirmed",
                        "topics": topics,
                        "message": f"成功订阅 {len(topics)} 个主题"
                    })
                    
                    # 发送模拟数据（用于测试）
                    import random
                    sim_data = {
                        "type": "realtime_summary",
                        "vehicle_count": random.randint(5, 30),
                        "avg_speed": random.uniform(10.0, 60.0),
                        "tls_count": random.randint(1, 8),
                        "sim_time": random.uniform(0, 3600),
                        "timestamp": asyncio.get_event_loop().time()
                    }
                    await websocket.send_json({
                        "topic": "realtime/summary",
                        "payload": sim_data
                    })
                    
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "message": "无效的JSON格式"
                })
                
    except Exception as e:
        print(f"WebSocket连接错误: {e}")
    finally:
        # 移除客户端
        await ws_manager.remove_client(client_id)


# WebSocket状态路由
@app.get("/ws/status")
async def websocket_status():
    return {
        "status": "running",
        "client_count": ws_manager.get_client_count(),
        "subscription_count": ws_manager.get_subscription_count()
    }

# 根路由
@app.get("/")
async def root():
    """根路由"""
    return {
        "message": "智能交通云控平台API",
        "version": "1.0.0",
        "websocket_endpoint": "/ws",
        "api_docs": "/docs",
        "redoc": "/redoc"
    }

# 健康检查
@app.get("/health")
async def health_check():
    import time
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "service": "traffic_control_platform",
        "version": "1.0.0"
    }

# 系统状态
@app.get("/system/status")
async def system_status():
    import time
    return {
        "status": "running",
        "timestamp": time.time(),
        "services": {
            "api": "running",
            "websocket": "running" if ws_manager else "not_available",
            "simulation": "unknown"
        }
    }

# 测试WebSocket广播
@app.get("/api/test/websocket")
async def test_websocket():
    """测试WebSocket广播"""
    import random
    test_data = {
        "message": "WebSocket测试广播",
        "test_value": random.randint(1, 100),
        "timestamp": time.time()
    }
    
    ws_manager.publish("test", test_data)
    
    return {
        "status": "success",
        "message": "测试消息已广播",
        "data": test_data
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )