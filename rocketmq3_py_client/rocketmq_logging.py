"""
RocketMQ Java 客户端日志配置

背景
----
RocketMQ 3.2.6 的 ``com.alibaba.rocketmq.client.log.ClientLogger`` 在**类加载时**
（static 块）完成日志配置，支持以下开关（见 3.2.6 源码）::

    -Drocketmq.client.log.loadconfig=true|false   # 是否加载日志配置，默认 true
    -Drocketmq.client.log.configFile=<path>       # 自定义 logback / log4j 配置文件
        环境变量等价写法：ROCKETMQ_CLIENT_LOG_CONFIGFILE

由此得出两个关键约束：

1. **必须在 JVM 启动时注入**：配置是在类加载的 static 块里读取的，
   JVM 启动后再 ``System.setProperty`` 已经无效。因此本模块把参数拼进
   ``jpype.startJVM`` 的 ``-D`` 参数里，而不是启动后设置。
2. **依赖 slf4j 绑定**：``ClientLogger`` 只对两种绑定生效 ——
   logback（``ch.qos.logback.classic.LoggerContext``）或
   log4j（``org.slf4j.impl.Log4jLoggerFactory``）。若 classpath 里没有任何日志实现，
   slf4j 走 NOP（静默），此时无论怎么配置都不会有日志输出。

默认行为（未做任何日志配置时）
------------------------------
``ClientLogger`` 会加载 Jar 内置的 ``logback_rocketmq_client.xml`` /
``log4j_rocketmq_client.xml``，其中 ``RocketmqClient`` / ``RocketmqCommon`` /
``RocketmqRemoting`` 三个 logger 级别**固定为 INFO**，并写入
``${user.home}/logs/rocketmqlogs/rocketmq_client.log``。

心跳日志（如 client 心跳、rebalance、broker 地址变更）正是以 INFO 级别由
``RocketmqClient`` / ``RocketmqRemoting`` 打印 —— 这就是日志刷屏的来源。

本模块的行为
------------
* 用户显式配置了日志（级别 / 路径 / 自带 xml）时：根据 classpath 中实际的日志
  实现生成一份 logback 或 log4j 配置文件，并通过
  ``-Drocketmq.client.log.configFile`` 注入 JVM。
* 用户**未**做任何日志配置时：完全不干预，保持 RocketMQ 原生默认行为（向后兼容）。

支持的环境变量::

    ROCKETMQ_CLIENT_LOG_LEVEL       日志级别：TRACE/DEBUG/INFO/WARN/ERROR/OFF（默认不干预）
    ROCKETMQ_CLIENT_LOG_PATH        日志文件绝对路径（默认 ~/logs/rocketmqlogs/rocketmq_client.log）
    ROCKETMQ_CLIENT_LOG_CONFIGFILE  用户自带的 logback/log4j xml，优先级最高
    ROCKETMQ_CLIENT_LOG_CONSOLE     是否同时输出到控制台，true/false（默认 false）
"""

from __future__ import annotations

import logging
import os
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

# RocketMQ 3.x 客户端使用的三个 logger（见 common/constant/LoggerName.java 与 RemotingHelper）
ROCKETMQ_LOGGER_NAMES: Tuple[str, ...] = (
    "RocketmqClient",
    "RocketmqCommon",
    "RocketmqRemoting",
)

# 合法的日志级别（logback 与 log4j 交集）
VALID_LOG_LEVELS: Tuple[str, ...] = (
    "ALL",
    "TRACE",
    "DEBUG",
    "INFO",
    "WARN",
    "ERROR",
    "OFF",
)

DEFAULT_LOG_PATH = os.path.join(
    os.path.expanduser("~"), "logs", "rocketmqlogs", "rocketmq_client.log"
)


# ------------------------------------------------------------------ #
#  工具
# ------------------------------------------------------------------ #


def normalize_level(level: Optional[str]) -> Optional[str]:
    """校验并规范化日志级别（转大写）。非法值抛 ValueError。"""
    if level is None:
        return None
    normalized = level.strip().upper()
    if normalized not in VALID_LOG_LEVELS:
        raise ValueError(
            f"非法的日志级别: {level!r}，可选值: {', '.join(VALID_LOG_LEVELS)}"
        )
    return normalized


