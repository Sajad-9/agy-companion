#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${HOME}/.gemini/config/plugins/agy-companion"

echo "Installing Agy Companion plugin to ${TARGET_DIR} ..."
mkdir -p "${TARGET_DIR}"

for item in plugin.json mcp_config.json hooks.json README.md LICENSE assets dist rules skills; do
  if [ -e "${REPO_ROOT}/${item}" ]; then
    rm -rf "${TARGET_DIR}/${item}"
    cp -R "${REPO_ROOT}/${item}" "${TARGET_DIR}/${item}"
  fi
done

mkdir -p "${TARGET_DIR}/server"
cp "${REPO_ROOT}/server/"*.py "${REPO_ROOT}/server/pyproject.toml" "${TARGET_DIR}/server/"

# Use python3 on macOS/Linux hooks
if command -v python3 >/dev/null 2>&1; then
  sed -i.bak 's/"python \.\/server\/hook_handler\.py"/"python3 .\/server\/hook_handler.py"/g' "${TARGET_DIR}/hooks.json" && rm -f "${TARGET_DIR}/hooks.json.bak"
fi

if command -v uv >/dev/null 2>&1; then
  echo "Pre-syncing Python MCP server dependencies with uv..."
  (cd "${TARGET_DIR}/server" && uv sync)
else
  echo "Warning: uv not found in PATH. Install uv (https://docs.astral.sh/uv/) for MCP server execution."
fi

echo "Installed! Open Antigravity and ask: 'Open my Agy Companion pet and RGB studio'"
