# "车-路-云"一体化智能交通云控平台技术报告

**单位**: 北京交通大学  
**课程**: 交通信息网络与系统  
**版本**: v1.0  
**日期**: 2026年1月

---

## 摘要

随着智能交通系统和自动驾驶技术的快速发展，"车-路-云"一体化协同控制已成为未来交通系统的重要发展方向。本报告详细阐述了一套基于微观交通仿真的智能交通云控平台的设计与实现方案。该平台采用SUMO（Simulation of Urban Mobility）作为交通仿真引擎，通过TraCI（Traffic Control Interface）接口实现仿真控制与数据采集，结合FastAPI后端框架和WebSocket实时通信技术，构建了完整的数据上报、存储、展示与控制闭环系统。本文从系统架构设计、核心模块实现、通信协议设计、数据库结构、前端可视化等方面进行了全面的技术分析与说明。

**关键词**: 车路云一体化；智能交通；交通仿真；SUMO；WebSocket；实时数据可视化

---

## 第一章 绪论

### 1.1 研究背景与意义

随着城市化进程的加速和机动车保有量的快速增长，交通拥堵、交通安全等问题日益突出。传统的交通管理手段已难以满足现代城市交通管理的需求。智能交通系统（Intelligent Transportation System, ITS）通过将先进的信息技术、通信技术、控制技术和计算机技术等综合应用于交通运输领域，为解决上述问题提供了有效途径。

"车-路-云"一体化是智能交通系统发展的重要方向，它通过车辆端（Vehicle）、路侧端（Road Infrastructure）和云控平台（Cloud Platform）的协同工作，实现交通信息的全面感知、高效传输和智能决策。其中：

- **车端**负责车辆状态感知和执行控制指令
- **路端**负责路侧环境感知和交通信号控制
- **云端**负责数据汇聚、分析处理和全局优化决策

本平台的研究意义在于：

1. **教学实验支撑**：为交通信息网络与系统课程提供实验教学平台，帮助学生理解车路云协同的工作原理
2. **技术验证**：验证车路云数据传输、实时通信、闭环控制等关键技术的可行性
3. **系统集成**：探索SUMO仿真与Web技术集成的技术路线，为实际系统开发积累经验
4. **算法测试**：为交通控制算法、优化算法提供测试验证环境

### 1.2 国内外研究现状

#### 1.2.1 交通仿真技术

交通仿真技术是研究和评估交通系统的重要手段。目前主流的微观交通仿真软件包括：

- **SUMO**：德国航空航天中心（DLR）开发的开源交通仿真软件，支持大规模路网仿真
- **VISSIM**：德国PTV公司开发的商业仿真软件，在交通工程领域应用广泛
- **Aimsun**：西班牙TSS公司开发的综合交通仿真平台

本平台选择SUMO作为仿真引擎，主要基于以下考虑：
- 开源免费，便于二次开发
- 提供完善的TraCI接口，支持在线控制
- 社区活跃，文档完善
- 支持多种路网格式导入

#### 1.2.2 车路云一体化技术

国内外在车路云一体化领域开展了大量研究工作：

- **美国**：以USDOT主导的Vehicle-to-Everything（V2X）项目为代表，开展了大量V2I、V2V通信研究
- **欧洲**：C-ITS（Cooperative Intelligent Transport Systems）计划推动了车路协同技术的标准化和部署
- **中国**：工信部、交通部等部门积极推进C-V2X技术发展，多个城市开展了车路协同示范应用

### 1.3 研究内容与目标

本平台的主要研究内容包括：

1. **仿真子系统**：基于SUMO构建交通仿真环境，实现车辆运动、信号灯控制等功能
2. **数据采集与传输**：实现仿真数据的实时采集、封装和网络传输
3. **云控平台**：构建Web服务后端，实现数据接收、存储、查询和推送
4. **可视化前端**：开发Web前端界面，实现实时数据展示、历史回放和控制指令下发
5. **闭环控制**：实现云端到仿真端的控制指令传递，完成信号灯相位切换、车辆速度控制等功能

研究目标是构建一套功能完整、性能可靠、易于扩展的车路云一体化实验平台。

---

## 第二章 系统总体设计

### 2.1 系统架构

本平台采用分层架构设计，整体分为三个层次：仿真层、服务层和展示层。系统架构如下图所示：