def detect_logging_backend(jar_files: List[str]) -> Optional[str]:
    """
    根据 JAR 列表判断 classpath 里实际生效的 slf4j 绑定。

    Args:
        jar_files: JAR 文件路径列表

    Returns:
        'logback' | 'log4j' | None（None 表示未发现任何日志实现）
    """
    lowered = [os.path.basename(p).lower() for p in jar_files]
    has_logback = any(
        name.startswith("logback-classic") or name.startswith("logback-core")
        for name in lowered
    )
    # slf4j-log4j12 才是把 slf4j 桥到 log4j 的绑定 jar
    has_log4j = any(
        name.startswith("slf4j-log4j12") or name.startswith("log4j-")
        for name in lowered
    )

    if has_logback:
        return "logback"
    if has_log4j:
        return "log4j"
    return None


# ------------------------------------------------------------------ #
#  配置文件渲染
# ------------------------------------------------------------------ #


def _safe_path(path: str) -> str:
    """规范化路径并做 XML 转义；统一转 POSIX 分隔符避免 Windows 反斜杠被吞。"""
    from xml.sax.saxutils import escape

    return escape(os.path.normpath(path).replace("\\", "/"))


def render_logback_config(
    level: str,
    log_path: str,
    console: bool = False,
    max_file_size: str = "100MB",
    max_backup_index: int = 10,
) -> str:
    """渲染 logback 配置 XML

    三个 RocketMQ logger 均为 ``additivity=false``（与内置配置一致，避免重复输出），
    并显式配置 root，防止 logback 在缺少 root 配置时回退到
    「DEBUG 级别 + ConsoleAppender」的默认行为（那正是日志刷到控制台的常见原因）。
    """
    file_path = _safe_path(log_path)
    index_path = _safe_path(
        os.path.join(os.path.dirname(log_path), "otherdays", "rocketmq_client")
    )

    loggers = "\n".join(
        f'    <logger name="{name}" additivity="false" level="{level}">\n'
        f'        <appender-ref ref="RocketmqClientAppender" />\n'
        f"    </logger>"
        for name in ROCKETMQ_LOGGER_NAMES
    )

    console_appender = ""
    console_ref = ""
    if console:
        console_appender = """
    <appender name="RocketmqClientConsole" class="ch.qos.logback.core.ConsoleAppender">
        <encoder>
            <pattern>%d{yyyy-MM-dd HH:mm:ss.SSS} %p %t - %m%n</pattern>
            <charset class="java.nio.charset.Charset">UTF-8</charset>
        </encoder>
    </appender>
"""
        console_ref = '\n        <appender-ref ref="RocketmqClientConsole" />'

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration debug="false">
    <appender name="RocketmqClientAppender" class="ch.qos.logback.core.rolling.RollingFileAppender">
        <file>{file_path}</file>
        <append>true</append>
        <rollingPolicy class="ch.qos.logback.core.rolling.FixedWindowRollingPolicy">
            <fileNamePattern>{index_path}.%i.log</fileNamePattern>
            <minIndex>1</minIndex>
            <maxIndex>{max_backup_index}</maxIndex>
        </rollingPolicy>
        <triggeringPolicy class="ch.qos.logback.core.rolling.SizeBasedTriggeringPolicy">
            <maxFileSize>{max_file_size}</maxFileSize>
        </triggeringPolicy>
        <encoder>
            <pattern>%d{{yyyy-MM-dd HH:mm:ss.SSS}} %p %t - %m%n</pattern>
            <charset class="java.nio.charset.Charset">UTF-8</charset>
        </encoder>
    </appender>
{console_appender}
{loggers}

    <root level="{level}">
        <appender-ref ref="RocketmqClientAppender" />{console_ref}
    </root>
</configuration>
"""


def render_log4j_config(
    level: str,
    log_path: str,
    console: bool = False,
    max_file_size: str = "1073741824",
    max_backup_index: int = 10,
) -> str:
    """渲染 log4j 配置 XML（DOMConfigurator 格式）

    说明：log4j 的 root 若无任何 appender 会打印
    ``log4j:WARN No appenders could be found``，故 root 始终挂载文件 appender。
    """
    file_path = _safe_path(log_path)

    loggers = "\n".join(
        f'    <logger name="{name}" additivity="false">\n'
        f'        <level value="{level}" />\n'
        f'        <appender-ref ref="RocketmqClientAppender" />\n'
        f"    </logger>"
        for name in ROCKETMQ_LOGGER_NAMES
    )

    console_appender = ""
    console_ref = ""
    if console:
        console_appender = """
    <appender name="RocketmqClientConsole" class="org.apache.log4j.ConsoleAppender">
        <param name="target" value="System.out" />
        <param name="encoding" value="UTF-8" />
        <layout class="org.apache.log4j.PatternLayout">
            <param name="ConversionPattern" value="%d{yyyy-MM-dd HH:mm:ss,SSS} %p %c{1} - %m%n" />
        </layout>
    </appender>
