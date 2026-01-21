"""
通用工具函数
"""

import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import platform
import subprocess

def get_project_info() -> Dict[str, str]:
    """
    获取项目信息
    
    Returns:
        项目信息字典
    """
    project_root = Path(__file__).parent.parent.parent
    
    info = {
        "name": "车路云一体化交通仿真平台",
        "version": "1.0.0",
        "description": "基于SUMO的车路云一体化智能交通仿真系统",
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "project_root": str(project_root),
        "author": "北京交通大学",
        "date": datetime.now().strftime("%Y-%m-%d")
    }
    
    # 尝试读取requirements.txt
    requirements_file = project_root / "requirements.txt"
    if requirements_file.exists():
        try:
            with open(requirements_file, 'r', encoding='utf-8') as f:
                requirements = [line.strip() for line in f if line.strip() and not line.startswith('#')]
            info["requirements"] = requirements
        except:
            pass
    
    return info

def print_banner() -> None:
    """打印项目横幅"""
    info = get_project_info()
    
    banner = f"""
    {'=' * 70}
    {info['name']}
    Version: {info['version']}
    {'=' * 70}
    描述: {info['description']}
    Python: {info['python_version']}
    平台: {info['platform']}
    项目根目录: {info['project_root']}
    作者: {info['author']}
    日期: {info['date']}
    {'=' * 70}
    """
    
    print(banner)

def ensure_dirs(dirs: List[str]) -> None:
    """
    确保目录存在
    
    Args:
        dirs: 目录路径列表
    """
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)

def format_time(seconds: float) -> str:
    """
    格式化时间
    
    Args:
        seconds: 秒数
        
    Returns:
        格式化后的时间字符串
    """
    if seconds < 60:
        return f"{seconds:.1f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}分钟"
    else:
        hours = seconds / 3600
        return f"{hours:.1f}小时"

def format_size(bytes_size: int) -> str:
    """
    格式化文件大小
    
    Args:
        bytes_size: 字节数
        
    Returns:
        格式化后的文件大小字符串
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.1f}{unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.1f}PB"

def check_dependencies() -> Dict[str, bool]:
    """
    检查依赖包
    
    Returns:
        依赖包检查结果
    """
    dependencies = {
        "traci": False,
        "pymysql": False,
        "yaml": False,
        "numpy": False
    }
    
    for dep in dependencies.keys():
        try:
            if dep == "yaml":
                import yaml
            elif dep == "traci":
                import traci
            elif dep == "pymysql":
                import pymysql
            elif dep == "numpy":
                import numpy
            dependencies[dep] = True
        except ImportError:
            dependencies[dep] = False
    
    return dependencies

def execute_command(cmd: List[str], timeout: int = 30) -> Dict[str, Any]:
    """
    执行shell命令
    
    Args:
        cmd: 命令列表
        timeout: 超时时间（秒）
        
    Returns:
        执行结果字典
    """
    result = {
        "success": False,
        "returncode": -1,
        "stdout": "",
        "stderr": "",
        "error": None
    }
    
    try:
        process = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            text=True,
            encoding='utf-8'
        )
        
        result["success"] = process.returncode == 0
        result["returncode"] = process.returncode
        result["stdout"] = process.stdout
        result["stderr"] = process.stderr
        
    except subprocess.TimeoutExpired:
        result["error"] = f"命令执行超时: {timeout}秒"
    except FileNotFoundError:
        result["error"] = f"命令不存在: {cmd[0]}"
    except Exception as e:
        result["error"] = f"命令执行错误: {str(e)}"
    
    return result

class Timer:
    """计时器类"""
    
    def __init__(self, name: str = "Timer"):
        self.name = name
        self.start_time = None
        self.end_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.time()
        elapsed = self.end_time - self.start_time
        print(f"{self.name}: 耗时 {elapsed:.2f} 秒")
    
    def start(self):
        """开始计时"""
        self.start_time = time.time()
    
    def stop(self) -> float:
        """停止计时并返回耗时"""
        if self.start_time is None:
            return 0.0
        self.end_time = time.time()
        return self.end_time - self.start_time
    
    def elapsed(self) -> float:
        """获取当前耗时"""
        if self.start_time is None:
            return 0.0
        return time.time() - self.start_time