"""
RocketMQ 3.2.6 Pull 消费者

主动拉取模式，消费者自行管理消费进度（offset）。
适用于需要精确控制消费速率和位点管理的场景。
"""

from __future__ import annotations

import logging
from typing import List, Optional

from .config import ClientConfig
from .converter import JavaConverter
from .exceptions import ConsumerStartError, PullMessageError
from .java_classes import RocketMQClasses
from .jvm_manager import JVMManager
from .models import PullResultInfo, QueueInfo

logger = logging.getLogger(__name__)


class PullConsumer:
    """
    Pull 模式消费者

    用法::

        with PullConsumer("my_group", "127.0.0.1:9876") as consumer:
            queues = consumer.fetch_message_queues("my_topic")
            for q in queues:
                result = consumer.pull(q, offset=0, max_nums=32)
                for msg in result.messages:
                    print(msg.msg_id, msg.body)
                consumer.update_offset(q, result.next_begin_offset)
    """

    def __init__(
        self,
        consumer_group: str,
        namesrv_addr: str,
        config: Optional[ClientConfig] = None,
    ) -> None:
        self.consumer_group = consumer_group
        self.namesrv_addr = namesrv_addr
        self._config = config or ClientConfig(namesrv_addr=namesrv_addr)
        self._jvm = JVMManager()
        self._consumer = None
        self._started = False

    # ------------------------------------------------------------------ #
    #  生命周期
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        if self._started:
            return

        if not self._jvm.is_started:
            self._jvm.start(
                lib_path=self._config.lib_path,
                jvm_args=self._config.jvm_args,
                java_home=self._config.java_home,
                log_level=self._config.log_level,
                log_path=self._config.log_path,
                log_config_file=self._config.log_config_file,
                log_console=self._config.log_console,
            )

        try:
            ConsumerClass = RocketMQClasses.get_pull_consumer()
            self._consumer = ConsumerClass(self.consumer_group)
            self._consumer.setNamesrvAddr(self.namesrv_addr)
            self._consumer.start()
            self._started = True
            logger.info(
                "PullConsumer 启动成功 | group=%s | namesrv=%s",
                self.consumer_group,
                self.namesrv_addr,
            )
        except Exception as e:
            raise ConsumerStartError(f"PullConsumer 启动失败: {e}", cause=e)

    def shutdown(self) -> None:
        if not self._started:
            return
        try:
            if self._consumer:
                self._consumer.shutdown()
        except Exception as e:
            logger.warning("关闭 PullConsumer 时出错: %s", e)
        finally:
            self._started = False
            logger.info("PullConsumer 已关闭 | group=%s", self.consumer_group)

    # ------------------------------------------------------------------ #
    #  队列查询
    # ------------------------------------------------------------------ #

    def fetch_message_queues(self, topic: str) -> List[QueueInfo]:
        """
        获取指定 Topic 的所有消息队列

        Args:
            topic: 主题名

        Returns:
            队列信息列表
        """
        self._ensure_started()
        try:
            java_queues = self._consumer.fetchSubscribeMessageQueues(topic)
            return JavaConverter.to_queue_list(java_queues)
        except Exception as e:
            raise PullMessageError(f"获取队列列表失败: {e}", cause=e)

    # ------------------------------------------------------------------ #
    #  拉取消息
    # ------------------------------------------------------------------ #

    def pull(
        self,
        queue: QueueInfo,
        offset: int,
        max_nums: int = 32,
        sub_expression: str = "*",
    ) -> PullResultInfo:
        """
        从指定队列拉取消息

        Args:
            queue:         队列信息（通过 fetch_message_queues 获取）
            offset:        起始消费偏移量
            max_nums:      最大拉取条数
            sub_expression: 订阅表达式（标签过滤），'*' 表示全部

        Returns:
            PullResultInfo 拉取结果

        Raises:
            PullMessageError: 拉取失败
        """
        self._ensure_started()

        try:
            MessageQueueClass = RocketMQClasses.get_message_queue()
            mq = MessageQueueClass(queue.topic, queue.broker_name, queue.queue_id)

            pull_result = self._consumer.pull(
                mq, sub_expression, offset, max_nums
            )
            return JavaConverter.to_pull_result(pull_result)
        except PullMessageError:
            raise
        except Exception as e:
            raise PullMessageError(f"拉取消息失败: {e}", cause=e)

    # ------------------------------------------------------------------ #
    #  位点管理
    # ------------------------------------------------------------------ #

    def update_offset(self, queue: QueueInfo, offset: int) -> None:
        """
        更新消费位点

        Args:
            queue:  队列信息
            offset: 新的消费位点
        """
        self._ensure_started()

        try:
            MessageQueueClass = RocketMQClasses.get_message_queue()
            mq = MessageQueueClass(queue.topic, queue.broker_name, queue.queue_id)
            self._consumer.updateConsumeOffset(mq, offset)
        except Exception as e:
            logger.warning("更新消费位点失败: %s", e)
            raise

    def get_offset(self, queue: QueueInfo) -> int:
        """获取当前消费位点"""
        self._ensure_started()

        try:
            MessageQueueClass = RocketMQClasses.get_message_queue()
            mq = MessageQueueClass(queue.topic, queue.broker_name, queue.queue_id)
            return int(self._consumer.fetchConsumeOffset(mq, False))
        except Exception as e:
            logger.warning("获取消费位点失败: %s", e)
            raise

    # ------------------------------------------------------------------ #
    #  上下文管理器
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "PullConsumer":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.shutdown()

    # ------------------------------------------------------------------ #
    #  内部
    # ------------------------------------------------------------------ #

    def _ensure_started(self) -> None:
        if not self._started:
            raise RuntimeError("PullConsumer 未启动，请先调用 start()")

    @property
    def is_started(self) -> bool:
        return self._started
