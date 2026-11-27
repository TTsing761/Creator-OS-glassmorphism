"""OpenAI-compatible LLM client.

One interface, any provider that speaks /v1/chat/completions:
  - 云端: OpenAI / DeepSeek / 通义 / Moonshot / 智谱 ...
  - 本地: Ollama (http://127.0.0.1:11434/v1), LM Studio (http://127.0.0.1:1234/v1)

Configuration via environment variables (see .env.example):
  REELDISTILL_LLM_BASE_URL, REELDISTILL_LLM_API_KEY, REELDISTILL_LLM_MODEL
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

DEFAULT_BASE = os.getenv("REELDISTILL_LLM_BASE_URL", "").strip()
DEFAULT_KEY = os.getenv("REELDISTILL_LLM_API_KEY", "").strip()
DEFAULT_MODEL = os.getenv("REELDISTILL_LLM_MODEL", "deepseek-chat").strip()
DEFAULT_TIMEOUT = float(os.getenv("REELDISTILL_LLM_TIMEOUT", "120"))


class LLMClient:
    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ):
        self.base_url = (base_url if base_url is not None else DEFAULT_BASE).rstrip("/")
        self.api_key = api_key if api_key is not None else DEFAULT_KEY
        self.model = model if model is not None else DEFAULT_MODEL
        self.timeout = timeout if timeout is not None else DEFAULT_TIMEOUT

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.3, json_mode: bool = True) -> str:
        if not self.configured:
            raise RuntimeError("LLM 未配置：请设置 REELDISTILL_LLM_BASE_URL 与 REELDISTILL_LLM_MODEL")

        url = self.base_url
        if not url.endswith("/chat/completions"):
            url += "/chat/completions" if url.endswith("/v1") else "/v1/chat/completions"

        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, json=body, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]

    def chat_json(self, messages: list[dict[str, str]], temperature: float = 0.3) -> dict[str, Any]:
        text = self.chat(messages, temperature=temperature, json_mode=True)
        text = text.strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)

    def test(self) -> dict[str, Any]:
        if not self.configured:
            return {"ok": False, "error": "未配置"}
        try:
            out = self.chat([{"role": "user", "content": "回复 {\"ok\": true}"}], json_mode=True)
            return {"ok": True, "model": self.model, "base_url": self.base_url, "sample": out[:80]}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "model": self.model, "base_url": self.base_url}


_client: LLMClient | None = None


def get_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client


def set_client(client: LLMClient | None) -> None:
    global _client
    _client = client
