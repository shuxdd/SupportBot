"""
LLM 请求容错层：限流、熔断、模型动态切换。
"""

import logging
import os
import threading
import time
from typing import Any, Callable, Dict, Generator, List, Optional

logger = logging.getLogger("uvicorn.error")


class RateLimiter:
    """基于信号量的并发限流器。"""

    def __init__(self, max_concurrent: int = 10):
        self._semaphore = threading.Semaphore(max_concurrent)

    def acquire(self):
        self._semaphore.acquire()

    def release(self):
        self._semaphore.release()


class CircuitBreaker:
    """三态熔断器：closed → open → half-open → closed。"""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(
        self,
        failure_threshold: int = 5,
        cooldown_seconds: float = 60,
    ):
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._state = self.CLOSED
        self._failure_count = 0
        self._last_failure_time = 0.0
        self._half_open_used = False
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            if self._state == self.OPEN:
                if time.time() - self._last_failure_time >= self._cooldown_seconds:
                    self._state = self.HALF_OPEN
                    self._half_open_used = False
                    logger.info("Circuit breaker half-open, allowing probe request")
            return self._state

    def allow(self) -> bool:
        with self._lock:
            if self._state == self.CLOSED:
                return True
            if self._state == self.OPEN:
                if time.time() - self._last_failure_time >= self._cooldown_seconds:
                    self._state = self.HALF_OPEN
                    self._half_open_used = False
                    return True
                return False
            if self._state == self.HALF_OPEN:
                if not self._half_open_used:
                    self._half_open_used = True
                    return True
                return False
            return False

    def record_success(self):
        with self._lock:
            self._failure_count = 0
            self._state = self.CLOSED
            self._half_open_used = False

    def record_failure(self):
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            if self._failure_count >= self._failure_threshold:
                self._state = self.OPEN
                logger.warning(
                    "Circuit breaker OPEN after %d consecutive failures, "
                    "cooldown %ds",
                    self._failure_count,
                    self._cooldown_seconds,
                )


class ResilientLLMClient:
    """
    LLM 容错包装层。
    组合限流器 + 熔断器 + 模型 fallback 链。
    """

    def __init__(
        self,
        openai_client,
        primary_model: str,
        fallback_models: Optional[List[str]] = None,
        rate_limiter: Optional[RateLimiter] = None,
        circuit_breaker_threshold: int = 5,
        circuit_breaker_cooldown: float = 60,
    ):
        self._client = openai_client
        self._primary_model = primary_model
        self._fallback_models = fallback_models or []
        self._rate_limiter = rate_limiter or RateLimiter()
        self._breakers: Dict[str, CircuitBreaker] = {}
        self._breaker_threshold = circuit_breaker_threshold
        self._breaker_cooldown = circuit_breaker_cooldown

    def _get_breaker(self, model: str) -> CircuitBreaker:
        if model not in self._breakers:
            self._breakers[model] = CircuitBreaker(
                failure_threshold=self._breaker_threshold,
                cooldown_seconds=self._breaker_cooldown,
            )
        return self._breakers[model]

    def _all_models(self) -> List[str]:
        return [self._primary_model] + self._fallback_models

    def call_with_tools(
        self,
        method: Callable,
        **kwargs,
    ) -> Dict[str, Any]:
        """带容错的工具调用。"""
        errors = []
        for model in self._all_models():
            breaker = self._get_breaker(model)
            if not breaker.allow():
                logger.info("Circuit breaker OPEN for %s, skipping", model)
                errors.append(f"{model}: circuit open")
                continue

            self._rate_limiter.acquire()
            try:
                result = method(model=model, **kwargs)
                breaker.record_success()
                if model != self._primary_model:
                    logger.info("Fallback model %s succeeded", model)
                return result
            except Exception as e:
                breaker.record_failure()
                errors.append(f"{model}: {e}")
                logger.warning("Model %s failed: %s", model, e)
            finally:
                self._rate_limiter.release()

        raise RuntimeError(f"All models failed: {errors}")

    def call(
        self,
        method: Callable,
        **kwargs,
    ) -> Dict[str, Any]:
        """带容错的普通调用。"""
        errors = []
        for model in self._all_models():
            breaker = self._get_breaker(model)
            if not breaker.allow():
                logger.info("Circuit breaker OPEN for %s, skipping", model)
                errors.append(f"{model}: circuit open")
                continue

            self._rate_limiter.acquire()
            try:
                result = method(model=model, **kwargs)
                breaker.record_success()
                if model != self._primary_model:
                    logger.info("Fallback model %s succeeded", model)
                return result
            except Exception as e:
                breaker.record_failure()
                errors.append(f"{model}: {e}")
                logger.warning("Model %s failed: %s", model, e)
            finally:
                self._rate_limiter.release()

        raise RuntimeError(f"All models failed: {errors}")

    def call_stream(
        self,
        method: Callable,
        **kwargs,
    ) -> Generator[str, None, None]:
        """
        带容错的流式调用。
        连接建立后不再重试（generator 特性）。
        """
        errors = []
        for model in self._all_models():
            breaker = self._get_breaker(model)
            if not breaker.allow():
                logger.info("Circuit breaker OPEN for %s, skipping", model)
                errors.append(f"{model}: circuit open")
                continue

            self._rate_limiter.acquire()
            try:
                gen = method(model=model, **kwargs)
                # 测试连接是否成功：取第一个 chunk
                first_chunk = next(gen)
                breaker.record_success()
                if model != self._primary_model:
                    logger.info("Fallback model %s succeeded (stream)", model)
                yield first_chunk
                yield from gen
                return
            except StopIteration:
                breaker.record_success()
                return
            except Exception as e:
                breaker.record_failure()
                errors.append(f"{model}: {e}")
                logger.warning("Model %s stream failed: %s", model, e)
            finally:
                self._rate_limiter.release()

        raise RuntimeError(f"All models failed: {errors}")
