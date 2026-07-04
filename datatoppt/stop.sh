#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
if [[ ! -f logs/server.pid ]]; then
  echo "服务未运行"
  exit 0
fi
pid="$(<logs/server.pid)"
if kill -0 "$pid" 2>/dev/null; then kill "$pid"; fi
rm -f logs/server.pid
echo "服务已停止"
