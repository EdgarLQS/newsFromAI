#!/bin/zsh
set -euo pipefail
unsetopt BG_NICE
cd "${0:A:h}"
mkdir -p logs
if [[ -f "../service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "../service-ports.sh"
fi
if [[ ! -e node_modules/@oai/artifact-tool ]]; then
  setup_script="$(find "$HOME/.codex/plugins/cache/openai-primary-runtime/presentations" -path '*/skills/presentations/container_tools/setup_artifact_tool_workspace.mjs' -print -quit)"
  if [[ -z "$setup_script" ]]; then
    echo "未找到 @oai/artifact-tool 工作区初始化脚本"
    exit 1
  fi
  node "$setup_script" --workspace "$PWD"
fi
HOST_VALUE="$(news_from_ai_resolve_host)"
PORT_VALUE="${PORT:-${NEWS_FROM_AI_DATATOPPT_PORT_DEFAULT:-4311}}"

if [[ -f logs/server.pid ]] && kill -0 "$(<logs/server.pid)" 2>/dev/null; then
  echo "PPT 工作台已运行，请打开：http://${HOST_VALUE}:${PORT_VALUE}"
  exit 0
fi
HOST="$HOST_VALUE" PORT="$PORT_VALUE" nohup node --experimental-strip-types src/server.ts > logs/server.log 2>&1 &
echo $! > logs/server.pid

for _ in {1..30}; do
  if ! kill -0 "$(<logs/server.pid)" 2>/dev/null; then
    rm -f logs/server.pid
    echo "PPT 工作台启动失败，日志如下："
    cat logs/server.log
    exit 1
  fi
  if curl -fsS "http://${HOST_VALUE}:${PORT_VALUE}/api/health" >/dev/null 2>&1; then
    echo "PPT 工作台已启动，请打开：http://${HOST_VALUE}:${PORT_VALUE}"
    exit 0
  fi
  sleep 0.2
done

rm -f logs/server.pid
echo "PPT 工作台启动超时，日志如下："
cat logs/server.log
exit 1
