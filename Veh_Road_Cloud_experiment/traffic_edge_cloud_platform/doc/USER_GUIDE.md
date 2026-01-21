# 车-路-云一体化智能交通云控平台 - 使用指南

**版本**: v1.0  
**更新时间**: 2026-01-10  
**北京交通大学 - 交通信息网络与系统实验平台**

---

## 📑 目录

1. [快速开始](#快速开始)
2. [系统架构](#系统架构)
3. [安装配置](#安装配置)
4. [运行模式](#运行模式)
5. [功能说明](#功能说明)
6. [常见问题](#常见问题)
7. [API文档](#api文档)

---

## 🚀 快速开始

### 最小启动流程

```bash
# 1. 启动数据库（MySQL）
# 确保MySQL服务已启动，并运行初始化脚本
python scripts/init_database.py

# 2. 启动云端服务（B端）
python -m src.main --mode cloud --open-browser

# 3. 启动UDP接收服务（B端，可选）
python -m src.edge.udp_receiver --port 9999

# 4. 启动仿真（A端）
python -m src.main --mode simulation

# 或者：同时启动仿真和云端（单机all模式）
python -m src.main --mode all --open-browser
```

### 快速验证

1. 打开浏览器访问 `http://localhost:8001`
2. 在订阅面板勾选主题（如 `realtime/summary`）
3. 点击"开始订阅"按钮
4. 观察实时数据流显示
5. 点击"历史数据回放"测试回放功能

---

## 🏗️ 系统架构

### 整体架构图

```
┌─────────────────────────────────────────────────────────────┐
│                         云端（B端）                          │
│  ┌───────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │  FastAPI     │  │  WebSocket   │  │   MySQL数据库    │  │
│  │  HTTP API    │  │  实时推送     │  │  frames/vehicles │  │
│  └───────────────┘  └──────────────┘  └──────────────────┘  │
│         ↑                  ↑                    ↑            │
│         │                  │                    │            │
│  ┌──────┴──────────────────┴────────────────────┴──────┐    │
│  │          UDP接收服务（端口9999）                    │    │
│  └────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
                             ↑ UDP数据包
                             │
┌─────────────────────────────────────────────────────────────┐
│                        仿真端（A端）                         │
│  ┌────────────────────────────────────────────────────────┐ │
│  │              SUMO仿真 + TraCI控制                       │ │
│  │  ┌──────────┐  ┌──────────┐  ┌───────────────────┐    │ │
│  │  │ 路网模型 │  │ 交通流   │  │  信号灯控制       │    │ │
│  │  └──────────┘  └──────────┘  └───────────────────┘    │ │
│  └────────────────────────────────────────────────────────┘ │
│                             ↓                                │
│  ┌────────────────────────────────────────────────────────┐ │
│  │          SimulationController（数据采集）              │ │
│  │  - 采集车辆位置/速度/车道                              │ │
│  │  - 采集信号灯状态/相位                                │ │
│  │  - UDP发送 + 数据库保存                               │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

### 数据流

1. **上行数据流**（A → B）:
   - SUMO仿真 → TraCI采集 → JSON封装 → UDP发送 → B端接收 → 数据库存储

2. **下行控制流**（B → A）:
   - 前端界面 → HTTP API → SimulationController → TraCI执行 → SUMO响应

3. **实时推送流**:
   - 数据库查询 → RealtimeService → WebSocket → 前端订阅者

---

## ⚙️ 安装配置

### 1. 环境准备

#### 必需软件
- **Python**: 3.8+ (建议使用Anaconda)
- **SUMO**: 1.8.0+ (含 sumo-gui)
- **MySQL**: 5.7+ 或 8.0+
- **操作系统**: Windows 10/11 或 Linux

#### Python依赖

```bash
# 创建虚拟环境（推荐）
conda create -n traffic_platform python=3.9
conda activate traffic_platform

# 安装依赖
pip install -r requirements.txt

# 主要依赖包
pip install fastapi uvicorn websockets pymysql pyyaml traci sumolib
```

### 2. 数据库配置

#### 修改配置文件

编辑 `config/database_config.yaml`:

```yaml
host: "localhost"
port: 3306
user: "root"
password: "your_password"  # 修改为你的密码
database: "traffic_system"
```

#### 初始化数据库

```bash
# 方式1：使用Python脚本
python scripts/init_database.py

# 方式2：手动导入SQL
mysql -u root -p < scripts/traffic_system1.sql
```

### 3. 仿真配置

编辑 `config/simulation_config.yaml`:

```yaml
# SUMO配置
sumo_config_path: "simulation\\simulation_config.sumocfg"
simulation_duration: 600  # 仿真时长（秒）
step_length: 1.0          # 步长（秒）
gui_mode: true            # 是否显示GUI

# 数据发送配置
send_mode: "both"         # none, database, udp, both
send_interval: 1.0        # 发送间隔（秒）

# UDP配置
udp:
  enabled: true
  target_host: "127.0.0.1"  # B端地址
  target_port: 9999          # B端UDP端口

# 数据库配置（同database_config.yaml）
database:
  enabled: true
  host: "localhost"
  port: 3306
  user: "root"
  password: "your_password"
  database: "traffic_system"
```

### 4. 网络配置（A/B分离部署）

如果A端和B端在不同机器：

1. **确保网络互通**:
   ```bash
   # 在B端查看IP地址
   ipconfig  # Windows
   ifconfig  # Linux
   
   # 在A端测试连通性
   ping <B端IP>
   ```

2. **修改A端配置**:
   ```yaml
   # config/simulation_config.yaml
   udp:
     target_host: "<B端IP地址>"  # 改为B端实际IP
     target_port: 9999
   ```

3. **防火墙设置**:
   - Windows: 允许9999端口（UDP）和8001端口（TCP）
   - Linux: `sudo ufw allow 9999/udp` 和 `sudo ufw allow 8001/tcp`

---

## 🎮 运行模式

### 模式1：simulation（仅仿真）

**用途**: 仅运行SUMO仿真，采集数据并发送

```bash
python -m src.main --mode simulation
```

**特点**:
- 启动SUMO仿真（GUI或非GUI）
- 通过TraCI采集车辆和信号灯数据
- 数据发送到数据库和/或UDP
- 不提供Web界面和API服务

**适用场景**:
- A端独立运行
- 性能测试（无GUI: `--no-gui`）
- 数据采集专用

### 模式2：cloud（仅云端）

**用途**: 仅运行云端服务（API + WebSocket + 前端）

```bash
python -m src.main --mode cloud --open-browser
```

**特点**:
- 启动FastAPI服务器（端口8001）
- 启动WebSocket实时推送服务
- 提供前端可视化界面
- 提供历史数据查询API
- 不运行SUMO仿真

**适用场景**:
- B端独立运行
- 查看历史数据
- 多客户端访问

**访问地址**:
- 前端界面: `http://localhost:8001`
- API文档: `http://localhost:8001/docs`
- WebSocket: `ws://localhost:8001/ws`

### 模式3：all（仿真+云端）

**用途**: 单机同时运行仿真和云端服务

```bash
python -m src.main --mode all --open-browser
```

**特点**:
- 先启动云端服务
- 再启动SUMO仿真
- SimulationController自动注入到app.state
- 支持实时控制API（暂停/恢复/改变信号灯）
- 自动打开浏览器（`--open-browser`）

**适用场景**:
- 快速演示
- 开发调试
- 单机实验

**注意**:
- 资源占用较高（SUMO GUI + 后端服务）
- 推荐配置: 8GB+ 内存，4核+ CPU

### UDP接收服务（独立运行）

**用途**: B端接收A端发送的UDP数据包

```bash
python -m src.edge.udp_receiver --port 9999
```

**特点**:
- 监听UDP端口（默认9999）
- 自动解析JSON数据
- 检测丢包、重复帧、乱序
- 保存到数据库
- 实时统计（接收速率、丢包率）

**参数**:
```bash
--host 0.0.0.0          # 监听地址（默认：所有网卡）
--port 9999             # 监听端口（默认：9999）
--buffer 65536          # 缓冲区大小（默认：64KB）
--log-level INFO        # 日志级别
```

**统计信息**:
- 总接收帧数
- 成功解析/保存帧数
- 接收速率（帧/秒）
- 丢包率（%）
- 重复帧/乱序帧数量

---

## 🎯 功能说明

### 1. 实时数据订阅

#### 可用主题 (Topics)

| Topic | 描述 | 更新频率 | 数据格式 |
|-------|------|---------|---------|
| `realtime/summary` | 实时统计摘要 | 1s | {vehicle_count, avg_speed, active_tls} |
| `realtime/tls_lane` | 信号灯车道状态 | 1s | {rows: [{tls_id, from_lane, color, remaining_s}]} |
| `realtime/vehicles` | 车辆实时位置 | 1s | {vehicles: [{id, x, y, speed, angle}]} |
| `realtime/anomaly` | 异常检测 | 事件触发 | {type, severity, message, vehicles} |
| `history/vehicle_count_trend` | 历史车辆数趋势 | 按需 | {points: [{timestamp, value}]} |
| `history/speed_trend` | 历史速度趋势 | 按需 | {points: [{timestamp, value}]} |
| `system/status` | 系统状态 | 5s | {api, websocket, database, simulation} |

#### 前端订阅方式

```javascript
// 连接WebSocket
const ws = new WebSocket('ws://localhost:8001/ws');

// 订阅主题
ws.send(JSON.stringify({
    op: 'subscribe',
    topics: ['realtime/summary', 'realtime/vehicles']
}));

// 接收消息
ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    console.log('Topic:', data.topic);
    console.log('Data:', data);
};

// 取消订阅
ws.send(JSON.stringify({
    op: 'unsubscribe',
    topics: ['realtime/summary']
}));
```

### 2. 历史数据回放

#### API调用

```bash
# 获取历史回放数据
curl "http://localhost:8001/api/history/playback?source=sumo_simulation&max_frames=100"

# 指定时间范围
curl "http://localhost:8001/api/history/playback?start_time=2026-01-10T10:00:00&end_time=2026-01-10T11:00:00"
```

#### 前端操作

1. 点击"历史数据回放"卡片
2. （可选）设置时间范围，默认为"从开始到现在"
3. 点击"开始回放"按钮
4. 使用控件：
   - ▶️ 播放/暂停
   - ⏹️ 停止
   - 🎚️ 拖动进度条跳转

#### Canvas可视化

- 自动绘制车辆位置（圆点）
- 颜色表示速度：🔴红色（慢）🟡橙色（中）🟢绿色（快）
- 显示车辆ID（前20辆）
- 显示方向箭头
- 自适应坐标映射（保持纵横比）
- 左上角显示车辆数和坐标范围

### 3. 仿真控制（闭环）

#### API端点

```bash
# 暂停仿真
curl -X POST http://localhost:8001/api/simulation/pause

# 恢复仿真
curl -X POST http://localhost:8001/api/simulation/resume

# 改变信号灯相位
curl -X POST "http://localhost:8001/api/simulation/tls/set_phase?tls_id=J0&phase_index=0"

# 获取仿真状态
curl http://localhost:8001/api/simulation/status
```

#### 前端操作

1. **信号灯状态卡片**:
   - 点击"暂停仿真"按钮
   - 点击"恢复仿真"按钮
   - 点击"相位0"/"相位1"按钮改变信号灯

2. **表格显示**:
   - 按信号灯ID分组显示
   - 实时更新灯色和剩余时间
   - 表头固定不滚动

#### TraCI方法

```python
# 在simulation_controller中
controller.pause()                    # 暂停
controller.resume()                   # 恢复
controller.set_tls_phase('J0', 0)     # 设置相位
controller.get_all_tls_states()       # 获取所有状态
```

### 4. 数据库查询

#### Python API

```python
from cloud.database.database_handler import SUMODatabaseHandler

db = SUMODatabaseHandler()

# 获取时间范围
time_range = db.get_data_time_range('sumo_simulation')
print(f"最早: {time_range['min_time']}, 最晚: {time_range['max_time']}")

# 获取最近车辆
vehicles = db.get_recent_vehicles(limit=10)

# 获取信号灯历史
tls_history = db.get_traffic_light_history('J0', limit=100)

# 获取统计信息
stats = db.get_database_stats()

db.close()
```

#### SQL查询示例

```sql
-- 查询某时段的车辆数
SELECT COUNT(*) as vehicle_count, sim_time
FROM vehicles
WHERE recv_ts BETWEEN '2026-01-10 10:00:00' AND '2026-01-10 11:00:00'
GROUP BY sim_time
ORDER BY sim_time;

-- 查询信号灯相位变化
SELECT tls_id, phase, phase_duration, recv_ts
FROM tls_history
WHERE tls_id = 'J0'
ORDER BY recv_ts DESC
LIMIT 100;

-- 查询车道灯色状态
SELECT * FROM tls_lane_state
WHERE tls_id = 'J0'
ORDER BY recv_ts DESC
LIMIT 10;
```

---

## ❓ 常见问题

### Q1: SUMO无法启动，报错"找不到sumocfg文件"

**解决方案**:
1. 检查配置文件路径 `config/simulation_config.yaml`:
   ```yaml
   sumo_config_path: "simulation\\simulation_config.sumocfg"
   ```
2. 确保路径相对于项目根目录
3. 使用绝对路径（备选）:
   ```yaml
   sumo_config_path: "C:\\path\\to\\simulation\\simulation_config.sumocfg"
   ```

### Q2: 数据库连接失败

**检查清单**:
1. MySQL服务是否运行
2. 用户名密码是否正确
3. 数据库是否已创建: `CREATE DATABASE traffic_system;`
4. 防火墙是否允许3306端口
5. 运行初始化脚本: `python scripts/init_database.py`

### Q3: 前端无法显示实时数据

**排查步骤**:
1. 检查WebSocket连接状态（F12开发者工具 → Network → WS）
2. 确认是否已勾选订阅主题
3. 检查是否在all模式或cloud模式运行
4. 查看后端日志是否有错误
5. 测试API: `curl http://localhost:8001/api/health`

### Q4: UDP接收不到数据

**排查步骤**:
1. 确认UDP接收服务已启动: `python -m src.edge.udp_receiver --port 9999`
2. 检查A端配置中UDP是否启用:
   ```yaml
   udp:
     enabled: true
     target_host: "127.0.0.1"
     target_port: 9999
   ```
3. 检查防火墙是否允许9999端口
4. 使用tcpdump/Wireshark抓包验证
5. 测试发送: `echo "test" | nc -u localhost 9999`

### Q5: 控制API返回"仿真控制器不可用"

**原因**:
- 未在all模式运行
- simulation_controller未注入到app.state

**解决方案**:
1. 使用all模式: `python -m src.main --mode all`
2. 或者分离部署时实现TCP控制链路（见任务书4-2）

### Q6: Canvas车辆位置显示异常

**已修复**: 使用自适应坐标映射

**验证方法**:
1. 检查左上角显示的坐标范围
2. 确认车辆数量 > 0
3. 查看浏览器F12 Console是否有错误
4. 测试历史回放数据: `curl http://localhost:8001/api/history/playback`

### Q7: 历史回放无数据

**检查**:
1. 数据库中是否有frames数据: `SELECT COUNT(*) FROM frames;`
2. 时间范围是否正确（现在默认为"从开始到现在"）
3. source参数是否匹配: `source=sumo_simulation`
4. 查看API返回: `http://localhost:8001/api/history/playback`

---

## 📚 API文档

### HTTP REST API

访问 `http://localhost:8001/docs` 查看完整的交互式API文档（Swagger UI）

#### 主要端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/api/health` | GET | 健康检查 |
| `/api/websocket/status` | GET | WebSocket状态 |
| `/api/websocket/topics` | GET | 可用主题列表 |
| `/api/history/playback` | GET | 历史回放数据 |
| `/api/simulation/pause` | POST | 暂停仿真 |
| `/api/simulation/resume` | POST | 恢复仿真 |
| `/api/simulation/tls/set_phase` | POST | 设置信号灯相位 |
| `/api/simulation/status` | GET | 仿真状态 |
| `/api/system/info` | GET | 系统信息 |
| `/api/emergency-stop` | POST | 紧急停止 |

#### 示例：获取历史回放

**请求**:
```http
GET /api/history/playback?source=sumo_simulation&max_frames=100
```

**响应**:
```json
{
  "source": "sumo_simulation",
  "start_time": "2026-01-10T10:00:00",
  "end_time": "2026-01-10T11:00:00",
  "frame_count": 100,
  "frames": [
    {
      "frame_id": 1,
      "sim_time": 1.0,
      "timestamp": "2026-01-10T10:00:01",
      "vehicle_count": 15,
      "vehicles": [
        {
          "id": "vehicle_0",
          "x": 120.5,
          "y": 250.3,
          "speed": 13.8,
          "angle": 90.0,
          "lane": "edge_1_0"
        }
      ],
      "tls": [...]
    }
  ]
}
```

### WebSocket协议

#### 连接

```javascript
const ws = new WebSocket('ws://localhost:8001/ws');
```

#### 消息格式

**订阅**:
```json
{
  "op": "subscribe",
  "topics": ["realtime/summary", "realtime/vehicles"]
}
```

**取消订阅**:
```json
{
  "op": "unsubscribe",
  "topics": ["realtime/summary"]
}
```

**接收数据**:
```json
{
  "topic": "realtime/summary",
  "timestamp": 1704902400.123,
  "data": {
    "vehicle_count": 25,
    "avg_speed": 12.5,
    "active_tls": 4
  }
}
```

---

## 🔧 高级配置

### 性能优化

#### 1. 数据库优化

```sql
-- 添加索引
CREATE INDEX idx_frames_source_time ON frames(source, recv_ts);
CREATE INDEX idx_vehicles_time ON vehicles(recv_ts);
CREATE INDEX idx_tls_history_time ON tls_history(recv_ts);

-- 定期清理旧数据
DELETE FROM frames WHERE recv_ts < DATE_SUB(NOW(), INTERVAL 7 DAY);
```

#### 2. UDP缓冲区调整

```yaml
# 增大UDP缓冲区（处理高频数据）
udp:
  buffer_size: 131072  # 128KB
```

#### 3. 仿真步长优化

```yaml
# 减少数据发送频率
send_interval: 2.0  # 每2秒发送一次

# 降低仿真精度（提高速度）
step_length: 0.5    # 0.5秒步长
```

### 日志配置

编辑 `config/logging_config.yaml`:

```yaml
level: INFO  # DEBUG, INFO, WARNING, ERROR
handlers:
  console:
    enabled: true
  file:
    enabled: true
    filename: logs/platform.log
    max_size_mb: 50
    backup_count: 10
```

### 安全配置（TODO）

按任务书要求实现HMAC签名（待实现）:

```yaml
security:
  enable_hmac: true
  secret_key: "your-secret-key-here"
  algorithm: "HS256"
```

---

## 📖 参考资料

- **SUMO文档**: https://sumo.dlr.de/docs/
- **TraCI文档**: https://sumo.dlr.de/docs/TraCI.html
- **FastAPI文档**: https://fastapi.tiangolo.com/
- **WebSocket协议**: https://developer.mozilla.org/en-US/docs/Web/API/WebSocket

---

## 📞 技术支持

- **课程**: 交通信息网络与系统
- **单位**: 北京交通大学
- **指导老师**: 马小平
- **项目仓库**: (待添加)

---

**最后更新**: 2026-01-10  
**文档版本**: v1.0
