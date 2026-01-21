# 车-路-云一体化交通仿真平台 - 快速启动指南

## 环境要求

- **Python**: 3.8+
- **SUMO**: 1.8.0+（含sumo-gui）
- **MySQL**: 5.7+ 或 8.0+
- **操作系统**: Windows 10/11

---

## 方式一：使用启动脚本（推荐）

### 1. 双击运行启动脚本

```
traffic_edge_cloud_platform/scripts/start.bat
```

### 2. 选择启动模式

```
请选择启动模式:
  1. 同时启动仿真和云端服务 (推荐)
  2. 只启动仿真
  3. 只启动云端服务
  4. 退出

请输入选项 (1-4): 
```

- **选择 1**：适用于单机演示和开发调试
- **选择 2**：仅运行SUMO仿真
- **选择 3**：仅运行Web服务（查看历史数据）

### 3. 访问前端页面

启动成功后，浏览器会自动打开：

- **前端页面**: http://localhost:8001
- **API文档**: http://localhost:8001/docs

---

## 方式二：命令行启动

### 1. 进入src目录

```bash
cd traffic_edge_cloud_platform/src
```

### 2. 选择启动命令

```bash
# 同时启动仿真和云端服务（推荐）
python main.py --mode all --open-browser

# 仅启动仿真
python main.py --mode simulation

# 仅启动云端服务
python main.py --mode cloud --open-browser

# 无GUI模式（不显示SUMO界面）
python main.py --mode all --no-gui
```

---

## 首次使用

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

主要依赖：
- fastapi
- uvicorn
- pymysql
- websockets
- pyyaml
- traci

### 2. 初始化数据库

确保MySQL服务已启动，然后运行：

```bash
python scripts/init_database.py
```

或手动导入SQL：

```bash
mysql -u root -p < scripts/traffic_system1.sql
```

### 3. 配置数据库连接

编辑 `config/database_config.yaml`：

```yaml
host: "localhost"
port: 3306
user: "root"
password: "你的密码"
database: "traffic_system"
```

---

## 前端功能说明

### 实时数据

1. 点击"连接"按钮连接WebSocket
2. 勾选需要订阅的主题
3. 点击"开始订阅"

### 历史回放

1. 切换到"历史回放"模式
2. 点击"开始回放"按钮
3. 使用进度条控制回放

### 仿真控制

- **暂停/恢复仿真**：控制仿真运行状态
- **切换信号灯相位**：改变信号灯J0的相位
- **车辆速度控制**：调整所有车辆速度

---

## 常见问题

### Q: 启动脚本运行失败

检查事项：
1. 确保Python已安装并添加到PATH
2. 确保在正确的目录下运行
3. 查看报错信息

### Q: 数据库连接失败

检查事项：
1. MySQL服务是否启动
2. 用户名密码是否正确
3. 数据库是否已创建

### Q: 前端无法显示数据

检查事项：
1. 是否已连接WebSocket
2. 是否已订阅主题
3. 仿真是否在运行

### Q: 控制功能不可用

确保使用 `--mode all` 模式启动，该模式会将仿真控制器注入到API服务中。

---

## 端口说明

| 服务 | 端口 | 说明 |
|------|------|------|
| Web服务 | 8001 | FastAPI HTTP/WebSocket |
| MySQL | 3306 | 数据库 |
| UDP | 9999 | 数据接收（可选） |

---

## 文件结构

```
traffic_edge_cloud_platform/
├── config/              # 配置文件
├── doc/                 # 文档
├── scripts/             # 启动脚本
│   └── start.bat        # 主启动脚本
├── simulation/          # SUMO仿真配置
├── src/                 # 源代码
│   ├── main.py          # 主入口
│   ├── app.py           # FastAPI应用
│   ├── core/            # 仿真控制
│   ├── cloud/           # 云端服务
│   └── public/          # 前端页面
└── requirements.txt     # Python依赖
```

---

**更新时间**: 2026-01-21
