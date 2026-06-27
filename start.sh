#!/usr/bin/env bash
set -euo pipefail

# 从仓库根目录启动本地工作台。
# 用法：
#   ./start.sh                 # 默认使用今天日期，127.0.0.1:8765
#   ./start.sh 2026-06-27      # 指定日期
#   HOST=0.0.0.0 PORT=9000 ./start.sh 2026-06-27

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

DATE_ARG="${1:-$(date +%F)}"
HOST_ARG="${HOST:-127.0.0.1}"
PORT_ARG="${PORT:-8765}"
CONFIG_ARG="${CONFIG:-config.yaml}"

if ! command -v news-ai >/dev/null 2>&1; then
  echo "未找到 news-ai 命令。请先激活环境并安装项目："
  echo "  conda activate news-from-ai"
  echo "  pip install -e . --no-deps --no-build-isolation"
  exit 1
fi

echo "启动 AI 资讯日报工作台"
echo "  日期: ${DATE_ARG}"
echo "  地址: http://${HOST_ARG}:${PORT_ARG}"
echo "  配置: ${CONFIG_ARG}"

exec news-ai --root "$SCRIPT_DIR" --config "$CONFIG_ARG" serve --date "$DATE_ARG" --host "$HOST_ARG" --port "$PORT_ARG"
