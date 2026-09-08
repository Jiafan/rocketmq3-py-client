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
        log_level:        RocketMQ Java 客户端日志级别（None 表示不干预，沿用原生默认）
                          环境变量：ROCKETMQ_CLIENT_LOG_LEVEL
                          可选值：ALL/TRACE/DEBUG/INFO/WARN/ERROR/OFF
                          心跳等 INFO 日志刷屏时可设为 WARN 或 ERROR
        log_path:         RocketMQ Java 客户端日志文件绝对路径（环境变量 ROCKETMQ_CLIENT_LOG_PATH）
                          默认：~/logs/rocketmqlogs/rocketmq_client.log
        log_config_file:  用户自带的 logback/log4j XML 配置，优先级最高
                          环境变量：ROCKETMQ_CLIENT_LOG_CONFIGFILE
        log_console:      是否同时把日志输出到控制台（环境变量 ROCKETMQ_CLIENT_LOG_CONSOLE）
                          默认 False，即只写文件、不污染应用 stdout/stderr

    说明：以上日志配置需在 JVM 启动时通过 -D 注入才会生效（RocketMQ 的 ClientLogger
    在类加载的 static 块里读取），因此**必须在创建 Producer / Consumer 之前**设置，
    且同一进程内 JVM 只启动一次，以首个创建的客户端为准。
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
    # --- RocketMQ Java 客户端日志（全部默认 None/False，未配置时不干预原生行为）---
    log_level: Optional[str] = field(
        default_factory=lambda: os.environ.get("ROCKETMQ_CLIENT_LOG_LEVEL") or None
    )
    log_path: Optional[str] = field(
        default_factory=lambda: os.environ.get("ROCKETMQ_CLIENT_LOG_PATH") or None
    )
    log_config_file: Optional[str] = field(
        default_factory=lambda: os.environ.get("ROCKETMQ_CLIENT_LOG_CONFIGFILE") or None
    )
    log_console: bool = field(
        default_factory=lambda: os.environ.get(
            "ROCKETMQ_CLIENT_LOG_CONSOLE", "false"
        ).strip().lower()
        in ("1", "true", "yes", "on")
    )

    def __post_init__(self) -> None:
        if not self.namesrv_addr:
            raise ConfigError("namesrv_addr 不能为空")
        if not self.lib_path:
            raise ConfigError("lib_path 不能为空")
        if self.send_retry_times < 0:
            raise ConfigError("send_retry_times 不能为负数")
        if self.log_level is not None:
            from .rocketmq_logging import normalize_level, VALID_LOG_LEVELS

            try:
                object.__setattr__(self, "log_level", normalize_level(self.log_level))
            except ValueError as e:
                raise ConfigError(str(e))

    @classmethod
    def from_env(cls) -> "ClientConfig":
        """从环境变量构建配置"""
        namesrv = os.environ.get("ROCKETMQ_NAMESRV_ADDR", "")
        if not namesrv:
            raise ConfigError(
                "未设置 ROCKETMQ_NAMESRV_ADDR 环境变量，请显式传入 namesrv_addr"
            )
        return cls(namesrv_addr=namesrv)