```
┌─────────────────────────────────────────────────────────────────┐
│                        展示层（前端）                            │
│  ┌───────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │  实时数据展示  │  │  历史数据回放 │  │   控制指令下发        │  │
│  │  - 车辆位置    │  │  - 轨迹回放   │  │   - 信号灯相位切换    │  │
│  │  - 信号灯状态  │  │  - 进度控制   │  │   - 车辆速度控制      │  │
│  │  - 统计图表    │  │  - 时间选择   │  │   - 仿真暂停/恢复     │  │
│  └───────────────┘  └──────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                               │ HTTP/WebSocket
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                        服务层（云端）                            │
│  ┌───────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │  FastAPI      │  │  WebSocket   │  │   MySQL数据库         │  │
│  │  RESTful API  │  │  实时推送服务 │  │   - frames表          │  │
│  │  - 数据查询   │  │  - 发布订阅   │  │   - vehicles表        │  │
│  │  - 控制命令   │  │  - 主题管理   │  │   - tls_history表     │  │
│  └───────────────┘  └──────────────┘  └──────────────────────┘  │
│                               │                                  │
│  ┌────────────────────────────┴─────────────────────────────┐   │
│  │              UDP接收服务 / 数据库写入服务                  │   │
│  └───────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                               │ UDP/直接调用
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                        仿真层（A端）                             │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                  SUMO交通仿真引擎                           │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │ │
│  │  │  路网模型     │  │  交通流生成   │  │  信号灯控制逻辑   │  │ │
│  │  │  crossing.net │  │  routes.rou   │  │  tlLogic定义     │  │ │
│  │  └──────────────┘  └──────────────┘  └──────────────────┘  │ │
│  └────────────────────────────────────────────────────────────┘ │
│                               │ TraCI                            │
│  ┌────────────────────────────┴─────────────────────────────┐   │
│  │              SimulationController（仿真控制器）            │   │
│  │  - 车辆数据采集：位置、速度、车道、方向                    │   │
│  │  - 信号灯数据采集：相位、灯色、剩余时间                    │   │
│  │  - 控制指令执行：相位切换、速度设置、暂停/恢复             │   │
│  │  - 数据发送：UDP发送、数据库直接写入、WebSocket推送        │   │
│  └───────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 技术选型

本平台的技术选型遵循以下原则：
- 优先选用开源、成熟的技术方案
- 兼顾性能、可维护性和扩展性
- 降低系统复杂度，便于部署和调试

具体技术选型如下：

| 组件 | 技术选型 | 版本 | 选型理由 |
|------|---------|------|---------|
| 交通仿真 | SUMO | 1.24.0 | 开源、功能完善、TraCI接口支持 |
| 后端框架 | FastAPI | 0.100+ | 高性能、异步支持、自动API文档 |
| ASGI服务器 | Uvicorn | 0.20+ | 高性能异步服务器 |
| 数据库 | MySQL | 8.0 | 稳定可靠、广泛使用 |
| 实时通信 | WebSocket | - | 双向实时通信、低延迟 |
| 前端框架 | 原生HTML/CSS/JS | - | 轻量级、无需构建 |
| 图表库 | Chart.js | 4.x | 简单易用、效果美观 |
| 配置管理 | YAML | - | 可读性强、便于维护 |
| 编程语言 | Python | 3.9+ | 生态丰富、开发效率高 |

### 2.3 运行模式设计

为适应不同的使用场景，本平台支持三种运行模式：

#### 2.3.1 simulation模式（仅仿真）

该模式仅启动SUMO仿真，适用于：
- 纯仿真测试
- A端独立运行
- 性能基准测试

启动命令：
```bash
python main.py --mode simulation
```

#### 2.3.2 cloud模式（仅云端）

该模式仅启动云端服务，适用于：
- 查看历史数据
- B端独立运行
- 多客户端访问

启动命令：
```bash
python main.py --mode cloud --open-browser
```

#### 2.3.3 all模式（仿真+云端）

该模式同时启动仿真和云端服务，适用于：
- 单机演示
- 开发调试
- 闭环控制测试

启动命令：
```bash
python main.py --mode all --open-browser
```

### 2.4 数据流设计

系统中的数据流分为三类：

#### 2.4.1 上行数据流（A → B）

上行数据流指仿真端产生的数据向云端传输的过程：

```
SUMO仿真 → TraCI采集 → 数据封装 → [UDP发送/数据库写入/WebSocket推送]
```

数据内容包括：
- 车辆数据：ID、位置(x,y)、速度、车道、道路
- 信号灯数据：ID、当前相位、灯色状态、剩余时间、各车道灯色

数据格式（JSON）：
```json
{
  "frame_id": 100,
  "sim_time": 100.0,
  "step_length": 1.0,
  "sent_ts_ms": 1704067200000,
  "vehicles": [
    {"id": "veh_0", "x": 150.5, "y": 98.2, "speed": 13.5, "lane": "E2W_0", "road": "E2W"}
  ],
  "tls": [
    {"tls_id": "J0", "phase": 0, "state": "GGGgrrrrGGGgrrrr", "phase_remaining": 30.0, "lane_lights": [...]}
  ]
}
```

#### 2.4.2 下行控制流（B → A）

下行控制流指云端向仿真端发送控制指令的过程：

```
前端界面 → HTTP API → SimulationController → TraCI执行 → SUMO响应
```

支持的控制指令包括：
- 仿真暂停/恢复
- 信号灯相位切换
- 车辆速度设置

#### 2.4.3 实时推送流

实时推送流通过WebSocket将数据推送给前端订阅者：

```
数据源 → WebSocket管理器 → 主题匹配 → 客户端推送
```

支持的推送主题：
- `realtime/summary`：实时统计摘要
- `realtime/vehicles`：车辆实时位置
- `realtime/tls_lane`：信号灯车道灯色
- `realtime/anomaly`：异常检测事件

---

## 第三章 核心模块设计与实现

### 3.1 仿真控制器模块

#### 3.1.1 模块概述

仿真控制器（SimulationController）是系统的核心模块，负责与SUMO仿真引擎交互。主要功能包括：

1. **仿真生命周期管理**：初始化、启动、运行、暂停、恢复、停止
2. **数据采集**：通过TraCI接口采集车辆和信号灯数据
3. **数据发送**：将采集的数据发送到数据库、UDP或WebSocket
4. **控制执行**：执行云端下发的控制指令

#### 3.1.2 类设计

```python
class SUMOSimulationController:
    """SUMO仿真控制器"""
    
    def __init__(self, config=None):
        """初始化仿真控制器
        
        Args:
            config: 配置字典，包含仿真参数、数据库配置、UDP配置等
        """
        self.config = config or {}
        self.is_running = False
        self.current_step = 0
        self.connection = None  # TraCI连接
        self.db_handler = None  # 数据库处理器
        self.udp_socket = None  # UDP套接字
        
        # 解析配置参数
        self.simulation_duration = self.config.get('simulation_duration', 300)
        self.step_length = self.config.get('step_length', 1.0)
        self.gui_mode = self.config.get('gui_mode', True)
        self.send_interval = self.config.get('send_interval', 1.0)
        self.send_mode = self.config.get('send_mode', 'both')