"""
        console_ref = '\n        <appender-ref ref="RocketmqClientConsole" />'

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE log4j:configuration SYSTEM "log4j.dtd">
<log4j:configuration xmlns:log4j="http://jakarta.apache.org/log4j/">
    <appender name="RocketmqClientAppender" class="org.apache.log4j.RollingFileAppender">
        <param name="file" value="{file_path}" />
        <param name="append" value="true" />
        <param name="encoding" value="UTF-8" />
        <param name="maxFileSize" value="{max_file_size}" />
        <param name="maxBackupIndex" value="{max_backup_index}" />
        <layout class="org.apache.log4j.PatternLayout">
            <param name="ConversionPattern" value="%d{{yyyy-MM-dd HH:mm:ss,SSS}} %p %c{{1}} - %m%n" />
        </layout>
    </appender>
{console_appender}
{loggers}

    <root>
        <level value="{level}" />
        <appender-ref ref="RocketmqClientAppender" />{console_ref}
    </root>
</log4j:configuration>
"""


# ------------------------------------------------------------------ #
#  对外主入口
# ------------------------------------------------------------------ #


def build_log_jvm_args(
    jar_files: List[str],
    log_level: Optional[str] = None,
    log_path: Optional[str] = None,
    log_config_file: Optional[str] = None,
    log_console: bool = False,
) -> List[str]:
    """
    生成注入 JVM 的日志相关 ``-D`` 参数。

    Args:
        jar_files:       classpath 中的 JAR 列表（用于探测日志实现）
        log_level:       日志级别，None 表示不干预
        log_path:        日志文件路径
        log_config_file: 用户自带的 xml 配置（优先级最高，存在时忽略其他返回值逻辑）
        log_console:     是否额外输出到控制台

    Returns:
        追加到 jvm_args 的参数列表；无需干预时返回空列表。
    """
    # 情况一：用户自带配置文件，直接使用（RocketMQ 原生环境变量能力）
    if log_config_file:
        if not os.path.isfile(log_config_file):
            logger.warning(
                "ROCKETMQ_CLIENT_LOG_CONFIGFILE 指向的文件不存在，将回退到 RocketMQ 默认日志配置: %s",
                log_config_file,
            )
            return []
        logger.info(
            "使用自定义 RocketMQ 日志配置 | config_file=%s", log_config_file
        )
        return [
            "-Drocketmq.client.log.loadconfig=true",
            f"-Drocketmq.client.log.configFile={os.path.abspath(log_config_file)}",
        ]

    # 情况二：完全未配置，保持 RocketMQ 原生默认行为
    if log_level is None and log_path is None:
        return []

    backend = detect_logging_backend(jar_files)
    if backend is None:
        logger.warning(
            "已设置 RocketMQ 日志配置，但 classpath 中未发现任何日志实现 JAR "
            "(logback-classic / slf4j-log4j12)。slf4j 此时走 NOP 绑定，日志配置不会生效；"
            "请将对应 JAR 放入 lib_path 目录，或改用 ROCKETMQ_CLIENT_LOG_CONFIGFILE。"
        )
        return []

    level = log_level or "INFO"
    target_path = log_path or DEFAULT_LOG_PATH

    if backend == "logback":
        content = render_logback_config(level, target_path, console=log_console)
        config_file = os.path.join(
            os.path.dirname(target_path) or ".", "rocketmq_client_logback.xml"
        )
    else:
        content = render_log4j_config(level, target_path, console=log_console)
        config_file = os.path.join(
            os.path.dirname(target_path) or ".", "rocketmq_client_log4j.xml"
        )

    try:
        os.makedirs(os.path.dirname(config_file) or ".", exist_ok=True)
        os.makedirs(os.path.dirname(target_path) or ".", exist_ok=True)
        with open(config_file, "w", encoding="utf-8") as fp:
            fp.write(content)
    except OSError as e:
        logger.warning("写入 RocketMQ 日志配置文件失败，将回退默认配置: %s", e)
        return []

    logger.info(
        "已生成 RocketMQ 日志配置 | backend=%s | level=%s | file=%s | console=%s",
        backend,
        level,
        target_path,
        log_console,
    )

    return [
        "-Drocketmq.client.log.loadconfig=true",
        f"-Drocketmq.client.log.configFile={os.path.abspath(config_file)}",
    ]
