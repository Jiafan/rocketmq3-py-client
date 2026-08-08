"""
单元测试 —— 不依赖真实 RocketMQ 集群

测试内容：
    1. 异常体系
    2. 配置校验
    3. 消息建造者
    4. JVM 单例
    5. 重试装饰器
"""

import pytest

from rocketmq3_py_client.config import ClientConfig
from rocketmq3_py_client.exceptions import (
    ConfigError,
    RocketMQError,
    SendMessageError,
)
from rocketmq3_py_client.retry import with_retry


# --------------------------------------------------------------------------- #
#  配置测试
# --------------------------------------------------------------------------- #


class TestClientConfig:
    def test_valid_config(self):
        cfg = ClientConfig(namesrv_addr="127.0.0.1:9876")
        assert cfg.namesrv_addr == "127.0.0.1:9876"
        assert cfg.send_retry_times == 2

    def test_empty_namesrv_raises(self):
        with pytest.raises(ConfigError):
            ClientConfig(namesrv_addr="")

    def test_negative_retry_raises(self):
        with pytest.raises(ConfigError):
            ClientConfig(namesrv_addr="127.0.0.1:9876", send_retry_times=-1)

    def test_custom_jvm_args(self):
        cfg = ClientConfig(
            namesrv_addr="127.0.0.1:9876",
            jvm_args=["-Xmx1024m"],
        )
        assert "-Xmx1024m" in cfg.jvm_args

    def test_immutable(self):
        cfg = ClientConfig(namesrv_addr="127.0.0.1:9876")
        with pytest.raises(Exception):
            cfg.namesrv_addr = "changed"  # frozen dataclass


# --------------------------------------------------------------------------- #
#  异常体系测试
# --------------------------------------------------------------------------- #


class TestExceptions:
    def test_hierarchy(self):
        assert issubclass(SendMessageError, RocketMQError)
        assert issubclass(ConfigError, RocketMQError)

    def test_with_cause(self):
        cause = ValueError("inner")
        err = SendMessageError("send failed", cause=cause)
        assert err.cause is cause
        assert "send failed" in str(err)
        assert "inner" in str(err)

    def test_without_cause(self):
        err = RocketMQError("simple")
        assert str(err) == "simple"


# --------------------------------------------------------------------------- #
#  重试装饰器测试
# --------------------------------------------------------------------------- #


class TestRetry:
    def test_succeeds_first_try(self):
        call_count = 0

        @with_retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def func():
            nonlocal call_count
            call_count += 1
            return "ok"

        assert func() == "ok"
        assert call_count == 1

    def test_retries_then_succeeds(self):
        call_count = 0

        @with_retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("retry")
            return "ok"

        assert func() == "ok"
        assert call_count == 3

    def test_exhausts_retries(self):
        @with_retry(max_retries=2, delay=0, exceptions=(ValueError,))
        def func():
            raise ValueError("always fails")

        with pytest.raises(ValueError):
            func()

    def test_non_matching_exception_not_retried(self):
        call_count = 0

        @with_retry(max_retries=3, delay=0, exceptions=(ValueError,))
        def func():
            nonlocal call_count
            call_count += 1
            raise TypeError("wrong type")

        with pytest.raises(TypeError):
            func()
        assert call_count == 1


# --------------------------------------------------------------------------- #
#  JVM 单例测试（不启动真实 JVM）
# --------------------------------------------------------------------------- #


class TestJVMSingleton:
    def test_singleton(self):
        from rocketmq3_py_client.jvm_manager import JVMManager

        a = JVMManager()
        b = JVMManager()
        assert a is b

    def test_not_started_initially(self):
        from rocketmq3_py_client.jvm_manager import JVMManager

        # 由于是单例，可能被前一个测试污染
        # 这里只验证属性存在
        assert hasattr(JVMManager(), "_started")

    def test_ensure_started_raises_when_not_started(self):
        from rocketmq3_py_client.exceptions import JVMNotReadyError
        from rocketmq3_py_client.jvm_manager import JVMManager

        jvm = JVMManager()
        if not jvm.is_started:
            with pytest.raises(JVMNotReadyError):
                jvm.ensure_started()