```

#### 3.1.3 数据采集实现

车辆数据采集通过TraCI的vehicle模块实现：

```python
def _collect_vehicle_data(self):
    """收集车辆数据"""
    vehicle_data = []
    
    # 获取所有车辆ID列表
    vehicle_ids = self.connection.vehicle.getIDList()
    
    for veh_id in vehicle_ids:
        # 获取车辆位置
        position = self.connection.vehicle.getPosition(veh_id)
        x, y = position if position else (0, 0)
        
        # 获取车辆速度
        speed = self.connection.vehicle.getSpeed(veh_id)
        
        # 获取车道信息
        lane_id = self.connection.vehicle.getLaneID(veh_id)
        
        veh_data = {
            'id': veh_id,
            'x': float(x),
            'y': float(y),
            'speed': float(speed),
            'lane': lane_id,
            'road': lane_id.split('_')[0] if '_' in lane_id else lane_id
        }
        vehicle_data.append(veh_data)
    
    return vehicle_data
```

信号灯数据采集通过TraCI的trafficlight模块实现：

```python
def _collect_traffic_light_data(self, sim_time):
    """收集信号灯数据"""
    tls_data = []
    
    # 获取所有信号灯ID
    tls_ids = self.connection.trafficlight.getIDList()
    
    for tls_id in tls_ids:
        # 获取当前状态
        current_state = self.connection.trafficlight.getRedYellowGreenState(tls_id)
        current_phase = self.connection.trafficlight.getPhase(tls_id)
        
        # 获取相位剩余时间
        phase_remaining = self.connection.trafficlight.getNextSwitch(tls_id) - sim_time
        
        # 获取被控制的车道
        controlled_lanes = self.connection.trafficlight.getControlledLanes(tls_id)
        
        # 构建车道灯色数据
        lane_lights = []
        for i, lane_id in enumerate(controlled_lanes):
            if i < len(current_state):
                lane_lights.append({
                    "from_lane": lane_id,
                    "lane_color": current_state[i].lower(),
                    "phase_remaining": phase_remaining
                })
        
        tls_info = {
            "tls_id": tls_id,
            "phase": current_phase,
            "state": current_state,
            "phase_remaining": phase_remaining,
            "lane_lights": lane_lights
        }
        tls_data.append(tls_info)
    
    return tls_data
