#!/usr/bin/env bash
# 本地无 Docker 环境启动 MinIO 服务（开发与联调用途）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MINIO_BIN="${MINIO_BIN:-${SCRIPT_DIR}/bin/minio}"
MINIO_DATA="${MINIO_DATA:-${SCRIPT_DIR}/data}"

if [ ! -x "${MINIO_BIN}" ]; then
  echo "未找到 MinIO 二进制: ${MINIO_BIN}" >&2
  exit 1
fi

mkdir -p "${MINIO_DATA}"
export MINIO_ROOT_USER="${MINIO_ROOT_USER:-crowdlens}"
export MINIO_ROOT_PASSWORD="${MINIO_ROOT_PASSWORD:-crowdlens123456}"

exec "${MINIO_BIN}" server "${MINIO_DATA}" \
  --address "${MINIO_ADDRESS:-:9000}" \
  --console-address "${MINIO_CONSOLE_ADDRESS:-:9001}"
