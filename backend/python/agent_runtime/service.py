"""agent-runtime 常驻服务（端口 8002）。

为什么不再用子进程：

  控制面原来每次环节都新起一个 python 进程、用 stdin/stdout 收发信封。实测在 Windows 上
  从调度线程 spawn 子进程会被系统直接拒掉（30 毫秒内以退出码 5 结束、零输出），
  而同样的代码放到 HTTP 线程里跑就正常——这种不一致没法靠重试兜住。
  改成常驻服务后：没有 spawn，没有每次几十毫秒的解释器启动，超时也变成一次 HTTP 请求的事。

接口只有一个 POST /execute，收 TaskEnvelope、回 ResultEnvelope，信封格式完全不变。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402
from fastapi import Body, FastAPI  # noqa: E402

from runtime import execute  # noqa: E402

app = FastAPI(title="agent-runtime", version="0.1.0")

PORT = int(os.environ.get("AGENT_RUNTIME_PORT", "8002"))


@app.get("/health")
def health() -> dict:
    return {"ok": True, "realModel": os.environ.get("LLM_MODE", "mock").lower() == "real"}


@app.post("/execute")
def execute_one(task: dict = Body(...)) -> dict:
    # 失败也返回 200：信封里的 status 才是结论，HTTP 只管传输有没有断。
    # 用非 200 表达业务失败，会让控制面把「模型判不过」误当成「链路炸了」。
    try:
        return execute(task)
    except Exception as e:  # 兜底：不让异常变成 500，控制面才看得懂
        return {
            "taskId": task.get("taskId", ""),
            "status": "failed",
            "artifactRef": None,
            "payloadFp": None,
            "judgeSummary": f"运行时异常：{type(e).__name__}: {e}",
            "needsHuman": False,
            "usage": None,
        }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