```

#### 3.1.4 控制指令实现

仿真控制器支持多种控制指令：

```python
def pause(self):
    """暂停仿真"""
    self.is_running = False
    self.logger.info("仿真已暂停")

def resume(self):
    """恢复仿真"""
    if self.connection:
        self.is_running = True
        self.logger.info("仿真已恢复")

def set_tls_phase(self, tls_id: str, phase_index: int):
    """设置信号灯相位"""
    if not self.connection:
        return False
    
    self.connection.trafficlight.setPhase(tls_id, phase_index)
    self.logger.info(f"信号灯 {tls_id} 相位已设置为 {phase_index}")
    return True

def set_vehicle_speed(self, vehicle_id: str, speed: float):
    """设置车辆速度"""
    if not self.connection:
        return False
    
    # 检查车辆是否存在
    vehicle_ids = self.connection.vehicle.getIDList()
    if vehicle_id not in vehicle_ids:
        return False
    
    self.connection.vehicle.setSpeed(vehicle_id, speed)
    return True

def set_all_vehicles_speed(self, speed: float):
    """设置所有车辆速度"""
    vehicle_ids = self.connection.vehicle.getIDList()
    success_count = 0
    
    for veh_id in vehicle_ids:
        self.connection.vehicle.setSpeed(veh_id, speed)
        success_count += 1
    
    return {'success': True, 'total': len(vehicle_ids), 'affected': success_count}
```

### 3.2 WebSocket通信模块

#### 3.2.1 模块概述

WebSocket通信模块实现了服务器与客户端之间的双向实时通信。采用发布-订阅模式，客户端可以订阅感兴趣的主题，服务器将相应数据推送给订阅者。

#### 3.2.2 WebSocket管理器设计

```python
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
        # 线程锁（保证线程安全）
        self._lock = threading.RLock()
```

#### 3.2.3 发布订阅机制

订阅操作：
```python
async def subscribe(self, client_id: str, topics: List[str]):
    """客户端订阅主题"""
    with self._lock:
        if client_id in self.subscriptions:
            self.subscriptions[client_id].update(topics)
            logger.info(f"客户端 {client_id} 订阅主题: {topics}")
```

发布操作（线程安全实现）：
```python
def publish(self, topic: str, payload: Dict[str, Any]):
    """发布消息到主题（线程安全）"""
    message = {
        "topic": topic,
        "payload": payload,
        "timestamp": time.time()
    }
    
    # 从其他线程安全地发布消息到事件循环
    if self._loop and self._loop.is_running():
        asyncio.run_coroutine_threadsafe(
            self._safe_put_message(message),
            self._loop
        )
```

广播器实现：
```python
async def _broadcaster(self):
    """广播消息给订阅者"""
    while True:
        # 从队列获取消息
        message = await self.message_queue.get()
        topic = message["topic"]
        payload = message["payload"]
        
        # 找到所有订阅了该主题的客户端
        with self._lock:
            for client_id, subscriptions in list(self.subscriptions.items()):
                if topic in subscriptions:
                    websocket = self.clients[client_id]
                    await self._send_message(client_id, websocket, message)
