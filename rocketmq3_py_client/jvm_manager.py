"""
JVM 生命周期管理器（单例模式 + 线程安全）

职责：
    1. 确保 JVM 全局只启动一次
    2. 提供线程安全的 start / shutdown
    3. 注册 atexit 钩子防止 JVM 泄漏
    4. 懒加载 jpype，未安装时给出清晰提示
"""

from __future__ import annotations

import atexit
import logging
import os
import threading
from typing import List, Optional

from .exceptions import JVMStartError, JVMNotReadyError

logger = logging.getLogger(__name__)


class JVMManager:
    """
    JVM 单例管理器

    用法::

        jvm = JVMManager()
        jvm.start(lib_path="/opt/rocketmq3/lib")

    线程安全：内部使用 Lock 保护启动/关闭逻辑。
    """

    _instance: Optional["JVMManager"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "JVMManager":
        # 双重检查锁单例
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._started = False
                    cls._instance._atexit_registered = False
        return cls._instance

    # ------------------------------------------------------------------ #
    #  启动 / 关闭
    # ------------------------------------------------------------------ #

    def start(
        self,
        lib_path: str = "/opt/rocketmq3/lib",
        jvm_args: Optional[List[str]] = None,
        java_home: Optional[str] = None,
        log_level: Optional[str] = None,
        log_path: Optional[str] = None,
        log_config_file: Optional[str] = None,
        log_console: bool = False,
    ) -> None:
        """
        启动 JVM（已启动则跳过）

        Args:
            lib_path:        RocketMQ JAR 包目录
            jvm_args:        额外的 JVM 参数
            java_home:       显式指定 JDK 路径（JPype1 需 JDK 11+），为空则自动探测
            log_level:       RocketMQ Java 日志级别（None=不干预）
            log_path:        RocketMQ Java 日志文件路径
            log_config_file: 用户自带的 logback/log4j XML（优先级最高）
            log_console:     是否同时输出日志到控制台

        Raises:
            JVMStartError: JVM 启动失败
        """
        if self._started:
            logger.debug("JVM 已启动，跳过")
            return

        try:
            import jpype
        except ImportError as e:
            raise JVMStartError("未安装 JPype1，请执行: pip install JPype1", cause=e)

        with JVMManager._lock:
            if self._started:
                return

            if not os.path.isdir(lib_path):
                raise JVMStartError(f"JAR 目录不存在: {lib_path}")

            # 显式列举目录内所有 .jar 文件。
            # ⚠️ JVM 的 classpath 通配符只认「目录/*」，不认「*.jar」；
            # 「lib/*.jar」会被当字面文件名而找不到，导致 JAR 未加载。
            # 用 glob 显式展开最稳妥，且跨 JPype1 版本一致。
            import glob as _glob

            jar_files = sorted(_glob.glob(os.path.join(lib_path, "*.jar")))
            if not jar_files:
                raise JVMStartError(
                    f"JAR 目录 {lib_path} 下未找到任何 .jar 文件，"
                    f"请确认已放入 RocketMQ 3.x 客户端 JAR 包"
                )
            # 同时把目录本身加入（部分场景下 JDK 仍需目录形式的 classpath）
            classpath = jar_files + [lib_path]

            # RocketMQ 日志配置：必须在 startJVM 的 -D 里注入才生效
            # （ClientLogger 在类加载的 static 块中读取，JVM 启动后再设已无效）
            from .rocketmq_logging import build_log_jvm_args

            log_args = build_log_jvm_args(
                jar_files=jar_files,
                log_level=log_level,
                log_path=log_path,
                log_config_file=log_config_file,
                log_console=log_console,
            )

            # 默认参数 + 日志配置参数 + 用户自定义参数（用户自定义放最后，可覆盖前者）
            args = ["-ea", "-Djava.awt.headless=true"] + log_args
            if jvm_args:
                args.extend(jvm_args)

            # 显式指定 JDK 路径（JPype1 需 JDK 11+），优先于系统默认探测
            if java_home:
                os.environ["JAVA_HOME"] = java_home

            # 获取 JVM 路径
            try:
                jvm_path = jpype.getDefaultJVMPath()
            except Exception as e:
                raise JVMStartError(
                    "无法获取 JVM 路径，请确保已安装 JDK 并设置 JAVA_HOME", cause=e
                )

            logger.info("启动 JVM | lib_path=%s | jvm_args=%s", lib_path, args)

            try:
                jpype.startJVM(jvm_path, *args, classpath=classpath)
                self._started = True
                logger.info("JVM 启动成功")
            except Exception as e:
                raise JVMStartError(f"JVM 启动失败: {e}", cause=e)

            # 注册退出钩子（只注册一次）
            if not self._atexit_registered:
                atexit.register(self._safe_shutdown)
                self._atexit_registered = True

    def shutdown(self) -> None:
        """关闭 JVM"""
        if not self._started:
            return

        with JVMManager._lock:
            if not self._started:
                return
            try:
                import jpype

                logger.info("正在关闭 JVM ...")
                jpype.shutdownJVM()
            except Exception as e:
                logger.warning("关闭 JVM 时出错: %s", e)
            finally:
                self._started = False
                logger.info("JVM 已关闭")

    def _safe_shutdown(self) -> None:
        """atexit 回调：静默关闭，避免退出时打印异常栈"""
        try:
            self.shutdown()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    #  状态
    # ------------------------------------------------------------------ #

    @property
    def is_started(self) -> bool:
        """JVM 是否已启动"""
        if not self._started:
            return False
        try:
            import jpype

            return jpype.isJVMStarted()
        except ImportError:
            return False

    def ensure_started(self) -> None:
        """确保 JVM 已启动，否则抛异常"""
        if not self.is_started:
            raise JVMNotReadyError(
                "JVM 未启动，请先调用 JVMManager().start() 或传入 config"
            )
