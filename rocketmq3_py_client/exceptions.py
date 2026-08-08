"""
RocketMQ 客户端异常体系

异常层级:
    RocketMQError                    # 基础异常
    ├── JVMStartError                # JVM 启动失败
    ├── JVMNotReadyError             # JVM 未就绪
    ├── ProducerError                # 生产者异常
    │   ├── ProducerStartError
    │   └── SendMessageError
    ├── ConsumerError                # 消费者异常
    │   ├── ConsumerStartError
    │   ├── PullMessageError
    │   └── ConsumeMessageError
    └── ConfigError                  # 配置异常
"""

from __future__ import annotations
from typing import Optional


class RocketMQError(Exception):
    """所有 RocketMQ 客户端异常的基类"""

    def __init__(self, message: str, cause: Optional[Exception] = None):
        super().__init__(message)
        self.message = message
        self.cause = cause

    def __str__(self) -> str:
        if self.cause:
            return f"{self.message} (caused by: {self.cause})"
        return self.message


class ConfigError(RocketMQError):
    """配置参数错误"""


class JVMStartError(RocketMQError):
    """JVM 启动失败"""


class JVMNotReadyError(RocketMQError):
    """JVM 未启动或已关闭"""


class ProducerError(RocketMQError):
    """生产者相关异常基类"""


class ProducerStartError(ProducerError):
    """生产者启动失败"""


class SendMessageError(ProducerError):
    """消息发送失败"""


class ConsumerError(RocketMQError):
    """消费者相关异常基类"""


class ConsumerStartError(ConsumerError):
    """消费者启动失败"""


class PullMessageError(ConsumerError):
    """消息拉取失败"""


class ConsumeMessageError(ConsumerError):
    """消息消费处理失败"""