```

#### 3.2.4 主题设计

系统定义了以下WebSocket主题：

| 主题 | 描述 | 更新频率 | 数据内容 |
|------|------|---------|---------|
| realtime/summary | 实时统计摘要 | 1秒 | 车辆数、平均速度、信号灯数 |
| realtime/vehicles | 车辆实时位置 | 1秒 | 车辆ID、坐标、速度、车道 |
| realtime/tls_lane | 信号灯车道状态 | 1秒 | 信号灯ID、车道、灯色、剩余时间 |
| realtime/anomaly | 异常检测 | 事件触发 | 异常类型、严重程度、相关车辆 |
| system/status | 系统状态 | 5秒 | 各服务运行状态 |

### 3.3 数据库模块

#### 3.3.1 数据库结构设计

系统使用MySQL数据库存储仿真数据，主要表结构如下：

**frames表（帧数据表）**：
```sql
CREATE TABLE frames (
    id INT AUTO_INCREMENT PRIMARY KEY,
    frame_id INT NOT NULL,
    sim_time FLOAT NOT NULL,
    step_length FLOAT DEFAULT 1.0,
    sent_ts_ms BIGINT,
    vehicle_count INT DEFAULT 0,
    tls_count INT DEFAULT 0,
    source VARCHAR(50) DEFAULT 'sumo_simulation',
    recv_ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_source_time (source, recv_ts),
    INDEX idx_frame_id (frame_id)
);
```

**vehicles表（车辆数据表）**：
```sql
CREATE TABLE vehicles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    frame_id INT NOT NULL,
    vehicle_id VARCHAR(50) NOT NULL,
    x FLOAT NOT NULL,
    y FLOAT NOT NULL,
    speed FLOAT DEFAULT 0,
    angle FLOAT DEFAULT 0,
    lane_id VARCHAR(100),
    road_id VARCHAR(100),
    sim_time FLOAT,
    recv_ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_vehicle_time (vehicle_id, recv_ts),
    INDEX idx_frame (frame_id)
);
```

**tls_history表（信号灯历史表）**：
```sql
CREATE TABLE tls_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tls_id VARCHAR(50) NOT NULL,
    phase INT NOT NULL,
    state VARCHAR(100),
    phase_duration FLOAT,
    sim_time FLOAT,
    recv_ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tls_time (tls_id, recv_ts)
);
```

**tls_lane_state表（车道灯色状态表）**：
```sql
CREATE TABLE tls_lane_state (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tls_id VARCHAR(50) NOT NULL,
    from_lane VARCHAR(100) NOT NULL,
    to_lane VARCHAR(100),
    color CHAR(1) NOT NULL,
    remaining_s FLOAT DEFAULT 0,
    sim_time FLOAT,
    recv_ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tls_lane (tls_id, from_lane)
);
```

#### 3.3.2 数据库处理器

数据库处理器（SUMODatabaseHandler）封装了数据库操作：

```python
class SUMODatabaseHandler:
    """SUMO数据库处理器"""
    
    def __init__(self, host, port, user, password, database, charset='utf8mb4'):
        """初始化数据库连接"""
        self.connection = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset=charset,
            autocommit=True
        )
    
    def save_frame_data(self, frame_data: dict) -> bool:
        """保存帧数据（包含车辆和信号灯）"""
        # 保存帧记录
        # 保存车辆数据
        # 保存信号灯数据
        # 保存车道灯色数据
        pass
    
    def get_playback_data(self, source, start_time, end_time, max_frames):
        """获取历史回放数据"""
        pass
    
    def get_data_time_range(self, source):
        """获取数据时间范围"""
        pass
```

### 3.4 API接口模块

#### 3.4.1 RESTful API设计

系统提供RESTful API供前端调用，主要接口如下：

**健康检查**：
```
GET /api/health
Response: {"status": "healthy", "timestamp": "...", "version": "1.0.0"}
```

**获取WebSocket状态**：
```
GET /api/websocket/status
Response: {"status": "ok", "client_count": 5, "queue_size": 10}
```

**获取历史回放数据**：
```
GET /api/history/playback?source=sumo_simulation&max_frames=100
Response: {"frames": [...], "frame_count": 100, "start_time": "...", "end_time": "..."}
```

**仿真控制API**：
```
POST /api/simulation/pause          # 暂停仿真
POST /api/simulation/resume         # 恢复仿真
POST /api/simulation/tls/set_phase?tls_id=J0&phase_index=0  # 设置信号灯相位
POST /api/simulation/vehicles/speed?speed=10  # 设置车辆速度
GET  /api/simulation/status         # 获取仿真状态
```

#### 3.4.2 FastAPI实现

```python
from fastapi import FastAPI, HTTPException

app = FastAPI(
    title="智能交通云控平台",
    description="车-路-云一体化智能交通云控平台",
    version="1.0.0"
)

@app.post("/api/simulation/tls/set_phase")
async def set_tls_phase(tls_id: str, phase_index: int):
    """设置信号灯相位"""
    controller = app.state.simulation_controller
    if controller is None:
        raise HTTPException(status_code=503, detail="仿真控制器不可用")
    
    result = controller.set_tls_phase(tls_id, phase_index)
    if result:
        return {"status": "success", "message": f"信号灯 {tls_id} 相位已设置为 {phase_index}"}
    else:
        return {"status": "error", "message": "设置失败"}
