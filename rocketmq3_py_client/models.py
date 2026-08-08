"""
消息模型 + 建造者模式

    MessageBuilder  →  构建消息（链式 API）
    MessageResult    →  发送结果（Python 数据类）
    PulledMessage    →  拉取到的消息（Python 数据类）
    QueueInfo        →  队列元信息（Python 数据类）
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional


# --------------------------------------------------------------------------- #
#  数据模型（不可变 dataclass）
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class QueueInfo:
    """消息队列元信息"""

    topic: str
    broker_name: str
    queue_id: int


@dataclass(frozen=True)
class MessageResult:
    """消息发送结果"""

    send_status: str
    msg_id: str
    offset: int
    topic: str
    broker_name: str
    queue_id: int


@dataclass(frozen=True)
class PulledMessage:
    """拉取到的消息"""

    msg_id: str
    topic: str
    tags: Optional[str]
    keys: Optional[str]
    body: bytes
    queue_id: int
    offset: int
    born_timestamp: int
    store_timestamp: int


@dataclass(frozen=True)
class PullResultInfo:
    """Pull 操作返回结果"""

    pull_status: str
    next_begin_offset: int
    min_offset: int
    max_offset: int
    messages: List[PulledMessage] = field(default_factory=list)


# --------------------------------------------------------------------------- #
#  消息建造者
# --------------------------------------------------------------------------- #


class MessageBuilder:
    """
    消息建造者（链式 API）

    用法::

        msg = (MessageBuilder()
               .topic("order_topic")
               .body(b'{"id": 1}')
               .tags("created")
               .keys("order_1")
               .delay_level(3)
               .build())
    """

    def __init__(self) -> None:
        self._topic: str = ""
        self._body: bytes = b""
        self._tags: Optional[str] = None
        self._keys: Optional[str] = None
        self._delay_time_level: Optional[int] = None

    def topic(self, topic: str) -> "MessageBuilder":
        self._topic = topic
        return self

    def body(self, body: bytes | str) -> "MessageBuilder":
        if isinstance(body, str):
            body = body.encode("utf-8")
        self._body = body
        return self

    def tags(self, tags: str) -> "MessageBuilder":
        self._tags = tags
        return self

    def keys(self, keys: str) -> "MessageBuilder":
        self._keys = keys
        return self

    def delay_level(self, level: int) -> "MessageBuilder":
        self._delay_time_level = level
        return self

    def build(self):
        """
        构建 Java Message 对象

        Returns:
            com.alibaba.rocketmq.common.message.Message
        """
        from .java_classes import RocketMQClasses

        if not self._topic:
            raise ValueError("topic 不能为空")

        MessageClass = RocketMQClasses.get_message()
        msg = MessageClass(self._topic, self._tags or "", self._body)

        if self._keys:
            msg.setKeys(self._keys)
        if self._delay_time_level is not None:
            msg.setDelayTimeLevel(self._delay_time_level)

        return msg
