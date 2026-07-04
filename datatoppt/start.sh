#!/bin/zsh
set -euo pipefail
unsetopt BG_NICE
cd "${0:A:h}"
mkdir -p logs
if [[ ! -e node_modules/@oai/artifact-tool ]]; then
  setup_script="$(find "$HOME/.codex/plugins/cache/openai-primary-runtime/presentations" -path '*/skills/presentations/container_tools/setup_artifact_tool_workspace.mjs' -print -quit)"
  if [[ -z "$setup_script" ]]; then
    echo "未找到 @oai/artifact-tool 工作区初始化脚本"
    exit 1
  fi
  node "$setup_script" --workspace "$PWD"
fi
if [[ -f logs/server.pid ]] && kill -0 "$(<logs/server.pid)" 2>/dev/null; then
  echo "服务已运行：http://127.0.0.1:${PORT:-4310}"
  exit 0
fi
PORT="${PORT:-4310}" nohup node --experimental-strip-types src/server.ts > logs/server.log 2>&1 &
echo $! > logs/server.pid
echo "服务已启动：http://127.0.0.1:${PORT:-4310}"
