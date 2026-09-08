"""生产者示例"""

import json
import logging

from rocketmq3_py_client import ClientConfig, Producer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main():
    config = ClientConfig(
        namesrv_addr="127.0.0.1:9876",
        # lib_path 不传则自动读取环境变量 ROCKETMQ_LIB_PATH，未设置时回退 /opt/rocketmq3/lib
        # 如需覆盖可显式传入：lib_path="/your/path"
        send_retry_times=3,
        send_timeout_ms=5000,
        # RocketMQ Java 客户端日志：心跳等 INFO 日志刷屏时可降级为 WARN/ERROR
        # 也可用环境变量替代：
        #   export ROCKETMQ_CLIENT_LOG_LEVEL=WARN
        #   export ROCKETMQ_CLIENT_LOG_PATH=/var/log/myapp/rocketmq_client.log
        # 注意：需在创建 Producer 之前设置（JVM 启动时注入），且 lib_path 下要有
        # logback/log4j 实现 JAR，详见 README「RocketMQ Java 客户端日志配置」
        # log_level="WARN",
        # log_path="/var/log/myapp/rocketmq_client.log",
    )

    # 使用 with 语句自动管理生命周期
    with Producer("test_producer_group", "127.0.0.1:9876", config=config) as producer:
        # 同步发送
        body = json.dumps({"user_id": 12345, "action": "login"}).encode("utf-8")
        result = producer.send(
            topic="test_topic",
            body=body,
            tags="user_event",
            keys="key_12345",
        )
        print(f"同步发送结果: {result}")

        # 单向发送
        producer.send_oneway("test_topic", b"oneway message", tags="fast")
        print("单向发送完成")

        # 异步发送
        def on_success(r):
            print(f"异步发送成功: {r}")

        def on_error(e):
            print(f"异步发送失败: {e}")

        producer.send_async(
            topic="test_topic",
            body=b"async message",
            callback=on_success,
            error_callback=on_error,
            tags="async",
        )
        print("异步发送已提交")


if __name__ == "__main__":
    main()
