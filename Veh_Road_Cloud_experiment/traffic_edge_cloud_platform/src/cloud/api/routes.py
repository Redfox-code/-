"""
routes 模块
@created: 20251224_220544
"""
#!/usr/bin/env python3
"""
API路由 - 定义所有HTTP API路由
"""

from fastapi import APIRouter, Query, HTTPException
from typing import Optional, List

# 导入服务和仓库
from ..services.historical_service import HistoricalService
from ..database.repository import TrafficRepository
from ..websocket.manage import ws_manager

# 创建路由
api_router = APIRouter()

# 创建服务实例
historical_service = HistoricalService(ws_manager)
repository = TrafficRepository()


@api_router.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@api_router.get("/system/status")
async def get_system_status():
    """获取系统状态"""
    try:
        # 获取数据库统计
        with repository.db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 获取各表数量
            tables = ['frames', 'vehicles', 'tls', 'tls_history', 'tls_lane_state']
            stats = {}
            
            for table in tables:
                cursor.execute(f"SELECT COUNT(*) as count FROM {table}")
                result = cursor.fetchone()
                stats[table] = result['count'] if result else 0
            
            # 获取WebSocket状态
            ws_stats = {
                "client_count": ws_manager.get_client_count(),
                "subscription_count": ws_manager.get_subscription_count()
            }
            
            return {
                "database": stats,
                "websocket": ws_stats,
                "timestamp": datetime.now().isoformat()
            }
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取系统状态失败: {str(e)}")


@api_router.get("/history/playback")
async def get_history_playback(
    source: str = Query("sumo_simulation", description="数据来源"),
    start_time: str = Query(..., description="开始时间 (ISO格式)"),
    end_time: str = Query(..., description="结束时间 (ISO格式)"),
    stride: int = Query(1, description="帧步长")
):
    """获取历史回放数据"""
    try:
        data = await historical_service.get_playback_data(
            source, start_time, end_time, stride
        )
        
        if not data:
            raise HTTPException(status_code=404, detail="未找到回放数据")
        
        return data
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取回放数据失败: {str(e)}")


@api_router.get("/vehicles/active")
async def get_active_vehicles(
    limit: int = Query(100, description="返回数量限制")
):
    """获取活跃车辆"""
    try:
        vehicles = await repository.get_active_vehicles()
        return {
            "count": len(vehicles),
            "vehicles": vehicles[:limit],
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取活跃车辆失败: {str(e)}")


@api_router.get("/traffic-lights/current")
async def get_current_traffic_lights():
    """获取当前信号灯状态"""
    try:
        tls_list = await repository.get_traffic_light_states()
        return {
            "count": len(tls_list),
            "traffic_lights": tls_list,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取信号灯状态失败: {str(e)}")


@api_router.get("/statistics/summary")
async def get_statistics_summary(
    hours: int = Query(1, description="统计小时数")
):
    """获取统计摘要"""
    try:
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)
        
        with repository.db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 获取车辆统计
            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT veh_id) as total_vehicles,
                    COUNT(CASE WHEN is_active = 1 THEN 1 END) as active_vehicles,
                    AVG(CASE WHEN speed > 0 AND is_active = 1 THEN speed END) as avg_speed
                FROM vehicles
                WHERE last_seen_sim_time BETWEEN %s AND %s
            """, (start_time.timestamp(), end_time.timestamp()))
            vehicle_stats = cursor.fetchone()
            
            # 获取信号灯统计
            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT tls_id) as total_tls,
                    COUNT(DISTINCT phase) as unique_phases
                FROM tls_history
                WHERE sim_time BETWEEN %s AND %s
            """, (start_time.timestamp(), end_time.timestamp()))
            tls_stats = cursor.fetchone()
            
            # 获取帧统计
            cursor.execute("""
                SELECT 
                    COUNT(*) as total_frames,
                    AVG(vehicle_count) as avg_vehicles_per_frame
                FROM frames
                WHERE recv_ts BETWEEN %s AND %s
            """, (start_time, end_time))
            frame_stats = cursor.fetchone()
            
            return {
                "time_range": {
                    "start": start_time.isoformat(),
                    "end": end_time.isoformat()
                },
                "vehicles": vehicle_stats,
                "traffic_lights": tls_stats,
                "frames": frame_stats,
                "timestamp": datetime.now().isoformat()
            }
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取统计摘要失败: {str(e)}")


@api_router.get("/topics")
async def get_available_topics():
    """获取可用的主题列表"""
    return {
        "topics": [
            {
                "name": "realtime/summary",
                "description": "实时摘要（车辆数、平均速度）",
                "update_frequency": "1秒"
            },
            {
                "name": "realtime/vehicles",
                "description": "实时车辆位置",
                "update_frequency": "1秒"
            },
            {
                "name": "realtime/tls_state",
                "description": "实时信号灯状态",
                "update_frequency": "1秒"
            },
            {
                "name": "realtime/tls_lane",
                "description": "实时车道灯色",
                "update_frequency": "1秒"
            },
            {
                "name": "history/vehicle_trend",
                "description": "历史车辆趋势",
                "update_frequency": "30秒"
            },
            {
                "name": "history/speed_trend",
                "description": "历史速度趋势",
                "update_frequency": "30秒"
            },
            {
                "name": "history/tls_history",
                "description": "历史信号灯记录",
                "update_frequency": "30秒"
            },
            {
                "name": "system/status",
                "description": "系统状态监控",
                "update_frequency": "10秒"
            }
        ]
    }