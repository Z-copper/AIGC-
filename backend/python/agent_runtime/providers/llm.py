"""模型调用层。

两套模式：
  - mock：返回可预测的占位文本，绝不联网、不花钱（第一期与离线回归用）。
  - real：真调 DeepSeek（OpenAI 兼容 POST {base}/v1/chat/completions）。

真实调用要处理的四件事，都在这层：
  1. 重试：429 / 5xx / 网络抖动按指数退避重试，最多 3 次；401 / 402 立即失败，不重试。
  2. 余额：402 直接抛 LlmError，绝不静默降级成 mock——否则你以为在花钱，其实在跑假数据。
  3. 思考模式：deepseek-v4-flash 默认先思考再作答，max_tokens 太小会把预算吃光、
     content 返回空。所以下限抬到 512，并且 finish_reason=length 时要明确报错而不是返回空串。
  4. 计量：按 usage.completion_tokens 记账（含思考消耗，平台就是这么计费的）。

模型按用途分：生成用 flash，判分用 pro（可通过环境变量覆盖）。
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

# 重试的 HTTP 状态：限流与服务端错误值得重试，鉴权与余额问题重试也没用
RETRYABLE = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
MIN_MAX_TOKENS = 512


class LlmError(RuntimeError):
    """模型调用失败。kind 用于上层区分「可重试 / 要人工 / 要充值」。"""

    def __init__(self, kind: str, message: str, http_code: int | None = None) -> None:
        super().__init__(f"[{kind}] {message}")
        self.kind = kind
        self.message = message
        self.http_code = http_code


@dataclass
class LlmReply:
    text: str
    tokens_in: int
    tokens_out: int
    model: str = ""
    purpose: str = "generate"
    attempts: int = 1
    finish_reason: str = ""
    # 输出预算被加倍过。记账要看得见——一次加倍等于多花一份钱，
    # 不标出来就没法回答「这个环节为什么这么贵」。
    budget_doubled: bool = False

    def usage(self) -> dict:
        return {
            "model": self.model,
            "purpose": self.purpose,
            "tokensIn": self.tokens_in,
            "tokensOut": self.tokens_out,
            "attempts": self.attempts,
        }


@dataclass
class LlmStats:
    """一次运行内的累计用量，用来回传给控制面记账。"""

    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    per_model: dict = field(default_factory=dict)

    def add(self, reply: LlmReply) -> None:
        self.calls += 1
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        key = reply.model or "unknown"
        bucket = self.per_model.setdefault(key, {"calls": 0, "tokensIn": 0, "tokensOut": 0})
        bucket["calls"] += 1
        bucket["tokensIn"] += reply.tokens_in
        bucket["tokensOut"] += reply.tokens_out

    def as_dict(self) -> dict:
        if self.calls == 0:
            return {}
        return {
            "calls": self.calls,
            "tokensIn": self.tokens_in,
            "tokensOut": self.tokens_out,
            "perModel": self.per_model,
        }


class LlmProvider:
    """mode=mock 时返回可预测的占位文本，绝不联网、不花钱。"""

    def __init__(self) -> None:
        self.mode = os.environ.get("LLM_MODE", "mock").strip().lower()
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if self.mode == "real" and not self.api_key:
            raise LlmError("config", "LLM_MODE=real 时必须设置 DEEPSEEK_API_KEY")
        self.base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
        self.judge_model = os.environ.get("DEEPSEEK_JUDGE_MODEL", self.model)
        self.timeout = float(os.environ.get("DEEPSEEK_TIMEOUT", "120"))
        self.stats = LlmStats()

    @property
    def real(self) -> bool:
        return self.mode == "real" and bool(self.api_key)

    def model_for(self, purpose: str) -> str:
        return self.judge_model if purpose == "judge" else self.model

    def complete(self, system: str, user: str, max_tokens: int = 1024,
                 purpose: str = "generate", temperature: float = 0.7,
                 json_mode: bool = False) -> LlmReply:
        if not self.real:
            text = f"[mock] {system.splitlines()[0][:40]} :: {user[:60]}"
            reply = LlmReply(text=text, tokens_in=len(user) // 2, tokens_out=len(text),
                             model="mock", purpose=purpose, finish_reason="mock")
            self.stats.add(reply)
            return reply
        reply = self._call(system, user, max_tokens, purpose, temperature, json_mode)
        self.stats.add(reply)
        return reply

    def _call(self, system: str, user: str, max_tokens: int,
              purpose: str, temperature: float, json_mode: bool = False) -> LlmReply:
        import httpx

        model = self.model_for(purpose)
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max(max_tokens, MIN_MAX_TOKENS),
            "temperature": temperature,
        }
        if json_mode:
            # json_object 让平台侧保证合法 JSON，省掉「模型先寒暄两句」的解析失败。
            # 注意它只保证语法合法，不保证字段对——字段还是靠 Pydantic 兜。
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        url = f"{self.base_url}/v1/chat/completions"

        last_error: LlmError | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    return self._parse(resp.json(), model, purpose, attempt)
                last_error = self._classify(resp)
            except LlmError:
                raise
            except Exception as e:  # 网络层：超时、连接重置
                last_error = LlmError("NETWORK", f"{type(e).__name__}: {e}")

            if last_error.kind not in ("RATE_LIMITED", "SERVER_ERROR", "NETWORK", "TIMEOUT"):
                raise last_error
            if attempt < MAX_ATTEMPTS:
                time.sleep(min(2 ** attempt, 8))

        assert last_error is not None
        raise last_error

    @staticmethod
    def _classify(resp) -> LlmError:
        code = resp.status_code
        try:
            body = resp.json()
            detail = (body.get("error") or {}).get("message") or json.dumps(body, ensure_ascii=False)[:200]
        except Exception:
            detail = (resp.text or "")[:200]
        if code == 401:
            return LlmError("INVALID_KEY", "API key 无效或已撤销：" + detail, code)
        if code == 402:
            return LlmError("INSUFFICIENT_BALANCE", "DeepSeek 余额不足，先充值：" + detail, code)
        if code == 429:
            return LlmError("RATE_LIMITED", "被限流：" + detail, code)
        if code in (408, 504):
            return LlmError("TIMEOUT", "请求超时：" + detail, code)
        if code >= 500:
            return LlmError("SERVER_ERROR", f"服务端错误 {code}：" + detail, code)
        return LlmError("BAD_REQUEST", f"请求被拒 {code}：" + detail, code)

    @staticmethod
    def _parse(body: dict, model: str, purpose: str, attempt: int) -> LlmReply:
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = (message.get("content") or "").strip()
        finish = choice.get("finish_reason") or ""
        usage = body.get("usage") or {}

        if not text:
            # 空正文只有两种原因：token 被思考吃光，或模型只回了推理。
            # 两种都不能当成功——上层会以为拿到了内容。
            raise LlmError("EMPTY_CONTENT",
                           f"模型返回空正文（finish_reason={finish or 'unknown'}）；"
                           f"可能是 max_tokens 太小被思考过程耗尽")

        return LlmReply(
            text=text,
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
            model=model,
            purpose=purpose,
            attempts=attempt,
            finish_reason=finish,
        )

    def dump_self_check(self) -> str:
        return json.dumps({
            "mode": self.mode,
            "real": self.real,
            "model": self.model,
            "judgeModel": self.judge_model,
            "baseUrl": self.base_url,
        }, ensure_ascii=False)
