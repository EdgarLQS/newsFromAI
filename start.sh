#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$ROOT_DIR/service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT_DIR/service-ports.sh"
fi

HOST_VALUE="$(news_from_ai_resolve_host)"
DATACOLLECTION_PORT_VALUE="${DATACOLLECTION_PORT:-${NEWS_FROM_AI_DATACOLLECTION_PORT_DEFAULT:-8765}}"
DATATOPPT_PORT_VALUE="${DATATOPPT_PORT:-${NEWS_FROM_AI_DATATOPPT_PORT_DEFAULT:-4310}}"
PPTTOVIDEO_PORT_VALUE="${PPTTOVIDEO_PORT:-${NEWS_FROM_AI_PPTTOVIDEO_PORT_DEFAULT:-4320}}"
TARGET="${1:-all}"
DATE_VALUE="${2:-$(date +%F)}"

usage() {
  cat <<EOF
用法: ./start.sh [all|datacollection|datatoppt|ppttovideo] [日期]

默认启动全部服务。
仅在启动 datacollection 或 all 时使用日期参数，格式 YYYY-MM-DD。
EOF
}

is_date() {
  [[ "$1" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]
}

health_url() {
  case "$1" in
    datacollection) printf 'http://%s:%s/api/status' "$HOST_VALUE" "$DATACOLLECTION_PORT_VALUE" ;;
    datatoppt) printf 'http://%s:%s/api/health' "$HOST_VALUE" "$DATATOPPT_PORT_VALUE" ;;
    ppttovideo) printf 'http://%s:%s/api/health' "$HOST_VALUE" "$PPTTOVIDEO_PORT_VALUE" ;;
    *) return 1 ;;
  esac
}

service_url() {
  printf 'http://%s:%s' "$HOST_VALUE" "$(service_port "$1")"
}

service_port() {
  case "$1" in
    datacollection) printf '%s' "$DATACOLLECTION_PORT_VALUE" ;;
    datatoppt) printf '%s' "$DATATOPPT_PORT_VALUE" ;;
    ppttovideo) printf '%s' "$PPTTOVIDEO_PORT_VALUE" ;;
    *) return 1 ;;
  esac
}

service_dir() {
  case "$1" in
    datacollection) printf '%s' "$ROOT_DIR/datacollection" ;;
    datatoppt) printf '%s' "$ROOT_DIR/datatoppt" ;;
    ppttovideo) printf '%s' "$ROOT_DIR/ppttovideo" ;;
    *) return 1 ;;
  esac
}

service_start() {
  local service="$1"
  local url page_url
  url="$(health_url "$service")"
  page_url="$(service_url "$service")"

  if curl -fsS "$url" >/dev/null 2>&1; then
    printf '[%s] 已在运行，请打开：%s\n' "$service" "$page_url"
    return 0
  fi

  case "$service" in
    datacollection)
      if [[ ! "$DATE_VALUE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
        printf '[%s] 日期格式不正确：%s\n' "$service" "$DATE_VALUE"
        return 1
      fi
      (cd "$(service_dir "$service")" && HOST="$HOST_VALUE" PORT="$(service_port "$service")" ./start.sh "$DATE_VALUE") &
      local launcher_pid="$!"
      for _ in {1..60}; do
        if curl -fsS "$url" >/dev/null 2>&1; then
          printf '[%s] 已启动，请打开：%s\n' "$service" "$page_url"
          return 0
        fi
        if ! kill -0 "$launcher_pid" 2>/dev/null; then
          printf '[%s] 启动失败\n' "$service"
          return 1
        fi
        sleep 0.5
      done
      printf '[%s] 启动超时，请打开：%s\n' "$service" "$page_url"
      return 1
      ;;
    datatoppt|ppttovideo)
      if (cd "$(service_dir "$service")" && HOST="$HOST_VALUE" PORT="$(service_port "$service")" ./start.sh); then
        if curl -fsS "$url" >/dev/null 2>&1; then
          printf '[%s] 已启动，请打开：%s\n' "$service" "$page_url"
          return 0
        fi
        printf '[%s] 启动完成但健康检查未通过，请打开：%s\n' "$service" "$page_url"
        return 1
      fi
      printf '[%s] 启动失败\n' "$service"
      return 1
      ;;
    *)
      printf '未知服务：%s\n' "$service"
      return 1
      ;;
  esac
}

if [[ "$TARGET" == "-h" || "$TARGET" == "--help" ]]; then
  usage
  exit 0
fi

if is_date "$TARGET"; then
  DATE_VALUE="$TARGET"
  TARGET="all"
fi

case "$TARGET" in
  all|datacollection|datatoppt|ppttovideo) ;;
  *)
    usage
    exit 1
    ;;
esac

SERVICES=()
if [[ "$TARGET" == "all" ]]; then
  SERVICES=(datacollection datatoppt ppttovideo)
else
  SERVICES=("$TARGET")
fi

echo "启动本地工作台"
echo "  地址: http://${HOST_VALUE}:${DATACOLLECTION_PORT_VALUE} (datacollection)"
echo "  地址: http://${HOST_VALUE}:${DATATOPPT_PORT_VALUE} (datatoppt)"
echo "  地址: http://${HOST_VALUE}:${PPTTOVIDEO_PORT_VALUE} (ppttovideo)"
echo

failed=0
for service in "${SERVICES[@]}"; do
  if ! service_start "$service"; then
    failed=1
  fi
done

if [[ "$failed" -ne 0 ]]; then
  echo
  echo "部分服务启动失败，请检查上面的输出。"
  exit 1
fi

echo
echo "全部请求已处理完成。"
