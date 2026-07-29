#!/usr/bin/env bash

set -u

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
data_dir="$repo_root/datacollection"
cache_dir="${UV_CACHE_DIR:-/tmp/news_from_ai_uv_cache}"

export TZ="Asia/Shanghai"
export HTTP_PROXY="${HTTP_PROXY:-http://127.0.0.1:7897}"
export HTTPS_PROXY="${HTTPS_PROXY:-http://127.0.0.1:7897}"
export WSS_PROXY="${WSS_PROXY:-http://127.0.0.1:7897}"

date_value="$(date '+%Y-%m-%d')"
slot="manual"

output_dir="$repo_root/output/editorial/$date_value"
printf '开始采集：%s %s（Asia/Shanghai）\n' "$date_value" "$slot"
printf '代理：%s\n' "$HTTP_PROXY"

if ! cd "$data_dir"; then
  printf '错误：无法进入采集目录：%s\n' "$data_dir" >&2
  exit 1
fi

if ! UV_CACHE_DIR="$cache_dir" uv run news-ai --root .. --config config.yaml \
  prepare --date "$date_value" --refresh; then
  printf '采集失败：保留已有分析文件，未执行任何分析或发布操作。\n' >&2
  exit 1
fi

if [[ ! -f "$output_dir/candidates.json" || ! -f "$output_dir/candidates.md" ]]; then
  printf '错误：采集命令成功但候选文件不完整：%s\n' "$output_dir" >&2
  exit 1
fi

printf '采集完成：%s\n' "$output_dir"
printf '候选文件：candidates.json candidates.md\n'
