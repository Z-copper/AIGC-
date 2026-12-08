"""跑一条故事阶段真链，自动放行前两道门，停在剧本门。

用途：验收「故事页角色卡带形象」这条需求，必须有真实的 story.* 产物。
不写进仓库流程，是一次性验收脚本。
"""
import json
import sys
import time
import urllib.request

BASE = "http://localhost:8080"
RUN = sys.argv[1] if len(sys.argv) > 1 else "R20261208-0035"


def call(path, body=None, method="GET"):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, method=method, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["data"]


def dispatch():
    try:
        return call(f"/api/runs/{RUN}/dispatch", {}, "POST")
    except Exception as e:  # 409 之类不影响流程，打印出来便于判断
        print("dispatch 异常:", e, flush=True)
        return None


print("dispatch:", dispatch(), flush=True)

deadline = time.time() + 1500
last = ""
while time.time() < deadline:
    d = call(f"/api/runs/{RUN}")
    states = {s["stepKey"]: s["state"] for s in d["steps"]}
    live = {k: v for k, v in states.items() if v != "PENDING"}
    line = f'{d["status"]} {live}'
    if line != last:
        print(line, flush=True)
        last = line

    waiting = [k for k, v in states.items() if v == "WAITING_GATE"]
    if waiting:
        key = waiting[0]
        if key == "story.script":
            print("已停在剧本门，产物齐全", flush=True)
            break
        print("放行", key, flush=True)
        call(f"/api/runs/{RUN}/gates/{key}/decision",
             {"decision": "APPROVE", "comment": "验收自动放行"}, "POST")
        dispatch()
        time.sleep(3)
        continue

    # 有环节 FAILED 但已被重试重置为 READY 时，运行状态也会短暂显示 FAILED，
    # 不能据此判定结束，要以「没有任何环节还能推进」为准。
    if d["status"] in ("SUCCEEDED", "ESCALATED"):
        print("运行结束:", d["status"], flush=True)
        break

    # 没有等待的门、也没在跑，就推一把
    if all(v in ("PENDING", "SUCCEEDED") for v in states.values()):
        dispatch()
    time.sleep(6)

print("DONE", flush=True)
