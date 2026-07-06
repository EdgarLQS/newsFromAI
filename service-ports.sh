# Shared localhost defaults for the three services.
# Individual scripts can override these via HOST/PORT when needed.

NEWS_FROM_AI_HOST_DEFAULT="127.0.0.1"
NEWS_FROM_AI_DATACOLLECTION_PORT_DEFAULT="4310"
NEWS_FROM_AI_DATATOPPT_PORT_DEFAULT="4311"
NEWS_FROM_AI_PPTTOVIDEO_PORT_DEFAULT="4312"

news_from_ai_is_bind_host() {
  case "$1" in
    localhost|127.0.0.1|0.0.0.0|::1) return 0 ;;
  esac

  [[ "$1" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]
}

news_from_ai_resolve_host() {
  local host_value="${NEWS_FROM_AI_HOST:-${BIND_HOST:-}}"

  if [[ -z "$host_value" && -n "${HOST:-}" ]] && news_from_ai_is_bind_host "$HOST"; then
    host_value="$HOST"
  fi

  printf '%s' "${host_value:-${NEWS_FROM_AI_HOST_DEFAULT:-127.0.0.1}}"
}
