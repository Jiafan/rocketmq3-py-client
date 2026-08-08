"""
重试装饰器

提供可配置的重试机制，用于增强发送操作的健壮性。
"""

from __future__ import annotations

import functools
import logging
import time
from typing import Callable, Tuple, Type

logger = logging.getLogger(__name__)


def with_retry(
    max_retries: int = 2,
    delay: float = 0.5,
    backoff: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
):
    """
    重试装饰器

    Args:
        max_retries:  最大重试次数（不含首次执行）
        delay:        首次重试前等待秒数
        backoff:      退避倍数（每次重试 delay *= backoff）
        exceptions:   触发重试的异常类型
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            current_delay = delay
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            "第 %d/%d 次重试（%s）: %s",
                            attempt + 1,
                            max_retries,
                            func.__name__,
                            e,
                        )
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        logger.error(
                            "%s 重试 %d 次后仍失败: %s",
                            func.__name__,
                            max_retries,
                            e,
                        )

            raise last_exception

        return wrapper

    return decorator
