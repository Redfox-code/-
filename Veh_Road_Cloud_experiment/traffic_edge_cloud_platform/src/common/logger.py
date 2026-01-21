"""
日志系统
"""

import logging
import logging.handlers
from pathlib import Path
from typing import Optional, Dict, Any
import sys

class LoggerSetup:
    """日志设置类"""
    
    @staticmethod
    def setup_logger(
        level: str = "INFO",
        format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        filename: Optional[str] = None,
        max_bytes: int = 10 * 1024 * 1024,  # 10MB
        backup_count: int = 5,
        console: bool = True
    ) -> None:
        """
        设置日志系统
        
        Args:
            level: 日志级别
            format: 日志格式
            filename: 日志文件路径
            max_bytes: 日志文件最大大小
            backup_count: 备份文件数量
            console: 是否输出到控制台
        """
        # 设置根日志记录器
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
        
        # 创建格式化器
        formatter = logging.Formatter(format)
        
        # 清除现有的处理器
        root_logger.handlers.clear()
        
        # 添加控制台处理器
        if console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setFormatter(formatter)
            root_logger.addHandler(console_handler)
        
        # 添加文件处理器（如果指定了文件）
        if filename:
            # 确保日志目录存在
            log_path = Path(filename)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            
            # 使用RotatingFileHandler自动轮转日志文件
            file_handler = logging.handlers.RotatingFileHandler(
                filename=filename,
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding='utf-8'
            )
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        
        # 设置第三方库的日志级别
        logging.getLogger("urllib3").setLevel(logging.WARNING)
        logging.getLogger("asyncio").setLevel(logging.WARNING)
        
        logging.info(f"日志系统已初始化，级别: {level}")

def setup_logger(**kwargs) -> None:
    """设置日志系统的便捷函数"""
    LoggerSetup.setup_logger(**kwargs)

def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器
    
    Args:
        name: 日志记录器名称
        
    Returns:
        日志记录器实例
    """
    return logging.getLogger(name)

# 预定义的日志格式
LOG_FORMATS = {
    "simple": "%(asctime)s - %(levelname)s - %(message)s",
    "detailed": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    "verbose": "%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"
}