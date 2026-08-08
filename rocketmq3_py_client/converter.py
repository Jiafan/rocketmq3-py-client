"""
对象转换适配器

将 Java 对象转换为 Python 不可变模型，隔离 JPype 细节。
所有 Java → Python 的数据转换都集中在此模块。
"""

from __future__ import annotations

from typing import List

from .models import MessageResult, PullResultInfo, PulledMessage, QueueInfo


class JavaConverter:
    """Java 对象 → Python 模型 转换器"""

    # ------------------------------------------------------------------ #
    #  SendResult
    # ------------------------------------------------------------------ #

    @staticmethod
    def to_message_result(java_send_result) -> MessageResult:
        """Java SendResult → MessageResult"""
        msg_queue = java_send_result.getMessageQueue()
        return MessageResult(
            send_status=str(java_send_result.getSendStatus().name()),
            msg_id=str(java_send_result.getMsgId()),
            offset=int(java_send_result.getQueueOffset()),
            topic=str(msg_queue.getTopic()),
            broker_name=str(msg_queue.getBrokerName()),
            queue_id=int(msg_queue.getQueueId()),
        )

    # ------------------------------------------------------------------ #
    #  MessageQueue 列表
    # ------------------------------------------------------------------ #

    @staticmethod
    def to_queue_list(java_queues) -> List[QueueInfo]:
        """Java Set<MessageQueue> → List[QueueInfo]"""
        result: List[QueueInfo] = []
        for mq in java_queues:
            result.append(
                QueueInfo(
                    topic=str(mq.getTopic()),
                    broker_name=str(mq.getBrokerName()),
                    queue_id=int(mq.getQueueId()),
                )
            )
        return result

    # ------------------------------------------------------------------ #
    #  PullResult
    # ------------------------------------------------------------------ #

    @staticmethod
    def to_pull_result(java_pull_result) -> PullResultInfo:
        """Java PullResult → PullResultInfo"""
        messages: List[PulledMessage] = []

        msg_list = java_pull_result.getMsgFoundList()
        if msg_list:
            for msg in msg_list:
                messages.append(
                    PulledMessage(
                        msg_id=str(msg.getMsgId()),
                        topic=str(msg.getTopic()),
                        tags=str(msg.getTags()) if msg.getTags() else None,
                        keys=str(msg.getKeys()) if msg.getKeys() else None,
                        body=bytes(msg.getBody()),
                        queue_id=int(msg.getQueueId()),
                        offset=int(msg.getQueueOffset()),
                        born_timestamp=int(msg.getBornTimestamp()),
                        store_timestamp=int(msg.getStoreTimestamp()),
                    )
                )

        return PullResultInfo(
            pull_status=str(java_pull_result.getPullStatus().name()),
            next_begin_offset=int(java_pull_result.getNextBeginOffset()),
            min_offset=int(java_pull_result.getMinOffset()),
            max_offset=int(java_pull_result.getMaxOffset()),
            messages=messages,
        )

    # ------------------------------------------------------------------ #
    #  单条消息（Push 消费回调用）
    # ------------------------------------------------------------------ #

    @staticmethod
    def to_pulled_message(msg) -> PulledMessage:
        """单条 Java MessageExt → PulledMessage"""
        return PulledMessage(
            msg_id=str(msg.getMsgId()),
            topic=str(msg.getTopic()),
            tags=str(msg.getTags()) if msg.getTags() else None,
            keys=str(msg.getKeys()) if msg.getKeys() else None,
            body=bytes(msg.getBody()),
            queue_id=int(msg.getQueueId()),
            offset=int(msg.getQueueOffset()),
            born_timestamp=int(msg.getBornTimestamp()),
            store_timestamp=int(msg.getStoreTimestamp()),
        )

    @staticmethod
    def to_pulled_message_list(java_msgs) -> List[PulledMessage]:
        """Java List<MessageExt> → List[PulledMessage]"""
        return [JavaConverter.to_pulled_message(msg) for msg in java_msgs]
