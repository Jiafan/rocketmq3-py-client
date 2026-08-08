"""
集成/回归测试 —— PullConsumer 位点查询

回归目标：
    https://github.com/... 修复 PullConsumer.get_offset 调用了 RocketMQ 3.2.6
    不存在的 DefaultMQPullConsumer.getConsumeOffset 方法，正确方法应为
    fetchConsumeOffset(MessageQueue, boolean)。

本测试通过 mock 掉 JVM / Java 类，验证 get_offset 调用的是
fetchConsumeOffset 而非 getConsumeOffset，可在无真实集群环境运行。
"""

from unittest.mock import MagicMock, patch

import pytest

from rocketmq3_py_client.consumer_pull import PullConsumer
from rocketmq3_py_client.models import QueueInfo


def _make_started_consumer():
    """构造一个已 'start' 的 PullConsumer，但其底层 Java 对象被 mock 替换。"""
    consumer = PullConsumer("test_pull_group", "127.0.0.1:9876")
    # 跳过真实 JVM 启动与 Java 对象创建
    consumer._started = True
    consumer._consumer = MagicMock()
    return consumer


class TestPullConsumerOffset:
    @patch("rocketmq3_py_client.consumer_pull.RocketMQClasses.get_message_queue")
    def test_get_offset_uses_fetchConsumeOffset(self, mock_get_mq):
        # get_message_queue 返回 MagicMock，其构造出的 mq 对象可任意传入 Java 方法
        mock_get_mq.return_value = MagicMock()
        consumer = _make_started_consumer()

        # 模拟 broker 返回当前位点 42
        consumer._consumer.fetchConsumeOffset.return_value = 42

        q = QueueInfo(broker_name="broker-a", queue_id=0, topic="test_topic")

        result = consumer.get_offset(q)

        # 关键断言：必须调用 fetchConsumeOffset（而非旧的错误方法名 getConsumeOffset）
        consumer._consumer.fetchConsumeOffset.assert_called_once()
        args, kwargs = consumer._consumer.fetchConsumeOffset.call_args
        assert args[0] is not None, "应传入 MessageQueue 参数"
        # 第二个布尔参数 whetherResetOffset
        assert args[1] is False

        # 不应再调用不存在的 getConsumeOffset
        assert not hasattr(consumer._consumer, "getConsumeOffset") or \
            consumer._consumer.getConsumeOffset.call_count == 0

        assert result == 42

    def test_get_offset_when_jvm_not_started_raises(self):
        consumer = PullConsumer("test_pull_group2", "127.0.0.1:9876")
        # _started 为 False 且 _consumer 为 None
        q = QueueInfo(broker_name="broker-a", queue_id=0, topic="test_topic")
        with pytest.raises(RuntimeError):
            consumer.get_offset(q)
