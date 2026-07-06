#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT_DIR/logs/server.pid"
if [[ -f "$ROOT_DIR/../service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT_DIR/../service-ports.sh"
fi
HOST_VALUE="$(news_from_ai_resolve_host)"
PORT_VALUE="${PORT:-${NEWS_FROM_AI_PPTTOVIDEO_PORT_DEFAULT:-4312}}"

if [[ ! -f "$PID_FILE" ]]; then
  echo "PPT 转视频服务未运行。可打开：http://$HOST_VALUE:$PORT_VALUE"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if [[ -z "$PID" ]] || ! kill -0 "$PID" 2>/dev/null; then
  rm -f "$PID_FILE"
  echo "发现陈旧 PID 文件，已清理。可打开：http://$HOST_VALUE:$PORT_VALUE"
  exit 0
fi

kill "$PID"
for _ in {1..20}; do
  if ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "PPT 转视频服务已停止。"
    exit 0
  fi
  sleep 0.2
done

kill -TERM "$PID" 2>/dev/null || true
rm -f "$PID_FILE"
echo "已发送停止信号。"
