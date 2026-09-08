"""
RocketMQ 3.2.6 生产者

特性：
    - 策略模式：同步 / 异步 / 单向 三种发送方式
    - 重试机制：发送失败自动重试
    - 上下文管理器：支持 with 语句自动关闭
    - 线程安全：send 方法可并发调用
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional, Union

from .config import ClientConfig
from .converter import JavaConverter
from .exceptions import ProducerStartError, SendMessageError
from .java_classes import RocketMQClasses
from .jvm_manager import JVMManager
from .models import MessageBuilder, MessageResult
from .retry import with_retry

logger = logging.getLogger(__name__)


class Producer:
    """
    RocketMQ 生产者

    用法::

        with Producer("my_group", "127.0.0.1:9876") as producer:
            result = producer.send("topic", b'{"id": 1}', tags="tag_a")

    也可手动管理生命周期::

        producer = Producer("my_group", "127.0.0.1:9876")
        producer.start()
        try:
            producer.send(...)
        finally:
            producer.shutdown()
    """

    def __init__(
        self,
        producer_group: str,
        namesrv_addr: str,
        config: Optional[ClientConfig] = None,
    ) -> None:
        """
        Args:
            producer_group: 生产者组名
            namesrv_addr:   NameServer 地址
            config:         全局配置（可选，不传则使用默认值）
        """
        self.producer_group = producer_group
        self.namesrv_addr = namesrv_addr
        self._config = config or ClientConfig(namesrv_addr=namesrv_addr)
        self._jvm = JVMManager()
        self._producer = None
        self._started = False
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    #  生命周期
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        """启动生产者"""
        if self._started:
            logger.debug("Producer 已启动，跳过")
            return

        # 确保 JVM 就绪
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
            ProducerClass = RocketMQClasses.get_producer()
            self._producer = ProducerClass(self.producer_group)
            self._producer.setNamesrvAddr(self.namesrv_addr)
            self._producer.setRetryTimesWhenSendFailed(self._config.send_retry_times)
            self._producer.setSendMsgTimeout(self._config.send_timeout_ms)
            self._producer.start()
            self._started = True
            logger.info(
                "Producer 启动成功 | group=%s | namesrv=%s",
                self.producer_group,
                self.namesrv_addr,
            )
        except Exception as e:
            raise ProducerStartError(f"生产者启动失败: {e}", cause=e)

    def shutdown(self) -> None:
        """关闭生产者"""
        if not self._started:
            return
        with self._lock:
            if not self._started:
                return
            try:
                if self._producer:
                    self._producer.shutdown()
            except Exception as e:
                logger.warning("关闭 Producer 时出错: %s", e)
            finally:
                self._started = False
                logger.info("Producer 已关闭 | group=%s", self.producer_group)

    # ------------------------------------------------------------------ #
    #  发送 —— 同步（带重试）
    # ------------------------------------------------------------------ #

    @with_retry(max_retries=2, delay=0.3, exceptions=(SendMessageError,))
    def send(
        self,
        topic: str,
        body: Union[bytes, str],
        tags: Optional[str] = None,
        keys: Optional[str] = None,
        delay_time_level: Optional[int] = None,
    ) -> MessageResult:
        """
        同步发送消息

        Args:
            topic:            主题
            body:             消息体（bytes 或 str）
            tags:             消息标签
            keys:             消息业务 key
            delay_time_level: 延迟级别 (1-18)

        Returns:
            MessageResult 发送结果

        Raises:
            SendMessageError: 发送失败
            RuntimeError:     生产者未启动
        """
        self._ensure_started()

        try:
            msg = (
                MessageBuilder()
                .topic(topic)
                .body(body)
                .tags(tags)
                .keys(keys)
                .delay_level(delay_time_level)
                .build()
            )

            send_result = self._producer.send(msg)
            return JavaConverter.to_message_result(send_result)
        except SendMessageError:
            raise
        except Exception as e:
            raise SendMessageError(f"消息发送失败: {e}", cause=e)

    # ------------------------------------------------------------------ #
    #  发送 —— 单向
    # ------------------------------------------------------------------ #

    def send_oneway(
        self,
        topic: str,
        body: Union[bytes, str],
        tags: Optional[str] = None,
        keys: Optional[str] = None,
    ) -> None:
        """
        单向发送（不等待 Broker 响应，最高吞吐）

        Raises:
            SendMessageError: 发送失败
        """
        self._ensure_started()

        try:
            msg = (
                MessageBuilder()
                .topic(topic)
                .body(body)
                .tags(tags)
                .keys(keys)
                .build()
            )
            self._producer.sendOneway(msg)
        except Exception as e:
            raise SendMessageError(f"单向发送失败: {e}", cause=e)

    # ------------------------------------------------------------------ #
    #  发送 —— 异步
    # ------------------------------------------------------------------ #

    def send_async(
        self,
        topic: str,
        body: Union[bytes, str],
        callback: Callable[[MessageResult], None],
        error_callback: Optional[Callable[[Exception], None]] = None,
        tags: Optional[str] = None,
        keys: Optional[str] = None,
    ) -> None:
        """
        异步发送消息

        Args:
            topic:           主题
            body:            消息体
            callback:        发送成功回调，接收 MessageResult
            error_callback:  发送失败回调
            tags:            消息标签
            keys:            消息 key
        """
        self._ensure_started()

        from jpype import JImplements, JOverride

        SendCallbackClass = RocketMQClasses.get_send_callback()

        @JImplements(SendCallbackClass)
        class _AsyncCallback:
            @JOverride
            def onSuccess(self, send_result):
                try:
                    result = JavaConverter.to_message_result(send_result)
                    callback(result)
                except Exception as e:
                    logger.error("异步回调执行失败: %s", e)
                    if error_callback:
                        error_callback(e)

            @JOverride
            def onException(self, e):
                logger.error("异步发送失败: %s", e)
                if error_callback:
                    error_callback(Exception(str(e)))

        try:
            msg = (
                MessageBuilder()
                .topic(topic)
                .body(body)
                .tags(tags)
                .keys(keys)
                .build()
            )
            self._producer.send(msg, _AsyncCallback())
        except Exception as e:
            raise SendMessageError(f"异步发送失败: {e}", cause=e)

    # ------------------------------------------------------------------ #
    #  上下文管理器
    # ------------------------------------------------------------------ #

    def __enter__(self) -> "Producer":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.shutdown()

    # ------------------------------------------------------------------ #
    #  内部
    # ------------------------------------------------------------------ #

    def _ensure_started(self) -> None:
        if not self._started:
            raise RuntimeError("Producer 未启动，请先调用 start() 或使用 with 语句")

    @property
    def is_started(self) -> bool:
        return self._started
