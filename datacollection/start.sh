#!/usr/bin/env bash
set -euo pipefail

# 从仓库根目录启动本地工作台。
# 用法：
#   ./start.sh                 # 默认使用今天日期，127.0.0.1:8765
#   ./start.sh 2026-06-27      # 指定日期
#   HOST=0.0.0.0 PORT=9000 ./start.sh 2026-06-27

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 项目根目录为父层（数据已统一迁至 ../output/ 和 ../database/）
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

# 帮助信息
show_help() {
  cat <<EOF
用法: ./start.sh [日期] [选项]

参数:
  日期                    可选，格式 YYYY-MM-DD，默认为今天

环境变量:
  HOST                    绑定地址，默认 127.0.0.1（仅本机访问）
  PORT                    绑定端口，默认 8765
  CONFIG                  配置文件路径，默认 config.yaml

示例:
  ./start.sh                           # 使用今天日期，127.0.0.1:8765
  ./start.sh 2026-06-27                # 指定日期
  HOST=0.0.0.0 PORT=9000 ./start.sh    # 自定义地址端口

安全警告:
  使用 HOST=0.0.0.0 会将无认证的服务接口暴露到局域网，
  仅在可信网络环境中使用。当前接口可写入文件并触发 LLM/TTS 操作。

帮助:
  ./start.sh --help                    # 显示此帮助信息
EOF
}

# 检查 --help 参数
if [[ "${1:-}" == "--help" ]] || [[ "${1:-}" == "-h" ]]; then
  show_help
  exit 0
fi

# 检查参数数量（最多 1 个：日期）
if [[ $# -gt 1 ]]; then
  echo "错误: 参数过多"
  echo "用法: ./start.sh [日期]"
  echo "运行 ./start.sh --help 查看帮助"
  exit 1
fi

DATE_ARG="${1:-$(date +%F)}"

# 验证日期格式（简单的 YYYY-MM-DD 检查）
if ! [[ "$DATE_ARG" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
  echo "错误: 日期格式不正确"
  echo "期望格式: YYYY-MM-DD (例如: 2026-06-27)"
  echo "收到: $DATE_ARG"
  exit 1
fi

HOST_ARG="${HOST:-127.0.0.1}"
PORT_ARG="${PORT:-8765}"
CONFIG_ARG="${CONFIG:-config.yaml}"

# 安全警告：远程绑定
if [[ "$HOST_ARG" == "0.0.0.0" ]]; then
  echo "⚠️  安全警告: HOST=0.0.0.0 会将服务暴露到局域网"
  echo "   当前接口无认证，可写入文件并触发 LLM/TTS 操作"
  echo "   请确保仅在可信网络中使用"
  echo ""
  sleep 2
fi

# 检查端口占用
if command -v lsof >/dev/null 2>&1; then
  if lsof -i :"$PORT_ARG" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "错误: 端口 $PORT_ARG 已被占用"
    echo "正在使用的进程:"
    lsof -i :"$PORT_ARG" -sTCP:LISTEN || true
    exit 1
  fi
fi

# 查找 news-ai 命令
if command -v news-ai >/dev/null 2>&1; then
  CMD="news-ai"
elif python3 -m news_from_ai --help >/dev/null 2>&1; then
  CMD="python3 -m news_from_ai"
elif command -v conda >/dev/null 2>&1; then
  # Try conda run as fallback
  if conda run -n news-from-ai news-ai --help >/dev/null 2>&1; then
    CMD="conda run -n news-from-ai news-ai"
  else
    echo "错误: 未找到 news-ai 命令"
    echo ""
    echo "请先激活环境并安装项目："
    echo "  conda env create -f environment.yml"
    echo "  conda activate news-from-ai"
    echo "  pip install -e . --no-deps --no-build-isolation"
    exit 1
  fi
else
  echo "错误: 未找到 news-ai 命令"
  echo ""
  echo "请先激活环境并安装项目："
  echo "  conda env create -f environment.yml"
  echo "  conda activate news-from-ai"
  echo "  pip install -e . --no-deps --no-build-isolation"
  exit 1
fi

echo "启动 AI 资讯日报工作台"
echo "  日期: ${DATE_ARG}"
echo "  地址: http://${HOST_ARG}:${PORT_ARG}"
echo "  配置: ${CONFIG_ARG}"
echo "  命令: ${CMD}"
echo ""

exec $CMD --root "$ROOT_DIR" --config "$SCRIPT_DIR/config.yaml" serve --date "$DATE_ARG" --host "$HOST_ARG" --port "$PORT_ARG"
