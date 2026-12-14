"""media-gateway：出片侧的唯一入口（端口 8001）。

职责边界（与控制面的分工，别越界）：
  - 这里只做 计价 / 提交生成 / 对账；
  - 预算令牌的预占与实扣由控制面写库完成（SQLite 只有一个写者），
    本服务不碰主库，避免两个进程抢写锁。

第一期所有 Provider 都是 Mock：不联网、不花钱；接口形状按已查证的真实平台对齐。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from providers.base import CHANNELS, GenRequest, default_registry  # noqa: E402

app = FastAPI(title="media-gateway", version="0.1.0")
REGISTRY = default_registry()

# 与 db/schema.sql 的 price_table 种子同口径，改一处要同步改另一处
PRICE_TABLE = [
    {"provider": "mock", "channel": "IMAGE", "unit": "shot", "creditPerUnit": 2},
    {"provider": "mock", "channel": "VIDEO", "unit": "second", "creditPerUnit": 8},
    {"provider": "mock", "channel": "AUDIO", "unit": "second", "creditPerUnit": 1},
    {"provider": "mock", "channel": "EDIT", "unit": "shot", "creditPerUnit": 1},
]


class Shot(BaseModel):
    seconds: float = Field(default=4.0, ge=0, allow_inf_nan=False)
    refImages: List[str] = Field(default_factory=list)


class EstimateIn(BaseModel):
    runNo: str = "R-DRAFT"
    episodes: int = Field(default=1, gt=0)
    shotsPerEpisode: int = Field(default=14, gt=0)
    shots: List[Shot] = Field(default_factory=list)   # 给了明细就按明细算，不给就按均值
    channels: List[str] = Field(default_factory=lambda: ["IMAGE", "VIDEO", "AUDIO", "EDIT"])


class GenerateIn(BaseModel):
    """seconds 是**总秒数**（count 个镜头的合计），不是单镜时长。

    控制面下单时按 镜数 × 单镜秒数 折算好再传，避免批量时按单镜算导致少扣。
    """

    runNo: str
    channel: str
    count: int = Field(default=1, ge=0)
    seconds: float = Field(default=0.0, ge=0, allow_inf_nan=False)
    refImages: List[str] = Field(default_factory=list)
    params: Dict[str, str] = Field(default_factory=dict)


class ReconcileIn(BaseModel):
    estimateCredit: int
    actualCredit: int
    runNo: str = "R-DRAFT"


def _shot_plan(body: EstimateIn) -> List[Shot]:
    if body.shots:
        return body.shots
    return [Shot() for _ in range(body.episodes * body.shotsPerEpisode)]


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"code": 0, "msg": "ok", "data": {"service": "media-gateway", "providers": "mock"}}


@app.get("/api/price-table")
def price_table() -> Dict[str, Any]:
    return {"code": 0, "msg": "ok", "data": PRICE_TABLE}


@app.post("/api/estimate")
def estimate(body: EstimateIn) -> Dict[str, Any]:
    bad = [c for c in body.channels if c not in CHANNELS]
    if bad:
        raise HTTPException(status_code=400, detail=f"未知通道: {bad}")

    plan = _shot_plan(body)
    breakdown: List[Dict[str, Any]] = []
    total = 0
    for channel in body.channels:
        prov = REGISTRY[channel]
        if channel == "VIDEO":
            credit = sum(prov.quote(GenRequest(channel, 1, s.seconds)) for s in plan)
            unit, qty = "second", sum(s.seconds for s in plan)
        elif channel == "AUDIO":
            seconds = sum(s.seconds for s in plan) or float(len(plan) * 4)
            credit = prov.quote(GenRequest(channel, 0, seconds))
            unit, qty = "second", seconds
        else:
            credit = prov.quote(GenRequest(channel, len(plan)))
            unit, qty = "shot", len(plan)
        total += credit
        breakdown.append({"channel": channel, "unit": unit, "qty": qty, "credit": credit})

    return {"code": 0, "msg": "ok",
            "data": {"runNo": body.runNo, "shots": len(plan), "totalCredit": total,
                     "breakdown": breakdown, "provider": "mock" }}


@app.post("/api/generate")
def generate(body: GenerateIn) -> Dict[str, Any]:
    if body.channel not in CHANNELS:
        raise HTTPException(status_code=400, detail=f"未知通道: {body.channel}")
    params = dict(body.params)
    params.setdefault("runNo", body.runNo)
    req = GenRequest(channel=body.channel, shots=body.count, seconds=body.seconds,
                     ref_images=body.refImages, params=params)
    result = REGISTRY[body.channel].submit(req)
    return {"code": 0, "msg": "ok", "data": {
        "channel": result.channel, "taskIds": result.task_ids,
        "credit": result.credit, "refs": result.refs, "note": result.note}}


@app.post("/api/reconcile")
def reconcile(body: ReconcileIn) -> Dict[str, Any]:
    delta = body.actualCredit - body.estimateCredit
    verdict = "一致" if delta == 0 else ("实扣超出预估" if delta > 0 else "实扣低于预估")
    return {"code": 0, "msg": "ok", "data": {
        "runNo": body.runNo, "estimateCredit": body.estimateCredit,
        "actualCredit": body.actualCredit, "delta": delta, "verdict": verdict}}
