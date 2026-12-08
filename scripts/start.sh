#!/usr/bin/env bash
# 本地三进程一键启动（Git Bash / WSL 均可，Windows 下用 scripts/start.bat 更省事）
#   前端     http://localhost:5173
#   控制面   http://localhost:8080
#   媒体网关 http://localhost:8001
# 结束按 Ctrl+C，三个进程一起退出。

set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="$ROOT/.venv/Scripts/python.exe"
[ -x "$PY" ] || PY="$ROOT/.venv/bin/python"
if [ ! -x "$PY" ]; then
  echo "[启动] 未找到虚拟环境，先建一个：python -m venv .venv && .venv/Scripts/python.exe -m pip install -r backend/python/requirements.txt"
  exit 1
fi

JAR="$ROOT/backend/java/target/control-plane-0.1.0.jar"
if [ ! -f "$JAR" ]; then
  echo "[启动] 未找到 jar，正在构建（首次需要下载依赖，稍慢）…"
  (cd "$ROOT/backend/java" && ./mvnw -B -q package -DskipTests) || {
    echo "[启动] 构建失败。若 mvnw 未就绪，可用外部 Maven：mvn -B package -DskipTests"
    exit 1
  }
fi

mkdir -p "$ROOT/logs"
PIDS=()

cleanup() {
  echo
  echo "[停止] 正在关闭三个进程…"
  for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM

echo "[启动] 控制面 :8080"
(cd "$ROOT/backend/java" && \
  AGENT_RUNTIME_MODE=subprocess \
  AGENT_RUNTIME_CMD="$PY" \
  PYTHONIOENCODING=utf-8 \
  java -Dfile.encoding=UTF-8 -jar "$JAR" > "$ROOT/logs/control-plane.log" 2>&1) &
PIDS+=($!)

echo "[启动] 媒体网关 :8001"
(cd "$ROOT/backend/python/media_gateway" && \
  "$PY" -m uvicorn app:app --host 127.0.0.1 --port 8001 > "$ROOT/logs/media-gateway.log" 2>&1) &
PIDS+=($!)

echo "[启动] 前端 :5173"
(cd "$ROOT/frontend" && npx vite --port 5173 > "$ROOT/logs/frontend.log" 2>&1) &
PIDS+=($!)

echo
echo "  前端     http://localhost:5173"
echo "  控制面   http://localhost:8080/api/runs"
echo "  媒体网关 http://localhost:8001/health"
echo "  日志     $ROOT/logs/"
echo
echo "Ctrl+C 停止全部。"
wait
