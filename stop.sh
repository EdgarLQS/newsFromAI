#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$ROOT_DIR/service-ports.sh" ]]; then
  # shellcheck disable=SC1091
  source "$ROOT_DIR/service-ports.sh"
fi

HOST_VALUE="$(news_from_ai_resolve_host)"
TARGET="${1:-all}"

usage() {
  cat <<EOF
用法: ./stop.sh [all|datacollection|datatoppt|ppttovideo]

默认停止全部服务。
EOF
}

service_dir() {
  case "$1" in
    datacollection) printf '%s' "$ROOT_DIR/datacollection" ;;
    datatoppt) printf '%s' "$ROOT_DIR/datatoppt" ;;
    ppttovideo) printf '%s' "$ROOT_DIR/ppttovideo" ;;
    *) return 1 ;;
  esac
}

service_port() {
  case "$1" in
    datacollection) printf '%s' "${NEWS_FROM_AI_DATACOLLECTION_PORT_DEFAULT:-8765}" ;;
    datatoppt) printf '%s' "${NEWS_FROM_AI_DATATOPPT_PORT_DEFAULT:-4310}" ;;
    ppttovideo) printf '%s' "${NEWS_FROM_AI_PPTTOVIDEO_PORT_DEFAULT:-4320}" ;;
    *) return 1 ;;
  esac
}

service_stop() {
  local service="$1"
  local url="http://${HOST_VALUE}:$(service_port "$service")"

  if [[ ! -d "$(service_dir "$service")" ]]; then
    printf '[%s] 目录不存在，跳过。\n' "$service"
    return 0
  fi

  case "$service" in
    datacollection)
      if (cd "$(service_dir "$service")" && ./stop.sh); then
        printf '[%s] 已停止。\n' "$service"
        return 0
      fi
      printf '[%s] 停止失败，请检查：%s\n' "$service" "$url"
      return 1
      ;;
    datatoppt|ppttovideo)
      if (cd "$(service_dir "$service")" && ./stop.sh); then
        printf '[%s] 已停止。\n' "$service"
        return 0
      fi
      printf '[%s] 停止失败，请检查：%s\n' "$service" "$url"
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

failed=0
for service in "${SERVICES[@]}"; do
  if ! service_stop "$service"; then
    failed=1
  fi
done

if [[ "$failed" -ne 0 ]]; then
  exit 1
fi

echo "全部请求已处理完成。"
