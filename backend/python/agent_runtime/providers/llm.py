"""模型调用层：第一期 mock，第二期把 LLM_MODE 改成 real 即接真 DeepSeek。

真实调用形状（已查证）：OpenAI 兼容，POST {base}/v1/chat/completions。
base 默认 https://api.deepseek.com，模型 deepseek-v4-flash / deepseek-v4-pro。
这里只用 httpx 直连，不引入 openai SDK，减少依赖。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass


@dataclass
class LlmReply:
    text: str
    tokens_in: int
    tokens_out: int


class LlmProvider:
    """mode=mock 时返回可预测的占位文本，绝不联网、不花钱。"""

    def __init__(self) -> None:
        self.mode = os.environ.get("LLM_MODE", "mock").strip().lower()
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        self.base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")

    @property
    def real(self) -> bool:
        return self.mode == "real" and bool(self.api_key)

    def complete(self, system: str, user: str, max_tokens: int = 1024) -> LlmReply:
        if not self.real:
            text = f"[mock] {system.splitlines()[0][:40]} :: {user[:60]}"
            return LlmReply(text=text, tokens_in=len(user) // 2, tokens_out=len(text))
        return self._call_openai_compatible(system, user, max_tokens)

    def _call_openai_compatible(self, system: str, user: str, max_tokens: int) -> LlmReply:
        import httpx

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.7,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        with httpx.Client(timeout=90) as client:
            resp = client.post(f"{self.base_url}/v1/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            body = resp.json()
        usage = body.get("usage") or {}
        return LlmReply(
            text=body["choices"][0]["message"]["content"],
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
        )

    def dump_self_check(self) -> str:
        return json.dumps({"mode": self.mode, "real": self.real, "model": self.model}, ensure_ascii=False)