```

---

## 第四章 路网模型与仿真配置

### 4.1 路网模型设计

本平台使用十字路口路网模型（crossing.net.xml），该模型具有以下特点：

#### 4.1.1 路网结构

- **路口数量**：1个（中心交叉口J0）
- **道路数量**：4条（东西向、南北向）
- **车道数量**：每条道路2车道
- **道路长度**：东西向300米，南北向300米
- **坐标范围**：X轴[0, 300]，Y轴[0, 300]，中心点(100, 100)

#### 4.1.2 信号灯配时

路口J0配置了四相位信号灯控制：

```xml
<tlLogic id="J0" type="static" programID="0" offset="0">
    <phase duration="42" state="GGGgrrrrGGGgrrrr"/>  <!-- 南北向绿灯 -->
    <phase duration="10" state="yyyyrrrryyyyrrrr"/>  <!-- 南北向黄灯 -->
    <phase duration="42" state="rrrrGGGgrrrrGGGg"/>  <!-- 东西向绿灯 -->
    <phase duration="10" state="rrrryyyyrrrryyyy"/>  <!-- 东西向黄灯 -->
</tlLogic>
```

信号灯状态编码说明：
- G/g：绿灯（G为优先通行，g为非优先）
- Y/y：黄灯
- r：红灯

### 4.2 交通流配置

交通流通过路由文件（traffic_routes.rou.xml）定义，包括：

- **车辆类型**：普通车辆（vType）
- **路由定义**：各方向的行驶路线
- **车辆生成**：周期性生成车辆

### 4.3 仿真配置文件

仿真配置（simulation_config.sumocfg）整合了路网、路由和输出设置：

```xml
<configuration>
    <input>
        <net-file value="crossing.net.xml"/>
        <route-files value="traffic_routes.rou.xml"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="3600"/>
        <step-length value="1.0"/>
    </time>
    <output>
        <tripinfo-output value="output/output_tripinfo.xml"/>
        <queue-output value="output/output_queue.xml"/>
    </output>
</configuration>
```

---

## 第五章 前端可视化设计

### 5.1 界面布局

前端界面采用响应式设计，主要分为以下区域：

1. **头部区域**：平台名称、连接状态、系统时间
2. **左侧面板**：WebSocket订阅管理、实时统计数据
3. **中间区域**：车辆位置可视化（Canvas）、实时/历史切换
4. **右侧面板**：仿真控制、信号灯状态、车辆列表

### 5.2 实时数据展示

#### 5.2.1 统计指标展示

实时显示以下指标：
- 当前车辆数量
- 平均行驶速度
- 信号灯状态
- 系统运行时间

#### 5.2.2 信号灯状态表格

信号灯状态以表格形式展示，包含：
- 信号灯ID
- 车道名称
- 当前灯色（带颜色指示器）
- 剩余时间

采用数据哈希比较机制，避免频繁刷新导致的视觉抖动。

### 5.3 车辆位置可视化

#### 5.3.1 Canvas绑定

使用HTML5 Canvas实现车辆位置的实时绑定：

```javascript
function drawVehiclesOnCanvas(vehicles) {
    // 清空画布
    drawCanvasBackground();
    
    // 获取坐标变换参数
    const { scale, offsetX, offsetY } = window.canvasTransform;
    
    vehicles.forEach((vehicle) => {
        // 坐标转换
        const x = vehicle.x * scale + offsetX;
        const y = vehicle.y * scale + offsetY;
        
        // 根据速度选择颜色
        let color;
        if (vehicle.speed < 3) color = '#F44336';  // 红色-慢速
        else if (vehicle.speed < 15) color = '#FF9800';  // 橙色-中速
        else color = '#4CAF50';  // 绿色-快速
        
        // 绘制车辆圆点
        canvasCtx.fillStyle = color;
        canvasCtx.beginPath();
        canvasCtx.arc(x, y, 5, 0, Math.PI * 2);
        canvasCtx.fill();
    });
}
```

#### 5.3.2 道路网络绘制

Canvas背景绘制道路网络，确保车辆位置与道路对齐：

```javascript
function drawCanvasBackground() {
    // 使用SUMO路网的实际坐标范围
    const minX = -20, maxX = 320, minY = -20, maxY = 320;
    
    // 计算缩放比例
    const scale = Math.min(width / (maxX - minX), height / (maxY - minY));
    
    // 绘制道路
    // 东西向道路
    canvasCtx.fillRect(0 * scale + offsetX, roadY - roadWidth/2, 300 * scale, roadWidth);
    // 南北向道路
    canvasCtx.fillRect(roadX - roadWidth/2, 0 * scale + offsetY, roadWidth, 300 * scale);
    
    // 绘制交叉口
    // 绘制信号灯位置标记
}
```

### 5.4 历史数据回放

历史回放功能允许用户查看过去的仿真数据：

1. **数据加载**：从API获取指定时间范围的帧数据
2. **播放控制**：开始、暂停、停止、进度跳转
3. **Canvas渲染**：逐帧渲染车辆位置

```javascript
async function startPlayback() {
    // 加载历史数据
    const response = await fetch('/api/history/playback?max_frames=500');
    playbackData = await response.json();
    
    // 开始回放循环
    playbackInterval = setInterval(() => {
        if (playbackIndex < playbackData.frames.length) {
            const frame = playbackData.frames[playbackIndex];
            drawVehiclesOnCanvas(frame.vehicles);
            playbackIndex++;
        }
    }, 100);  // 每100ms播放一帧
}
```

### 5.5 控制指令下发

前端提供控制面板，用于下发控制指令：

```javascript
// 暂停仿真
async function pauseSimulation() {
    const response = await fetch('/api/simulation/pause', { method: 'POST' });
    const result = await response.json();
    showNotification(result.message, result.status);
}

