#!/usr/bin/env bash
# Build PersonalPMDesktop-<version>-macos-<arch>.dmg from dist/PersonalPMDesktop.app
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${PM_VERSION:-}"
if [[ -z "${VERSION}" ]]; then
  VERSION="$(python3 - "${ROOT}/pyproject.toml" <<'PY'
import re, sys, pathlib
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
print(re.search(r'(?m)^version\s*=\s*"([^"]+)"', text).group(1))
PY
)"
fi

ARCH="${PM_ARCH:-}"
if [[ -z "${ARCH}" ]]; then
  MACHINE="$(uname -m)"
  case "${MACHINE}" in
    arm64|aarch64) ARCH="arm64" ;;
    x86_64|amd64) ARCH="x86_64" ;;
    *) ARCH="${MACHINE}" ;;
  esac
fi

APP="${ROOT}/dist/PersonalPMDesktop.app"
if [[ ! -d "${APP}" ]]; then
  echo "missing ${APP}; run packaging/build.py first" >&2
  exit 1
fi

STAGING="${ROOT}/dist/dmg-staging"
DMG_NAME="PersonalPMDesktop-${VERSION}-macos-${ARCH}.dmg"
DMG_PATH="${ROOT}/dist/${DMG_NAME}"

rm -rf "${STAGING}"
mkdir -p "${STAGING}"
cp -R "${APP}" "${STAGING}/PersonalPMDesktop.app"
ln -s /Applications "${STAGING}/Applications"

rm -f "${DMG_PATH}"
hdiutil create \
  -volname "PersonalPMDesktop" \
  -srcfolder "${STAGING}" \
  -ov \
  -format UDZO \
  "${DMG_PATH}"

rm -rf "${STAGING}"
echo "wrote ${DMG_PATH}"
