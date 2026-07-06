#!/usr/bin/env bash
set -eo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/logs"
PID_FILE="$LOG_DIR/server.pid"
if [[ -f "$ROOT_DIR/../service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT_DIR/../service-ports.sh"
fi
PORT_VALUE="${PORT:-${NEWS_FROM_AI_PPTTOVIDEO_PORT_DEFAULT:-4312}}"
HOST_VALUE="$(news_from_ai_resolve_host)"

mkdir -p "$LOG_DIR"

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    echo "PPT 转视频服务已在运行，请打开：http://$HOST_VALUE:$PORT_VALUE，PID=$PID"
    exit 1
  fi
  rm -f "$PID_FILE"
fi

cd "$ROOT_DIR"
export HOST="$HOST_VALUE" PORT="$PORT_VALUE"
nohup node --experimental-strip-types src/server.ts > "$LOG_DIR/server.log" 2>&1 &
PID="$!"
echo "$PID" > "$PID_FILE"

for _ in {1..30}; do
  if ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "PPT 转视频服务启动失败，日志如下："
    cat "$LOG_DIR/server.log"
    exit 1
  fi
  if curl -fsS "http://$HOST_VALUE:$PORT_VALUE/api/health" >/dev/null 2>&1; then
    echo "PPT 转视频服务已启动，请打开：http://$HOST_VALUE:$PORT_VALUE，PID=$PID"
    exit 0
  fi
  sleep 0.2
done

rm -f "$PID_FILE"
echo "PPT 转视频服务启动超时，日志如下："
cat "$LOG_DIR/server.log"
exit 1
