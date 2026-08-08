"""
Java 类加载器（工厂模式 + 缓存）

职责：
    1. 统一加载 RocketMQ 3.2.6 Java 类（com.alibaba.rocketmq.* 旧命名空间）
    2. 按需加载 + 缓存，避免重复 JClass 调用
    3. 提供便捷的领域方法获取常用类
"""

from __future__ import annotations

import logging
from typing import Dict, Type

from .jvm_manager import JVMManager

logger = logging.getLogger(__name__)


class RocketMQClasses:
    """
    RocketMQ Java 类工厂

    通过 ``get(class_name)`` 获取任意 Java 类，首次加载后缓存。
    领域便捷方法（如 ``get_producer()``）封装了常用类名。
    """

    _classes: Dict[str, Type] = {}
    _lock = __import__("threading").Lock()

    # ------------------------------------------------------------------ #
    #  核心加载方法
    # ------------------------------------------------------------------ #

    @classmethod
    def get(cls, class_name: str):
        """
        获取 Java 类（带缓存）

        Args:
            class_name: 完整 Java 类名，如 'com.alibaba.rocketmq.client.producer.DefaultMQProducer'

        Returns:
            JPype JClass 对象
        """
        if class_name in cls._classes:
            return cls._classes[class_name]

        with cls._lock:
            if class_name in cls._classes:
                return cls._classes[class_name]

            # 确保 JVM 已就绪
            JVMManager().ensure_started()

            from jpype import JClass

            logger.debug("加载 Java 类: %s", class_name)
            java_class = JClass(class_name)
            cls._classes[class_name] = java_class
            return java_class

    @classmethod
    def clear_cache(cls) -> None:
        """清空类缓存（主要用于测试）"""
        with cls._lock:
            cls._classes.clear()

    # ------------------------------------------------------------------ #
    #  便捷方法 —— 按领域分组
    # ------------------------------------------------------------------ #

    # --- 生产者 ---
    @classmethod
    def get_producer(cls):
        """DefaultMQProducer"""
        return cls.get("com.alibaba.rocketmq.client.producer.DefaultMQProducer")

    @classmethod
    def get_send_result(cls):
        """SendResult"""
        return cls.get("com.alibaba.rocketmq.client.producer.SendResult")

    @classmethod
    def get_send_status(cls):
        """SendStatus"""
        return cls.get("com.alibaba.rocketmq.client.producer.SendStatus")

    @classmethod
    def get_send_callback(cls):
        """SendCallback 接口"""
        return cls.get("com.alibaba.rocketmq.client.producer.SendCallback")

    # --- 消费者 ---
    @classmethod
    def get_push_consumer(cls):
        """DefaultMQPushConsumer"""
        return cls.get("com.alibaba.rocketmq.client.consumer.DefaultMQPushConsumer")

    @classmethod
    def get_pull_consumer(cls):
        """DefaultMQPullConsumer"""
        return cls.get("com.alibaba.rocketmq.client.consumer.DefaultMQPullConsumer")

    @classmethod
    def get_pull_result(cls):
        """PullResult"""
        return cls.get("com.alibaba.rocketmq.client.consumer.PullResult")

    @classmethod
    def get_pull_status(cls):
        """PullStatus"""
        return cls.get("com.alibaba.rocketmq.client.consumer.PullStatus")

    @classmethod
    def get_consume_concurrently_status(cls):
        """ConsumeConcurrentlyStatus"""
        return cls.get(
            "com.alibaba.rocketmq.client.consumer.listener.ConsumeConcurrentlyStatus"
        )

    @classmethod
    def get_message_listener_concurrently(cls):
        """MessageListenerConcurrently 接口"""
        return cls.get(
            "com.alibaba.rocketmq.client.consumer.listener.MessageListenerConcurrently"
        )

    # --- 消息模型 ---
    @classmethod
    def get_message(cls):
        """Message"""
        return cls.get("com.alibaba.rocketmq.common.message.Message")

    @classmethod
    def get_message_queue(cls):
        """MessageQueue"""
        return cls.get("com.alibaba.rocketmq.common.message.MessageQueue")

    @classmethod
    def get_message_ext(cls):
        """MessageExt"""
        return cls.get("com.alibaba.rocketmq.common.message.MessageExt")
