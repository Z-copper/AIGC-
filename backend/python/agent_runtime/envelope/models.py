"""三个信封的 Python 侧模型。

字段名必须与 Java 侧 record 完全一致（camelCase），否则跨进程 JSON 对不上。
Java 端：control-plane/.../envelope/{TaskEnvelope,ResultEnvelope,ArtifactRef}.java
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

STATUS_OK = "ok"
STATUS_INSUFFICIENT = "insufficient_evidence"
STATUS_FAILED = "failed"


class ArtifactRef(BaseModel):
    """产物引用 ref://类型/run/步骤 —— 下游只拿引用，不复制正文。"""

    type: str
    runNo: str
    stepKey: str

    @field_validator("type", "runNo", "stepKey")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("ref 段不能为空")
        if "/" in v:
            raise ValueError("ref 段不能含斜杠")
        return v.strip()

    @property
    def uri(self) -> str:
        return f"ref://{self.type}/{self.runNo}/{self.stepKey}"

    @classmethod
    def parse(cls, uri: str) -> "ArtifactRef":
        body = uri[len("ref://"):] if uri.startswith("ref://") else uri
        parts = body.split("/", 2)
        if len(parts) < 3:
            raise ValueError(f"非法 ref uri: {uri}")
        return cls(type=parts[0], runNo=parts[1], stepKey=parts[2])


class TaskEnvelope(BaseModel):
    """控制面派下来的任务。只含指令与引用，不含正文。"""

    taskId: str
    idempotencyKey: str
    taskType: str
    runNo: str
    revisionNo: int = 0
    upstreamRefs: List[ArtifactRef] = Field(default_factory=list)
    budgetCredit: int = 0
    humanComment: str = ""
    variables: Dict[str, str] = Field(default_factory=dict)

    @field_validator("revisionNo")
    @classmethod
    def _revision_range(cls, v: int) -> int:
        # 原资料口径：每环节初审 + 两轮修改，两轮不过转人工
        if not 0 <= v <= 2:
            raise ValueError("revisionNo 只允许 0~2")
        return v


class LlmUsage(BaseModel):
    """本次任务消耗的模型用量。控制面据此折算积分记账——不给明细就没法对账。"""

    calls: int = 0
    tokensIn: int = 0
    tokensOut: int = 0
    perModel: Dict[str, Dict[str, int]] = Field(default_factory=dict)


class ResultEnvelope(BaseModel):
    """回给控制面的结果。只回状态与产物引用，不夹带「下一步干嘛」。"""

    taskId: str
    status: Literal["ok", "insufficient_evidence", "failed"]
    artifactRef: Optional[ArtifactRef] = None
    payloadFp: str
    judgeSummary: str = ""
    needsHuman: bool = False
    usage: Optional[LlmUsage] = None
