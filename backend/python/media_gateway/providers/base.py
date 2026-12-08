"""Provider 抽象：四条通道，各自一个接口形状。

已查证的真实接口形状（第二期直接填实现，第一期只留签名）：
  IMAGE / EDIT  —— 火山方舟 Ark  POST /images/generations（OpenAI 兼容，支持多参考图）
  VIDEO         —— Seedance 异步任务  POST /contents/generations/tasks → 轮询取视频，
                   支持首帧/首尾帧与 return_last_frame（对应尾帧链）
  AUDIO         —— 走独立 TTS/配音通道
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Dict, List

CHANNELS = ("IMAGE", "VIDEO", "AUDIO", "EDIT")


@dataclass
class GenRequest:
    channel: str
    shots: int
    seconds: float = 0.0
    ref_images: List[str] = field(default_factory=list)
    params: Dict[str, str] = field(default_factory=dict)


@dataclass
class GenResult:
    channel: str
    task_ids: List[str]
    credit: int
    refs: List[str] = field(default_factory=list)
    note: str = ""


class Provider(abc.ABC):
    """一期一实现；第二期新增 JimengSeedance / ArkImage 两个真实现即可。"""

    channel: str = ""

    @abc.abstractmethod
    def quote(self, req: GenRequest) -> int:
        """返回预估积分，不产生任何副作用。"""

    @abc.abstractmethod
    def submit(self, req: GenRequest) -> GenResult:
        """提交生成；第一期必须返回 mock 结果，不得联网。"""


class MockProvider(Provider):
    """按通道计价，绝不联网。单价与 db/schema.sql 的 price_table 种子一致。"""

    def __init__(self, channel: str, credit_per_shot: int, credit_per_second: int = 0) -> None:
        self.channel = channel
        self.credit_per_shot = credit_per_shot
        self.credit_per_second = credit_per_second
        self._seq = 0

    def quote(self, req: GenRequest) -> int:
        base = req.shots * self.credit_per_shot
        if self.credit_per_second:
            base += int(req.seconds * self.credit_per_second)
        return base

    def submit(self, req: GenRequest) -> GenResult:
        self._seq += 1
        ids = [f"mock-{self.channel.lower()}-{self._seq:04d}-{i + 1}" for i in range(req.shots)]
        refs = [f"ref://{self.channel.lower()}/{req.params.get('runNo', 'R-MOCK')}/{tid}" for tid in ids]
        return GenResult(channel=self.channel, task_ids=ids, credit=self.quote(req), refs=refs,
                         note="mock：未调用真实平台")


def default_registry() -> Dict[str, Provider]:
    return {
        "IMAGE": MockProvider("IMAGE", credit_per_shot=2),
        "VIDEO": MockProvider("VIDEO", credit_per_shot=0, credit_per_second=8),
        "AUDIO": MockProvider("AUDIO", credit_per_shot=0, credit_per_second=1),
        "EDIT": MockProvider("EDIT", credit_per_shot=1),
    }
