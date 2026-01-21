# cloud/websocket/manage.py
import asyncio
import json
import logging
import uuid
import threading
from typing import Dict, Set, Any, List, Optional
from fastapi import WebSocket

logger = logging.getLogger(__name__)

class WebSocketManager:
    """WebSocket管理器，负责管理连接和发布订阅"""
    
    def __init__(self):
        # 存储客户端连接: client_id -> WebSocket
        self.clients: Dict[str, WebSocket] = {}
        # 存储订阅关系: client_id -> set(topic1, topic2, ...)
        self.subscriptions: Dict[str, Set[str]] = {}
        # 消息队列
        self.message_queue: Optional[asyncio.Queue] = None
        # 广播任务
        self.broadcast_task: Optional[asyncio.Task] = None
        # 事件循环引用
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        # 线程锁
        self._lock = threading.RLock()
        
    async def start(self):
        """启动广播任务"""
        try:
            # 保存当前事件循环
            self._loop = asyncio.get_event_loop()
            
            # 创建消息队列
            if self.message_queue is None:
                self.message_queue = asyncio.Queue(maxsize=1000)
            
            # 启动广播任务
            if self.broadcast_task is None or self.broadcast_task.done():
                self.broadcast_task = asyncio.create_task(self._broadcaster())
                logger.info("✅ WebSocket广播任务已启动")
        except Exception as e:
            logger.error(f"启动WebSocket管理器失败: {e}")
    
    async def stop(self):
        """停止广播任务"""
        try:
            if self.broadcast_task:
                self.broadcast_task.cancel()
                try:
                    await self.broadcast_task
                except asyncio.CancelledError:
                    pass
                self.broadcast_task = None
            
            # 关闭所有客户端连接
            with self._lock:
                client_ids = list(self.clients.keys())
                for client_id in client_ids:
                    try:
                        await self.remove_client(client_id)
                    except:
                        pass
                    
            logger.info("🛑 WebSocket广播任务已停止")
        except Exception as e:
            logger.error(f"停止WebSocket管理器失败: {e}")
    
    async def handle_connection(self, websocket: WebSocket):
        """处理WebSocket连接（在路由中调用）"""
        await self.add_client(str(uuid.uuid4()), websocket)
    
    async def add_client(self, client_id: str, websocket: WebSocket):
        """添加客户端到管理器"""
        with self._lock:
            self.clients[client_id] = websocket
            self.subscriptions[client_id] = set()
        
        logger.info(f"✅ WebSocket客户端已添加: {client_id}")
        logger.info(f"当前客户端数: {len(self.clients)}")
    
    async def remove_client(self, client_id: str):
        """从管理器移除客户端"""
        with self._lock:
            if client_id in self.clients:
                try:
                    # 尝试关闭连接
                    await self.clients[client_id].close(code=1000)
                except Exception as e:
                    logger.debug(f"关闭WebSocket连接异常: {e}")
                finally:
                    del self.clients[client_id]
            
            if client_id in self.subscriptions:
                del self.subscriptions[client_id]
        
        logger.info(f"🛑 WebSocket客户端已移除: {client_id}")
        logger.info(f"当前客户端数: {len(self.clients)}")
    
    async def subscribe(self, client_id: str, topics: List[str]):
        """客户端订阅主题"""
        with self._lock:
            if client_id in self.subscriptions:
                self.subscriptions[client_id].update(topics)
                logger.info(f"客户端 {client_id} 订阅主题: {topics}")
    
    async def unsubscribe(self, client_id: str, topics: List[str]):
        """客户端取消订阅"""
        with self._lock:
            if client_id in self.subscriptions:
                for topic in topics:
                    self.subscriptions[client_id].discard(topic)
                logger.info(f"客户端 {client_id} 取消订阅: {topics}")
    
    def publish(self, topic: str, payload: Dict[str, Any]):
        """发布消息到主题（线程安全）"""
        if self.message_queue is None:
            logger.warning("消息队列未初始化，无法发布消息")
            return
        
        # 安全获取时间戳
        import time
        timestamp = time.time()
        try:
            if self._loop and self._loop.is_running():
                timestamp = self._loop.time()
        except Exception:
            pass
            
        message = {
            "topic": topic,
            "payload": payload,
            "timestamp": timestamp
        }
        
        try:
            # 检查是否有保存的事件循环且正在运行
            if self._loop and self._loop.is_running():
                # 从其他线程安全地发布消息到事件循环
                future = asyncio.run_coroutine_threadsafe(
                    self._safe_put_message(message),
                    self._loop
                )
                # 不等待结果，避免阻塞
            else:
                # 尝试获取当前线程的事件循环
                try:
                    loop = asyncio.get_running_loop()
                    # 如果在事件循环中，直接创建任务
                    asyncio.create_task(self._safe_put_message(message))
                except RuntimeError:
                    # 没有运行的事件循环，跳过发布
                    logger.debug(f"没有运行的事件循环，跳过发布消息到主题: {topic}")
        except Exception as e:
            logger.debug(f"发布消息失败: {e}")
    
    async def _safe_put_message(self, message: Dict):
        """安全地将消息放入队列"""
        try:
            if self.message_queue:
                await self.message_queue.put(message)
        except asyncio.QueueFull:
            logger.warning("消息队列已满，丢弃消息")
        except Exception as e:
            logger.error(f"放入消息队列失败: {e}")
    
    async def _broadcaster(self):
        """广播消息给订阅者"""
        logger.info("📡 广播器启动")
        while True:
            try:
                # 从队列获取消息
                if self.message_queue is None:
                    await asyncio.sleep(0.1)
                    continue
                    
                message = await self.message_queue.get()
                topic = message["topic"]
                payload = message["payload"]
                
                # 准备发送的消息
                message_to_send = {
                    "topic": topic,
                    "payload": payload,
                    "timestamp": asyncio.get_event_loop().time()
                }
                
                # 找到所有订阅了该主题的客户端
                tasks = []
                with self._lock:
                    # 复制客户端列表，避免在迭代时修改
                    for client_id, subscriptions in list(self.subscriptions.items()):
                        if client_id in self.clients:
                            # 检查是否订阅了该主题
                            if topic in subscriptions or "broadcast" in subscriptions:
                                websocket = self.clients[client_id]
                                tasks.append(self._send_message(client_id, websocket, message_to_send))
                
                # 为每个客户端创建发送任务
                if tasks:
                    # 使用asyncio.gather时捕获异常，避免一个失败影响其他
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                    for i, result in enumerate(results):
                        if isinstance(result, Exception):
                            logger.debug(f"发送消息失败: {result}")
                
                # 标记任务完成
                self.message_queue.task_done()
                
            except asyncio.CancelledError:
                logger.info("广播器被取消")
                break
            except Exception as e:
                logger.error(f"广播消息时发生错误: {e}")
                await asyncio.sleep(1)  # 出错时等待1秒再继续
    
    async def _send_message(self, client_id: str, websocket: WebSocket, message: Dict):
        """发送消息到WebSocket"""
        try:
            await websocket.send_json(message)
            return True
        except Exception as e:
            logger.error(f"发送消息到WebSocket {client_id} 失败: {e}")
            # 如果发送失败，移除该客户端
            await self.remove_client(client_id)
            return False
    
    def get_client_count(self) -> int:
        """获取客户端数量"""
        with self._lock:
            return len(self.clients)
    
    def get_subscription_count(self) -> int:
        """获取订阅总数"""
        with self._lock:
            total = 0
            for subs in self.subscriptions.values():
                total += len(subs)
            return total

# 全局WebSocket管理器实例
ws_manager = WebSocketManager()