"""
配置管理模块

通过 ClientConfig 统一管理客户端连接参数，
支持从环境变量读取默认值，便于多环境部署。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional

from .exceptions import ConfigError


@dataclass(frozen=True)
class ClientConfig:
    """
    RocketMQ 客户端全局配置（不可变对象，线程安全）

    Attributes:
        namesrv_addr:      NameServer 地址，如 "192.168.1.100:9876" 或 "a:9876;b:9876"
        lib_path:          RocketMQ JAR 包目录
        java_home:         显式指定 JDK 路径（JPype1 需 JDK 11+）；为空则自动探测
        jvm_args:          额外 JVM 参数
        send_retry_times:  发送失败重试次数（默认 2，不含首次）
        send_timeout_ms:   发送超时毫秒（默认 3000）
        consume_timeout_ms: 消费超时毫秒（默认 0=不超时）
    """

    namesrv_addr: str
    # 使用 default_factory：每次构造时才读取环境变量，而非模块导入时固定
    lib_path: str = field(
        default_factory=lambda: os.environ.get("ROCKETMQ_LIB_PATH", "/opt/rocketmq3/lib")
    )
    # 显式指定 JDK 路径（JPype1 需 JDK 11+）；为空则由 JPype1 自动探测（读 JAVA_HOME）
    java_home: Optional[str] = None
    jvm_args: List[str] = field(
        default_factory=lambda: [
            "-ea",
            "-Djava.awt.headless=true",
            "-Xms256m",
            "-Xmx512m",
        ]
    )
    send_retry_times: int = 2
    send_timeout_ms: int = 3000
    consume_timeout_ms: int = 0

    def __post_init__(self) -> None:
        if not self.namesrv_addr:
            raise ConfigError("namesrv_addr 不能为空")
        if not self.lib_path:
            raise ConfigError("lib_path 不能为空")
        if self.send_retry_times < 0:
            raise ConfigError("send_retry_times 不能为负数")

    @classmethod
    def from_env(cls) -> "ClientConfig":
        """从环境变量构建配置"""
        namesrv = os.environ.get("ROCKETMQ_NAMESRV_ADDR", "")
        if not namesrv:
            raise ConfigError(
                "未设置 ROCKETMQ_NAMESRV_ADDR 环境变量，请显式传入 namesrv_addr"
            )
        return cls(namesrv_addr=namesrv)
