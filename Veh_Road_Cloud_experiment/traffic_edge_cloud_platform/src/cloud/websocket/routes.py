# cloud/websocket/routes.py
import json
import logging
import uuid
import time
from typing import List
from fastapi import WebSocket, WebSocketDisconnect

from .manage import ws_manager

logger = logging.getLogger(__name__)


def get_current_timestamp():
    """获取当前时间戳（安全方式）"""
    try:
        if hasattr(ws_manager, '_loop') and ws_manager._loop and ws_manager._loop.is_running():
            return ws_manager._loop.time()
    except Exception:
        pass
    return time.time()


async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket端点，处理客户端连接、订阅和取消订阅
    """
    # 接受WebSocket连接
    await websocket.accept()
    
    # 生成客户端ID
    client_id = str(uuid.uuid4())
    
    try:
        # 将连接添加到管理器
        await ws_manager.add_client(client_id, websocket)
        logger.info(f"WebSocket客户端已连接: {client_id}")
        
        # 发送欢迎消息
        welcome_msg = {
            "type": "welcome",
            "client_id": client_id,
            "message": "欢迎连接到交通云控平台",
            "timestamp": get_current_timestamp()
        }
        await websocket.send_json(welcome_msg)
        logger.info(f"已发送欢迎消息给客户端 {client_id}")
        
        try:
            while True:
                # 接收客户端消息
                data = await websocket.receive_text()
                logger.info(f"收到消息 from {client_id}: {data[:100]}")
                
                try:
                    message = json.loads(data)
                    operation = message.get("op")
                    topics = message.get("topics", [])
                    
                    if isinstance(topics, str):
                        topics = [topics]
                    
                    logger.info(f"客户端 {client_id} 操作: {operation}, 主题: {topics}")
                    
                    if operation == "subscribe":
                        # 客户端订阅主题
                        await ws_manager.subscribe(client_id, topics)
                        
                        # 发送确认消息
                        response = {
                            "type": "subscription_confirmed",
                            "topics": topics,
                            "message": f"成功订阅 {len(topics)} 个主题",
                            "timestamp": get_current_timestamp()
                        }
                        await websocket.send_json(response)
                        
                        # 立即发送测试数据（用于验证）
                        if "realtime/summary" in topics:
                            logger.info(f"发送测试数据给客户端 {client_id}")
                            await websocket.send_json({
                                "topic": "realtime/summary",
                                "payload": {
                                    "vehicle_count": 15,
                                    "avg_speed": 25.5,
                                    "tls_count": 3,
                                    "sim_time": 100.2,
                                    "timestamp": get_current_timestamp(),
                                    "test": True,
                                    "message": "这是测试数据，确保WebSocket正常工作"
                                }
                            })
                        
                    elif operation == "unsubscribe":
                        # 客户端取消订阅
                        await ws_manager.unsubscribe(client_id, topics)
                        
                        # 发送确认消息
                        response = {
                            "type": "unsubscription_confirmed",
                            "topics": topics,
                            "message": f"成功取消订阅 {len(topics)} 个主题",
                            "timestamp": get_current_timestamp()
                        }
                        await websocket.send_json(response)
                        
                    elif operation == "ping":
                        # 心跳检测
                        response = {
                            "type": "pong",
                            "timestamp": message.get("timestamp")
                        }
                        await websocket.send_json(response)
                        
                    else:
                        # 未知操作
                        response = {
                            "type": "error",
                            "message": f"未知操作: {operation}",
                            "timestamp": get_current_timestamp()
                        }
                        await websocket.send_json(response)
                        
                except json.JSONDecodeError as e:
                    logger.error(f"JSON解析错误: {e}")
                    response = {
                        "type": "error",
                        "message": "无效的JSON格式"
                    }
                    await websocket.send_json(response)
                except Exception as e:
                    logger.error(f"处理WebSocket消息时发生错误: {e}")
                    response = {
                        "type": "error",
                        "message": f"服务器错误: {str(e)}"
                    }
                    await websocket.send_json(response)
                    
        except WebSocketDisconnect:
            # 客户端断开连接
            logger.info(f"客户端断开连接: {client_id}")
        except Exception as e:
            logger.error(f"WebSocket连接异常: {e}")
            
    except Exception as e:
        logger.error(f"连接WebSocket客户端失败: {e}")
        try:
            await websocket.close(code=1011, reason=str(e))
        except:
            pass
    finally:
        # 确保从管理器移除客户端
        await ws_manager.remove_client(client_id)


async def get_websocket_status():
    """获取WebSocket状态"""
    try:
        return {
            "status": "running",
            "client_count": ws_manager.get_client_count(),
            "subscription_count": ws_manager.get_subscription_count(),
            "websocket": True,
            "timestamp": get_current_timestamp()
        }
    except Exception as e:
        logger.error(f"获取WebSocket状态失败: {e}")
        return {
            "status": "error",
            "error": str(e),
            "websocket": False
        }