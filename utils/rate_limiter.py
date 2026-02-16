import time
import logging
from functools import wraps

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)

logger = logging.getLogger(__name__)


def rate_limited(min_interval_sec: float):
    """呼び出し間隔を制御するデコレータ。

    前回の呼び出しからmin_interval_sec秒以上の間隔を確保する。
    """
    last_call_time = [0.0]

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            elapsed = time.time() - last_call_time[0]
            if elapsed < min_interval_sec:
                sleep_time = min_interval_sec - elapsed
                logger.debug(f"Rate limit: sleeping {sleep_time:.1f}s")
                time.sleep(sleep_time)
            last_call_time[0] = time.time()
            return func(*args, **kwargs)
        return wrapper
    return decorator


def retry_on_network_error(max_retries: int = 3):
    """ネットワークエラー時に指数バックオフでリトライするデコレータ。"""
    import requests

    return retry(
        stop=stop_after_attempt(max_retries),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(
            (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)
        ),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
