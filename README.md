# rocketmq3-py-client

Python3 RocketMQ 3.x 客户端库，基于 JPype 桥接 RocketMQ Java 客户端。**仅支持 RocketMQ 3.x 老集群**；4.x 及以后请使用官方 `rocketmq-client-python`。

## 特性

- **三种发送模式**：同步、异步、单向（策略模式）
- **两种消费模式**：Pull（主动拉取）、Push（被动推送 / 观察者模式）
- **上下文管理器**：所有客户端支持 `with` 语句，自动释放资源
- **重试机制**：发送失败自动重试，可配置次数和退避策略
- **线程安全**：JVM 单例 + 线程锁
- **完整异常体系**：Java 异常自动翻译为 Python 异常
- **配置驱动**：通过 `ClientConfig` 统一管理参数
- **消息建造者**：链式 API 构建消息

## 环境要求

- Python 3.8+
- JDK 8（RocketMQ 3.2.6 依赖）
- JPype1 >= 1.4.0
- RocketMQ 3.2.6 JAR 包

## 安装

```bash
pip install rocketmq3-py-client
# 或开发模式
pip install -r requirements.txt
pip install -e .
```

## 快速开始

### 生产者

```python
from rocketmq3_py_client import Producer

with Producer("my_group", "127.0.0.1:9876") as producer:
    result = producer.send("topic", b'{"id": 1}', tags="tag_a", keys="key_1")
    print(result)
```

### Push 消费者

```python
from rocketmq3_py_client import PushConsumer

consumer = PushConsumer("cg", "127.0.0.1:9876", "topic")

@consumer.register_handler
def handle(messages):
    for msg in messages:
        print(msg.msg_id, msg.body)
    return True

consumer.start()
```

### Pull 消费者

```python
from rocketmq3_py_client import PullConsumer

with PullConsumer("cg", "127.0.0.1:9876") as consumer:
    queues = consumer.fetch_message_queues("topic")
    for q in queues:
        result = consumer.pull(q, offset=0, max_nums=32)
        for msg in result.messages:
            print(msg.msg_id, msg.body)
```

## 项目结构

```
rocketmq3-py-client/
├── rocketmq3_py_client/
│   ├── __init__.py          # 统一导出
│   ├── config.py            # 配置管理
│   ├── exceptions.py        # 异常体系
│   ├── jvm_manager.py       # JVM 单例管理器
│   ├── java_classes.py      # Java 类工厂（缓存）
│   ├── converter.py         # Java↔Python 对象转换
│   ├── models.py            # 消息模型 + 建造者
│   ├── producer.py          # 生产者（策略模式）
│   ├── consumer_pull.py     # Pull 消费者
│   ├── consumer_push.py     # Push 消费者（观察者）
│   └── retry.py             # 重试装饰器
├── examples/
├── tests/
├── requirements.txt
└── pyproject.toml
```

## 设计模式

| 模式 | 应用 |
|------|------|
| 单例模式 | JVM 生命周期管理 |
| 工厂模式 | Java 类加载与缓存 |
| 适配器模式 | Java 对象 → Python 模型转换 |
| 策略模式 | 同步/异步/单向发送 |
| 观察者模式 | Push 消费者消息监听 |
| 建造者模式 | Message 链式构建 |
| 上下文管理器 | 资源自动释放 |
