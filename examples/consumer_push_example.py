"""Push 消费者示例"""

import logging
import time

from rocketmq3_py_client import ClientConfig, PushConsumer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main():
    config = ClientConfig(
        namesrv_addr="127.0.0.1:9876",
        # lib_path 不传则自动读取环境变量 ROCKETMQ_LIB_PATH，未设置时回退 /opt/rocketmq3/lib
    )

    consumer = PushConsumer(
        consumer_group="test_push_consumer",
        namesrv_addr="127.0.0.1:9876",
        topic="test_topic",
        sub_expression="*",
        config=config,
    )

    # 注册消息处理回调（装饰器风格）
    @consumer.register_handler
    def handle_messages(messages):
        for msg in messages:
            print(f"收到消息: msg_id={msg.msg_id}, topic={msg.topic}, body={msg.body[:100]}")
            # 处理业务逻辑...
        return True  # 返回 True 表示消费成功

    consumer.start()
    print("Push 消费者已启动，按 Ctrl+C 退出...")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在关闭...")
        consumer.shutdown()


if __name__ == "__main__":
    main()
