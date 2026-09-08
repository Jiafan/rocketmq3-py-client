"""
RocketMQ 3.2.6 Push 消费者（观察者模式）

Broker 主动推送消息到消费者，通过注册监听器（回调函数）处理消息。
适用于实时消费场景，无需手动管理 offset。
"""

from __future__ import annotations

import logging
from typing import Callable, List, Optional, Union

from .config import ClientConfig
from .converter import JavaConverter
from .exceptions import ConsumerStartError, ConsumeMessageError
from .java_classes import RocketMQClasses
from .jvm_manager import JVMManager
from .models import PulledMessage

logger = logging.getLogger(__name__)

# 回调函数签名：接收消息列表，返回 True=消费成功，False=稍后重试
MessageHandler = Callable[[List[PulledMessage]], bool]


class PushConsumer:
    """
    Push 模式消费者

    用法::

        consumer = PushConsumer("my_group", "127.0.0.1:9876", "my_topic")

        @consumer.register_handler
        def handle(messages: list[PulledMessage]) -> bool:
            for msg in messages:
                print(msg.msg_id, msg.body)
            return True  # 消费成功

        consumer.start()
    """

    def __init__(
        self,
        consumer_group: str,
        namesrv_addr: str,
        topic: str,
        sub_expression: str = "*",
        config: Optional[ClientConfig] = None,
    ) -> None:
        """
        Args:
            consumer_group:  消费者组名
            namesrv_addr:    NameServer 地址
            topic:           订阅主题
            sub_expression:  订阅表达式（标签过滤），'*' 表示全部
            config:          全局配置
        """
        self.consumer_group = consumer_group
        self.namesrv_addr = namesrv_addr
        self.topic = topic
        self.sub_expression = sub_expression
        self._config = config or ClientConfig(namesrv_addr=namesrv_addr)
        self._jvm = JVMManager()
        self._consumer = None
        self._started = False
        self._handler: Optional[MessageHandler] = None
        self._java_listener = None

    # ------------------------------------------------------------------ #
    #  监听器注册
    # ------------------------------------------------------------------ #

    def register_handler(self, handler: MessageHandler) -> MessageHandler:
        """
        注册消息处理回调（也可作为装饰器使用）

        Args:
            handler: 处理函数，接收 List[PulledMessage]，返回 bool
                     True  = 消费成功
                     False = 消费失败，稍后重试

        Returns:
            handler（原样返回，支持装饰器用法）
        """
        self._handler = handler
        return handler

    # ------------------------------------------------------------------ #
    #  生命周期
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        """启动 Push 消费者"""
        if self._started:
            return

        if self._handler is None:
            raise ConsumerStartError(
                "未注册消息处理回调，请先调用 register_handler()"
            )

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
            ConsumerClass = RocketMQClasses.get_push_consumer()
            self._consumer = ConsumerClass(self.consumer_group)
            self._consumer.setNamesrvAddr(self.namesrv_addr)
            self._consumer.subscribe(self.topic, self.sub_expression)

            # 创建并注册 Java 监听器适配器
            self._java_listener = self._create_listener()
            self._consumer.registerMessageListener(self._java_listener)

            self._consumer.start()
            self._started = True
            logger.info(
                "PushConsumer 启动成功 | group=%s | topic=%s | expr=%s",
                self.consumer_group,
                self.topic,
                self.sub_expression,
            )
        except ConsumerStartError:
            raise
        except Exception as e:
            raise ConsumerStartError(f"PushConsumer 启动失败: {e}", cause=e)

    def shutdown(self) -> None:
        """关闭 Push 消费者"""
        if not self._started:
            return
        try:
            if self._consumer:
                self._consumer.shutdown()
        except Exception as e:
            logger.warning("关闭 PushConsumer 时出错: %s", e)
        finally:
            self._started = False
            logger.info("PushConsumer 已关闭 | group=%s", self.consumer_group)

    # ------------------------------------------------------------------ #
    #  上下文管理器
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "PushConsumer":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.shutdown()

    # ------------------------------------------------------------------ #
    #  内部：创建 Java 监听器适配器
    # ------------------------------------------------------------------ #

    def _create_listener(self):
        """
        创建 Java MessageListenerConcurrently 实现，
        内部调用 Python 回调并转换返回值。
        """
        from jpype import JImplements, JOverride

        listener_interface = RocketMQClasses.get_message_listener_concurrently()
        consume_status = RocketMQClasses.get_consume_concurrently_status()
        handler = self._handler  # 捕获到闭包

        @JImplements(listener_interface)
        class _PythonListener:
            @JOverride
            def consumeMessage(self, msgs, context):
                try:
                    # Java 消息列表 → Python 模型
                    messages = JavaConverter.to_pulled_message_list(msgs)

                    # 调用用户回调
                    success = handler(messages)

                    if success:
                        return consume_status.CONSUME_SUCCESS
                    else:
                        return consume_status.RECONSUME_LATER
                except Exception as e:
                    logger.error("消息处理异常: %s", e, exc_info=True)
                    return consume_status.RECONSUME_LATER

        return _PythonListener()

    # ------------------------------------------------------------------ #
    #  状态
    # ------------------------------------------------------------------ #

    @property
    def is_started(self) -> bool:
        return self._started
