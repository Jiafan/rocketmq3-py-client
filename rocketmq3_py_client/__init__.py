"""
rocketmq3-py-client — Python3 RocketMQ 3.x 客户端库（仅支持 v3 老集群）

基于 JPype 桥接 RocketMQ Java 客户端 3.x，专为 3.x 老古董集群适配。
注意：仅支持 RocketMQ 3.x；4.x 及以后请使用官方 rocketmq-client-python。

快速开始::

    from rocketmq3_py_client import Producer, PushConsumer, PullConsumer, ClientConfig

    # 生产者
    with Producer("pg", "127.0.0.1:9876") as p:
        result = p.send("topic", b'hello', tags="tag1")

    # Push 消费者
    consumer = PushConsumer("cg", "127.0.0.1:9876", "topic")

    @consumer.register_handler
    def handle(msgs):
        for m in msgs:
            print(m.msg_id, m.body)
        return True

    consumer.start()
"""

from .config import ClientConfig
from .consumer_pull import PullConsumer
from .consumer_push import PushConsumer
from .exceptions import (
    ConfigError,
    ConsumerError,
    ConsumerStartError,
    ConsumeMessageError,
    JVMNotReadyError,
    JVMStartError,
    ProducerError,
    ProducerStartError,
    PullMessageError,
    RocketMQError,
    SendMessageError,
)
from .jvm_manager import JVMManager
from .models import (
    MessageBuilder,
    MessageResult,
    PullResultInfo,
    PulledMessage,
    QueueInfo,
)
from .producer import Producer

__version__ = "0.3.0"

__all__ = [
    # 客户端
    "Producer",
    "PushConsumer",
    "PullConsumer",
    # JVM
    "JVMManager",
    # 配置
    "ClientConfig",
    # 模型
    "MessageBuilder",
    "MessageResult",
    "PulledMessage",
    "PullResultInfo",
    "QueueInfo",
    # 异常
    "RocketMQError",
    "ConfigError",
    "JVMStartError",
    "JVMNotReadyError",
    "ProducerError",
    "ProducerStartError",
    "SendMessageError",
    "ConsumerError",
    "ConsumerStartError",
    "PullMessageError",
    "ConsumeMessageError",
]
