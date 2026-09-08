"""RocketMQ Java 日志配置单元测试"""

import os
import xml.etree.ElementTree as ET

import pytest

from rocketmq3_py_client.config import ClientConfig
from rocketmq3_py_client.rocketmq_logging import (
    VALID_LOG_LEVELS,
    build_log_jvm_args,
    detect_logging_backend,
    normalize_level,
    render_log4j_config,
    render_logback_config,
)


# ------------------------------------------------------------------ #
#  级别校验
# ------------------------------------------------------------------ #


def test_normalize_level():
    assert normalize_level("warn") == "WARN"
    assert normalize_level(" ERROR ") == "ERROR"
    assert normalize_level(None) is None


def test_normalize_level_invalid():
    with pytest.raises(ValueError):
        normalize_level("verbose")


def test_config_rejects_invalid_level():
    with pytest.raises(Exception):
        ClientConfig(namesrv_addr="127.0.0.1:9876", log_level="NOT_A_LEVEL")


def test_config_accepts_valid_level():
    cfg = ClientConfig(namesrv_addr="127.0.0.1:9876", log_level="warn")
    assert cfg.log_level == "WARN"


# ------------------------------------------------------------------ #
#  后端探测
# ------------------------------------------------------------------ #


def test_detect_logback():
    assert (
        detect_logging_backend(["/lib/logback-classic-1.0.13.jar", "/lib/logback-core-1.0.13.jar"])
        == "logback"
    )


def test_detect_log4j():
    assert detect_logging_backend(["/lib/slf4j-log4j12-1.7.5.jar"]) == "log4j"


def test_detect_none():
    assert detect_logging_backend(["/lib/netty-all-4.0.21.jar", "/lib/slf4j-api-1.7.5.jar"]) is None


def test_detect_prioritize_logback():
    # 两个绑定同时存在时优先 logback
    assert (
        detect_logging_backend(["/lib/slf4j-log4j12-1.7.5.jar", "/lib/logback-classic-1.0.13.jar"])
        == "logback"
    )


# ------------------------------------------------------------------ #
#  配置渲染
# ------------------------------------------------------------------ #


def test_render_logback_is_valid_xml(tmp_path):
    log_file = tmp_path / "rocketmq_client.log"
    content = render_logback_config("WARN", str(log_file))
    root = ET.fromstring(content)  # 非法 XML 会抛异常
    levels = {lg.get("name") for lg in root.findall("logger")}
    assert {"RocketmqClient", "RocketmqCommon", "RocketmqRemoting"} == levels
    # 必须显式配置 root，否则 logback 会回退 DEBUG + ConsoleAppender 刷屏
    assert root.find("root") is not None


def test_render_log4j_is_valid_xml(tmp_path):
    log_file = tmp_path / "rocketmq_client.log"
    content = render_log4j_config("WARN", str(log_file))
    root = ET.fromstring(content)
    levels = {lg.get("name") for lg in root.findall("logger")}
    assert "RocketmqClient" in levels


def test_console_appender_optional(tmp_path):
    log_file = tmp_path / "rocketmq_client.log"
    without = render_logback_config("WARN", str(log_file), console=False)
    with_ = render_logback_config("WARN", str(log_file), console=True)
    assert "RocketmqClientConsole" not in without
    assert "RocketmqClientConsole" in with_


def test_all_levels_render():
    log_file = os.path.join("/tmp", "rocketmq_client.log")
    for level in VALID_LOG_LEVELS:
        render_logback_config(level, log_file)
        render_log4j_config(level, log_file)


# ------------------------------------------------------------------ #
#  JVM 参数构建
# ------------------------------------------------------------------ #


def test_no_config_no_intervention():
    """未做任何日志配置时不应产生任何 JVM 参数（保持原生行为）"""
    args = build_log_jvm_args(["/lib/logback-classic-1.0.13.jar"])
    assert args == []


def test_user_config_file_takes_priority(tmp_path):
    cfg = tmp_path / "my.xml"
    cfg.write_text("<configuration/>")
    args = build_log_jvm_args(
        ["/lib/logback-classic-1.0.13.jar"],
        log_level="ERROR",
        log_config_file=str(cfg),
    )
    assert "-Drocketmq.client.log.loadconfig=true" in args
    assert any(f"-Drocketmq.client.log.configFile={cfg.resolve()}" in a for a in args)


def test_missing_config_file_falls_back():
    args = build_log_jvm_args(
        ["/lib/logback-classic-1.0.13.jar"],
        log_config_file="/definitely/not/exist.xml",
    )
    assert args == []


def test_generated_config_file(tmp_path):
    log_path = tmp_path / "sub" / "rocketmq_client.log"
    args = build_log_jvm_args(
        ["/lib/logback-classic-1.0.13.jar"],
        log_level="WARN",
        log_path=str(log_path),
    )
    assert len(args) == 2
    config_arg = args[1]
    assert config_arg.startswith("-Drocketmq.client.log.configFile=")
    generated = config_arg.split("=", 1)[1]
    assert os.path.isfile(generated)
    assert "WARN" in open(generated, encoding="utf-8").read()
    # 日志文件所在目录应被创建
    assert log_path.parent.is_dir()


def test_no_logging_backend_warns(caplog):
    """classpath 无日志实现时应返回空并给出告警"""
    args = build_log_jvm_args(
        ["/lib/slf4j-api-1.7.5.jar"],
        log_level="WARN",
        log_path="/tmp/rocketmq_client.log",
    )
    assert args == []
    assert "NOP" in caplog.text


def test_env_vars_picked_up_by_config(monkeypatch):
    monkeypatch.setenv("ROCKETMQ_CLIENT_LOG_LEVEL", "error")
    monkeypatch.setenv("ROCKETMQ_CLIENT_LOG_PATH", "/var/log/rmq/rocketmq_client.log")
    cfg = ClientConfig(namesrv_addr="127.0.0.1:9876")
    assert cfg.log_level == "ERROR"
    assert cfg.log_path == "/var/log/rmq/rocketmq_client.log"
    assert cfg.log_console is False


def test_env_console_flag(monkeypatch):
    monkeypatch.setenv("ROCKETMQ_CLIENT_LOG_CONSOLE", "true")
    cfg = ClientConfig(namesrv_addr="127.0.0.1:9876")
    assert cfg.log_console is True
