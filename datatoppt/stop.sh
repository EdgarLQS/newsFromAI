#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"

if [[ -f "../service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "../service-ports.sh"
fi

HOST_VALUE="$(news_from_ai_resolve_host)"
PORT_VALUE="${PORT:-${NEWS_FROM_AI_DATATOPPT_PORT_DEFAULT:-4311}}"
PID_FILE="logs/server.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "PPT 工作台未运行。"
  exit 0
fi

PID="$(<"$PID_FILE")"
if [[ -z "$PID" ]] || ! kill -0 "$PID" 2>/dev/null; then
  rm -f "$PID_FILE"
  echo "发现陈旧 PID 文件，已清理。"
  exit 0
fi

kill "$PID"
for _ in {1..20}; do
  if ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "PPT 工作台已停止。"
    exit 0
  fi
  sleep 0.2
done

kill -TERM "$PID" 2>/dev/null || true
rm -f "$PID_FILE"
echo "已发送停止信号。"
