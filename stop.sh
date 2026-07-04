#!/usr/bin/env bash
set -euo pipefail

# 停止服务
# 用法：
#   ./stop.sh [超时秒数]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

TIMEOUT="${1:-10}"

# 查找 news-ai 命令
if command -v news-ai >/dev/null 2>&1; then
  CMD="news-ai"
elif python3 -m news_from_ai --help >/dev/null 2>&1; then
  CMD="python3 -m news_from_ai"
else
  echo "错误: 未找到 news-ai 命令"
  echo "请先激活环境并安装项目："
  echo "  conda activate news-from-ai"
  echo "  pip install -e . --no-deps --no-build-isolation"
  exit 1
fi

exec $CMD --root "$SCRIPT_DIR" server stop --timeout "$TIMEOUT"