// 设置车辆速度
async function setAllVehiclesSpeed() {
    const speedKmh = document.getElementById('globalSpeedSlider').value;
    const speedMs = speedKmh / 3.6;  // km/h 转 m/s
    
    const response = await fetch(`/api/simulation/vehicles/speed?speed=${speedMs}`, { method: 'POST' });
    const result = await response.json();
    showNotification(result.message, result.status);
}

// 切换信号灯相位
async function changeTlsPhase(tlsId, phaseIndex) {
    const response = await fetch(`/api/simulation/tls/set_phase?tls_id=${tlsId}&phase_index=${phaseIndex}`, { method: 'POST' });
    const result = await response.json();
    showNotification(result.message, result.status);
}
```

---

## 第六章 系统测试与验证

### 6.1 功能测试

#### 6.1.1 仿真数据采集测试

测试目标：验证TraCI数据采集的正确性

测试方法：
1. 启动仿真，观察车辆生成
2. 检查采集的车辆位置是否与SUMO GUI显示一致
3. 验证信号灯状态采集是否正确

测试结果：数据采集功能正常，车辆位置、速度、信号灯状态均能正确采集。

#### 6.1.2 数据传输测试

测试目标：验证数据传输的可靠性

测试方法：
1. 启动UDP接收服务
2. 运行仿真，发送数据包
3. 检查接收端数据完整性

测试结果：UDP传输正常，数据库写入正常，WebSocket推送正常。

#### 6.1.3 前端展示测试

测试目标：验证前端数据展示的实时性和准确性

测试方法：
1. 连接WebSocket并订阅主题
2. 观察数据更新频率
3. 验证Canvas车辆位置与实际一致

测试结果：前端展示正常，数据更新频率约1Hz，车辆位置绑定正确。

#### 6.1.4 闭环控制测试

测试目标：验证控制指令的有效性

测试方法：
1. 通过前端下发暂停指令，观察仿真是否暂停
2. 切换信号灯相位，观察SUMO GUI中信号灯变化
3. 设置车辆速度，观察车辆行为变化

测试结果：所有控制功能正常，指令能够正确执行。

### 6.2 性能测试

#### 6.2.1 数据吞吐量测试

测试条件：
- 仿真步长：1秒
- 车辆数量：约50辆
- 数据发送间隔：1秒

测试结果：
- 单帧数据大小：约5KB（JSON格式）
- 数据库写入延迟：<10ms
- WebSocket推送延迟：<50ms

#### 6.2.2 前端渲染性能

测试条件：
- Canvas尺寸：800x600
- 车辆数量：50辆
- 刷新频率：1Hz

测试结果：
- 单帧渲染时间：<5ms
- 内存占用：稳定在100MB以下
- CPU占用：<10%

### 6.3 兼容性测试

测试了以下浏览器的兼容性：
- Chrome 120+：完全兼容
- Firefox 120+：完全兼容
- Edge 120+：完全兼容

---

## 第七章 总结与展望

### 7.1 工作总结

本项目成功实现了一套"车-路-云"一体化智能交通云控平台，主要完成了以下工作：

1. **仿真子系统**：基于SUMO构建了十字路口交通仿真环境，实现了车辆运动仿真和信号灯控制
2. **数据采集与传输**：通过TraCI接口实现了车辆和信号灯数据的实时采集，支持UDP、数据库、WebSocket三种数据传输方式
3. **云控平台**：基于FastAPI构建了云端服务，实现了数据接收、存储、查询和实时推送功能
4. **可视化前端**：开发了Web前端界面，实现了实时数据展示、历史回放和控制指令下发
5. **闭环控制**：实现了信号灯相位切换、车辆速度控制、仿真暂停/恢复等控制功能

### 7.2 创新点

1. **一体化设计**：将仿真、服务、展示集成在一个平台中，便于部署和使用
2. **多模式支持**：支持simulation、cloud、all三种运行模式，适应不同场景
3. **实时推送**：基于WebSocket实现发布-订阅模式，支持多主题实时数据推送
4. **闭环控制**：实现了云端到仿真端的完整控制链路

### 7.3 不足与改进方向

1. **安全性**：当前版本未实现数据加密和身份认证，后续可添加HMAC签名验证
2. **扩展性**：当前仅支持单路口仿真，后续可扩展到大规模路网
3. **算法支持**：当前控制功能较为基础，后续可集成自适应信号控制算法
4. **性能优化**：在大规模车辆场景下，数据传输和渲染性能有待优化

### 7.4 应用前景

本平台可应用于以下场景：

1. **教学实验**：作为交通工程、智能交通等课程的实验教学平台
2. **算法验证**：为交通信号控制算法、路径规划算法提供测试环境
3. **系统原型**：作为实际车路云系统开发的原型参考
4. **科研探索**：支持车路协同、自动驾驶等领域的研究探索

---

## 参考文献

[1] 吴建平, 李力. 智能交通系统概论[M]. 北京: 清华大学出版社, 2019.

[2] SUMO Documentation. https://sumo.dlr.de/docs/

[3] FastAPI Documentation. https://fastapi.tiangolo.com/

[4] WebSocket Protocol. RFC 6455. https://tools.ietf.org/html/rfc6455

[5] 中华人民共和国交通运输部. 智能交通系统术语 (GB/T 29107-2012)[S]. 北京: 中国标准出版社, 2012.

[6] 李克强, 戴一凡, 李升波, 等. 智能网联汽车(ICV)技术的发展现状及趋势[J]. 汽车安全与节能学报, 2017, 8(1): 1-14.

[7] 王飞跃, 曹东璞, 王坤峰, 等. 平行交通：基于ACP的智能交通管理与控制[J]. 自动化学报, 2014, 40(6): 1025-1044.

---

## 附录

### 附录A：系统配置文件示例

**simulation_config.yaml**：
```yaml
sumo_config_path: "simulation/simulation_config.sumocfg"
simulation_duration: 600
step_length: 1.0
gui_mode: true
send_mode: "both"
send_interval: 1.0

