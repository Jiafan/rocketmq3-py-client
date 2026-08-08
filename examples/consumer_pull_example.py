"""Pull 消费者示例"""

import logging

from rocketmq3_py_client import ClientConfig, PullConsumer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main():
    config = ClientConfig(
        namesrv_addr="127.0.0.1:9876",
        # lib_path 不传则自动读取环境变量 ROCKETMQ_LIB_PATH，未设置时回退 /opt/rocketmq3/lib
    )

    with PullConsumer("test_pull_consumer", "127.0.0.1:9876", config=config) as consumer:
        # 获取 Topic 的所有队列
        queues = consumer.fetch_message_queues("test_topic")
        print(f"队列数量: {len(queues)}")

        for queue in queues:
            print(f"\n拉取队列: broker={queue.broker_name}, queue_id={queue.queue_id}")

            # 从最小位点开始拉取
            result = consumer.pull(queue=queue, offset=0, max_nums=32)

            print(f"  拉取状态: {result.pull_status}")
            print(f"  下次偏移: {result.next_begin_offset}")
            print(f"  消息数量: {len(result.messages)}")

            for msg in result.messages:
                print(f"  msg_id={msg.msg_id}, body={msg.body[:100]}")

            # 更新消费位点
            consumer.update_offset(queue, result.next_begin_offset)


if __name__ == "__main__":
    main()
