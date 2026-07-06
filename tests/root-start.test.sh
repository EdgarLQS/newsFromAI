#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_DIR="$(mktemp -d)"
trap 'rm -rf "$TEST_DIR"' EXIT

cp "$ROOT_DIR/start.sh" "$ROOT_DIR/service-ports.sh" "$TEST_DIR/"

curl() {
  [[ "${*: -1}" == "http://127.0.0.1:4310/api/status" ]]
}
export -f curl

if ! output="$($TEST_DIR/start.sh datacollection 2>&1)"; then
  printf '%s\n' "$output"
  echo "FAIL: datacollection should be detected through /api/status"
  exit 1
fi

expected='[datacollection] 已在运行，请打开：http://127.0.0.1:4310'
if [[ "$output" != *"$expected"* ]]; then
  printf '%s\n' "$output"
  echo "FAIL: datacollection page URL is incorrect"
  exit 1
fi

echo "PASS: root launcher uses the datacollection status endpoint"