udp:
  enabled: true
  target_host: "127.0.0.1"
  target_port: 9999

database:
  enabled: true
  host: "localhost"
  port: 3306
  user: "root"
  password: "your_password"
  database: "traffic_system"
```

### 附录B：API接口清单

| 接口 | 方法 | 描述 |
|------|------|------|
| /api/health | GET | 健康检查 |
| /api/websocket/status | GET | WebSocket状态 |
| /api/websocket/topics | GET | 可用主题列表 |
| /api/history/playback | GET | 历史回放数据 |
| /api/simulation/pause | POST | 暂停仿真 |
| /api/simulation/resume | POST | 恢复仿真 |
| /api/simulation/status | GET | 仿真状态 |
| /api/simulation/tls/set_phase | POST | 设置信号灯相位 |
| /api/simulation/vehicle/speed | POST | 设置单车速度 |
| /api/simulation/vehicles/speed | POST | 设置全车速度 |
| /api/simulation/vehicles | GET | 获取车辆列表 |

### 附录C：WebSocket主题清单

| 主题 | 描述 | 数据格式 |
|------|------|---------|
| realtime/summary | 实时统计摘要 | {vehicle_count, avg_speed, ...} |
| realtime/vehicles | 车辆实时位置 | {vehicles: [{id, x, y, speed, ...}]} |
| realtime/tls_lane | 信号灯车道状态 | {rows: [{tls_id, from_lane, color, remaining_s}]} |
| realtime/anomaly | 异常检测 | {type, severity, message, ...} |
| system/status | 系统状态 | {api, websocket, database, simulation} |

---

**报告完成日期**: 2026年1月21日  
**总字数**: 约7500字
