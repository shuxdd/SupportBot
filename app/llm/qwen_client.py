import json
import logging
import os
from typing import Any, Callable, Dict, Generator, List, Optional

from openai import OpenAI

from app.llm.resilience import RateLimiter, ResilientLLMClient

logger = logging.getLogger("uvicorn.error")

DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-vl-plus-latest"


class QwenClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        resolved_api_key = api_key or os.getenv("QWEN_API_KEY")
        if not resolved_api_key:
            raise ValueError("QWEN_API_KEY is not configured")

        self.model = model or os.getenv("QWEN_MODEL", DEFAULT_MODEL)
        self.client = OpenAI(
            api_key=resolved_api_key,
            base_url=base_url or os.getenv("QWEN_BASE_URL", DEFAULT_BASE_URL),
        )

        # 容错层：限流 + 熔断 + 模型 fallback
        fallback_str = os.getenv("QWEN_FALLBACK_MODELS", "")
        fallback_models = [m.strip() for m in fallback_str.split(",") if m.strip()]
        max_concurrent = int(os.getenv("LLM_MAX_CONCURRENT", "10"))
        cb_threshold = int(os.getenv("LLM_CIRCUIT_BREAKER_THRESHOLD", "5"))
        cb_cooldown = float(os.getenv("LLM_CIRCUIT_BREAKER_COOLDOWN", "60"))

        self._resilient = ResilientLLMClient(
            openai_client=self.client,
            primary_model=self.model,
            fallback_models=fallback_models,
            rate_limiter=RateLimiter(max_concurrent),
            circuit_breaker_threshold=cb_threshold,
            circuit_breaker_cooldown=cb_cooldown,
        )

    def complete_with_tools(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        tool_choice: str = "auto",
        temperature: float = 0,
    ) -> Dict[str, Any]:
        return self._resilient.call_with_tools(
            self._raw_complete_with_tools,
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
        )

    def complete(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0,
    ) -> Dict[str, Any]:
        return self._resilient.call(
            self._raw_complete,
            messages=messages,
            temperature=temperature,
        )

    def complete_stream(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0,
    ) -> Generator[str, None, None]:
        yield from self._resilient.call_stream(
            self._raw_complete_stream,
            messages=messages,
            temperature=temperature,
        )

    # ---- 原始 API 调用（不含容错） ----

    def _raw_complete_with_tools(
        self,
        model: str,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        tool_choice: str = "auto",
        temperature: float = 0,
    ) -> Dict[str, Any]:
        response = self.client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
        )
        message = response.choices[0].message
        return {
            "content": message.content,
            "assistant_message": {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in (message.tool_calls or [])
                ],
            },
            "tool_calls": [
                {
                    "id": call.id,
                    "name": call.function.name,
                    "arguments": json.loads(call.function.arguments),
                }
                for call in (message.tool_calls or [])
            ],
            "raw_response": response.model_dump(),
        }

    def _raw_complete(
        self,
        model: str,
        messages: List[Dict[str, Any]],
        temperature: float = 0,
    ) -> Dict[str, Any]:
        response = self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
        )
        message = response.choices[0].message
        return {
            "content": message.content or "",
            "raw_response": response.model_dump(),
        }

    def _raw_complete_stream(
        self,
        model: str,
        messages: List[Dict[str, Any]],
        temperature: float = 0,
    ) -> Generator[str, None, None]:
        stream = self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=True,
        )
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
