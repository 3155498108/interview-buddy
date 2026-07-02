"""MiniMax(以及任何 OpenAI 兼容服务)的流式客户端。

使用官方 `openai` Python SDK,通过 base_url 指向 MiniMax 的兼容端点。
`stream_answer()` 是生成器,逐 token 产出字符串片段。
对 429 限流自动重试三次,指数退避。
"""

from __future__ import annotations

import time
from typing import Generator

from openai import OpenAI, RateLimitError


class LLMClient:
    def __init__(self, llm_cfg: dict) -> None:
        api_key = (llm_cfg.get("api_key") or "").strip()
        if not api_key or api_key.startswith("REPLACE"):
            raise ValueError(
                "LLM api_key 未设置。请编辑 config.json 的 llm.api_key"
                " 或设置环境变量 LLM_API_KEY。"
            )
        self._base_url = (llm_cfg.get("base_url") or "").strip()
        self._model = (llm_cfg.get("model") or "").strip()
        self._extra_body = llm_cfg.get("extra_body") or {}
        self._client = OpenAI(api_key=api_key, base_url=self._base_url or None)

    @property
    def model_name(self) -> str:
        return self._model

    def stream_answer(
        self,
        question: str,
        context: str = "",
        system_prompt: str = "",
        temperature: float = 0.4,
    ) -> Generator[str, None, None]:
        """流式生成回答。返回字符串片段序列。"""
        messages: list[dict] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})

        user_parts: list[str] = []
        if context:
            user_parts.append("【背景资料】\n" + context)
        user_parts.append("【面试官的问题】\n" + question)
        messages.append({"role": "user", "content": "\n\n".join(user_parts)})

        kwargs: dict = dict(
            model=self._model,
            messages=messages,
            stream=True,
            temperature=temperature,
        )
        if self._extra_body:
            kwargs["extra_body"] = self._extra_body

        attempts = 0
        while True:
            try:
                stream = self._client.chat.completions.create(**kwargs)
                for chunk in stream:
                    try:
                        delta = chunk.choices[0].delta
                    except (IndexError, AttributeError):
                        continue
                    content = getattr(delta, "content", None)
                    if content:
                        yield content
                return
            except RateLimitError:
                attempts += 1
                if attempts >= 3:
                    raise
                time.sleep(0.4 * (2 ** (attempts - 1)))
                continue
            except Exception:
                raise
