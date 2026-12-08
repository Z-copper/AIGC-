"""控制面接口冒烟测试：正常路径 + 错路都要有明确结果。

用法（需控制面已在 8080 跑起来）：
    .venv/Scripts/python.exe scripts/smoke_test.py
可选：CONTROL_PLANE=http://localhost:8080

只用标准库，不引第三方依赖。每条都断言「应该怎样」，不符合就 FAIL 并以非 0 退出。
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("CONTROL_PLANE", "http://localhost:8080") + "/api"

passed = 0
failed = 0
rows: list[tuple[str, str, str, bool]] = []


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode() or "{}"
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def check(name: str, expect: str, fn) -> dict | None:
    """expect 形如 'http=200 code=0'。返回响应体，便于后续用例复用。"""
    global passed, failed
    try:
        status, body = fn()
        code = body.get("code", "-")
        actual = f"http={status} code={code}"
        ok = actual == expect
        msg = body.get("msg", "") or ""
        if body.get("raw"):
            msg = str(body["raw"])[:80]
        rows.append((name, expect, actual + (f"  {msg}" if msg and not ok else ""), ok))
        if ok:
            passed += 1
            return body
        failed += 1
        return body
    except Exception as e:  # 连不上等
        rows.append((name, expect, f"异常 {type(e).__name__}: {e}", False))
        failed += 1
        return None


def wait_gate(run_no: str, timeout: int = 180) -> tuple[int, dict]:
    """等后台调度把这条链推到人工门。

    真模型下一条链要几十秒，同步等 HTTP 必然超时；所以这里改成轮询。
    超时返回 code=1，让 check 判失败并显示停在哪个状态。
    """
    import time

    end = time.time() + timeout
    status = ""
    while time.time() < end:
        code, body = call("GET", f"/runs/{run_no}")
        status = ((body.get("data") or {}).get("status") or "")
        if status == "WAITING_GATE":
            return code, body
        time.sleep(2)
    return 200, {"code": 1, "msg": f"{timeout}s 内没到人工门，最后状态 {status or '未知'}"}


print(f"目标 {BASE}\n")

# ---------- 1. 正常路径 ----------
created = check("建运行 MARKET", "http=200 code=0",
                lambda: call("POST", "/runs", {"stage": "MARKET", "projectId": 1, "budgetCredit": 600}))
run_no = (created or {}).get("data", {}).get("runNo", "")

check("查运行详情", "http=200 code=0", lambda: call("GET", f"/runs/{run_no}"))
check("手动触发推进（异步，立即返回）", "http=200 code=0",
      lambda: call("POST", f"/runs/{run_no}/dispatch", {}))
check("后台推进到人工门", "http=200 code=0", lambda: wait_gate(run_no))
check("看时间线", "http=200 code=0", lambda: call("GET", f"/runs/{run_no}/timeline?fromSeq=0"))
check("时间线增量（fromSeq=3）", "http=200 code=0", lambda: call("GET", f"/runs/{run_no}/timeline?fromSeq=3"))
check("人工门放行", "http=200 code=0",
      lambda: call("POST", f"/runs/{run_no}/gates/market.report/decision",
                   {"decision": "APPROVE", "comment": "自检放行"}))

# ---------- 2. 错路 ----------
check("非法 stage 应 400", "http=400 code=1",
      lambda: call("POST", "/runs", {"stage": "NOPE", "projectId": 1, "budgetCredit": 600}))
check("预算为 0 应 400", "http=400 code=1",
      lambda: call("POST", "/runs", {"stage": "MARKET", "projectId": 1, "budgetCredit": 0}))
check("不存在的运行应 404", "http=404 code=1", lambda: call("GET", "/runs/R-NOT-EXIST"))
check("对非门环节决策应 400", "http=400 code=1",
      lambda: call("POST", f"/runs/{run_no}/gates/market.topic/decision", {"decision": "APPROVE"}))
check("门已放行再决策应 409", "http=409 code=1",
      lambda: call("POST", f"/runs/{run_no}/gates/market.report/decision", {"decision": "APPROVE"}))

# ---------- 3. 人物审查 ----------
board = check("建运行 BOARD", "http=200 code=0",
              lambda: call("POST", "/runs", {"stage": "BOARD", "projectId": 1, "budgetCredit": 600}))
board_no = (board or {}).get("data", {}).get("runNo", "")
check("未出定妆图就查人物应 200（空列表）", "http=200 code=0", lambda: call("GET", f"/runs/{board_no}/cast"))
check("未出定妆图就审人物应 409", "http=409 code=1",
      lambda: call("POST", f"/runs/{board_no}/cast/@CHR-01/review", {"decision": "APPROVE"}))
check("派发到定妆图门", "http=200 code=0", lambda: call("POST", f"/runs/{board_no}/dispatch", {}))
cast = check("查人物外观", "http=200 code=0", lambda: call("GET", f"/runs/{board_no}/cast"))
members = (cast or {}).get("data", {}).get("members", [])
first_anchor = members[0]["anchor"] if members else "@CHR-01"
check("未审就整门放行应 409", "http=409 code=1",
      lambda: call("POST", f"/runs/{board_no}/gates/board.refimage/decision", {"decision": "APPROVE"}))
check("审不存在的角色应 404", "http=404 code=1",
      lambda: call("POST", f"/runs/{board_no}/cast/@CHR-99/review", {"decision": "APPROVE"}))
check("打回不带意见应 400", "http=400 code=1",
      lambda: call("POST", f"/runs/{board_no}/cast/{first_anchor}/review",
                   {"decision": "REVISE", "comment": ""}))
check("非法 decision 应 400", "http=400 code=1",
      lambda: call("POST", f"/runs/{board_no}/cast/{first_anchor}/review", {"decision": "MAYBE"}))
check("审第一个角色通过", "http=200 code=0",
      lambda: call("POST", f"/runs/{board_no}/cast/{first_anchor}/review",
                   {"decision": "APPROVE", "comment": "自检"}))

# ---------- 输出 ----------
width = max(len(r[0]) for r in rows) + 2
print(f"{'用例'.ljust(width)} {'期望'.ljust(18)} 实际")
print("-" * (width + 40))
for name, expect, actual, ok in rows:
    print(f"{('✓ ' if ok else '✗ ') + name.ljust(width - 2)} {expect.ljust(18)} {actual}")

print(f"\n通过 {passed} / 共 {passed + failed}")
sys.exit(0 if failed == 0 else 1)
