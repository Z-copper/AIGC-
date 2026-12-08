"""mcp-server 骨架：stdio 上的 JSON-RPC 2.0，把平台能力暴露给外部 Agent。

第一期只实现三个方法：initialize / tools/list / tools/call，
工具转发到控制面 HTTP，不在本地复刻业务逻辑。

启动：python server.py           （控制面地址取 CONTROL_PLANE_URL，默认 8080）
"""

from __future__ import annotations

import json
import os
import sys

import httpx

BASE = os.environ.get("CONTROL_PLANE_URL", "http://localhost:8080")

TOOLS = [
    {
        "name": "create_run",
        "description": "创建一个制作运行，按 DAG 展开环节并建预算令牌",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stage": {"type": "string", "enum": ["MARKET", "STORY", "BOARD", "MEDIA"]},
                "projectId": {"type": "integer"},
                "budgetCredit": {"type": "integer"},
            },
        },
    },
    {
        "name": "dispatch_run",
        "description": "派发就绪环节，直到遇到人工门或跑完",
        "inputSchema": {"type": "object", "required": ["runNo"],
                        "properties": {"runNo": {"type": "string"}}},
    },
    {
        "name": "get_timeline",
        "description": "按事件序号增量拉取运行时间线",
        "inputSchema": {"type": "object", "required": ["runNo"],
                        "properties": {"runNo": {"type": "string"}, "fromSeq": {"type": "integer"}}},
    },
    {
        "name": "decide_gate",
        "description": "人工门决策：APPROVE 放行 / REVISE 打回并带意见",
        "inputSchema": {
            "type": "object",
            "required": ["runNo", "stepKey", "decision"],
            "properties": {
                "runNo": {"type": "string"}, "stepKey": {"type": "string"},
                "decision": {"type": "string", "enum": ["APPROVE", "REVISE"]},
                "comment": {"type": "string"},
            },
        },
    },
]


def _post(path: str, payload: dict) -> dict:
    with httpx.Client(timeout=60) as c:
        return c.post(f"{BASE}{path}", json=payload).json()


def _get(path: str, params: dict | None = None) -> dict:
    with httpx.Client(timeout=60) as c:
        return c.get(f"{BASE}{path}", params=params or {}).json()


def call_tool(name: str, args: dict) -> dict:
    if name == "create_run":
        return _post("/api/runs", {"stage": args.get("stage", "MARKET"),
                                   "projectId": args.get("projectId", 1),
                                   "budgetCredit": args.get("budgetCredit", 600)})
    if name == "dispatch_run":
        return _post(f"/api/runs/{args['runNo']}/dispatch", {})
    if name == "get_timeline":
        return _get(f"/api/runs/{args['runNo']}/timeline", {"fromSeq": args.get("fromSeq", 0)})
    if name == "decide_gate":
        return _post(f"/api/runs/{args['runNo']}/gates/{args['stepKey']}/decision",
                     {"decision": args["decision"], "comment": args.get("comment", "")})
    raise KeyError(f"未知工具: {name}")


def handle(req: dict) -> dict | None:
    mid, method = req.get("id"), req.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05",
                  "serverInfo": {"name": "ai-comic-platform", "version": "0.1.0"},
                  "capabilities": {"tools": {}}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = req.get("params") or {}
        try:
            result = {"content": [{"type": "text",
                                   "text": json.dumps(call_tool(params.get("name", ""),
                                                                params.get("arguments") or {}),
                                                      ensure_ascii=False)}]}
        except Exception as e:
            result = {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}
    elif method in ("notifications/initialized", "shutdown"):
        return None
    else:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"未实现的方法: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle(json.loads(line))
        except json.JSONDecodeError as e:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}}
        if resp is not None:
            print(json.dumps(resp, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
