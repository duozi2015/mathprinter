#!/usr/bin/env bash
# 发布当前版本：创建/更新 git tag，把 DMG 作为 GitHub Release 附件上传。
#
# 用法：
#   ./scripts/publish_release.sh
#   NOTES_FILE=/path/to/notes.md ./scripts/publish_release.sh
#
# 更新器会优先读取 GitHub Release 附件的 digest，并兼容发布说明里的
# “SHA-256: <hash>” 行，所以脚本会自动把校验值补进发布说明。
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.venv/bin/python}"
VERSION="$("$PYTHON" -c 'import mathprinter; print(mathprinter.__version__)')"
TAG="v${VERSION}"
DMG="dist/MathPrinter-${VERSION}.dmg"
TITLE="${TITLE:-MathPrinter ${TAG}}"

if [[ ! -f "$DMG" ]]; then
  echo "找不到 $DMG，请先运行 ./build_dmg.sh" >&2
  exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
  echo "工作区还有未提交的改动，请先提交后再发布。" >&2
  git status --short >&2
  exit 1
fi

if ! command -v gh >/dev/null 2>&1; then
  echo "找不到 GitHub CLI（gh），请先安装并登录。" >&2
  exit 1
fi

SHA="$(shasum -a 256 "$DMG" | awk '{print $1}')"
echo "版本：$VERSION"
echo "安装包：$DMG"
echo "SHA-256：$SHA"

TEMP_NOTES=""
if [[ -n "${NOTES_FILE:-}" ]]; then
  if [[ ! -f "$NOTES_FILE" ]]; then
    echo "找不到发布说明：$NOTES_FILE" >&2
    exit 1
  fi
else
  TEMP_NOTES="$(mktemp -t mathprinter-release-XXXXXX)"
  NOTES_FILE="$TEMP_NOTES"
  cat > "$NOTES_FILE" <<EOF
## MathPrinter ${TAG}

- 版本：${VERSION}
- 安装包：$(basename "$DMG")

### 安装

下载 DMG，打开后把 MathPrinter 拖入 Applications。

> 当前为 ad-hoc 签名。首次打开如被 Gatekeeper 拦截，请在“系统设置 → 隐私与安全性”中允许。
EOF
fi

cleanup() {
  if [[ -n "$TEMP_NOTES" ]]; then
    rm -f "$TEMP_NOTES"
  fi
}
trap cleanup EXIT

if ! grep -qiE 'sha[-_ ]?256' "$NOTES_FILE"; then
  {
    echo
    echo "### 校验"
    echo
    echo "SHA-256: \`${SHA}\`"
  } >> "$NOTES_FILE"
fi

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git push origin "$BRANCH"

if git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null; then
  TAG_COMMIT="$(git rev-list -n 1 "$TAG")"
  HEAD_COMMIT="$(git rev-parse HEAD)"
  if [[ "$TAG_COMMIT" != "$HEAD_COMMIT" ]]; then
    echo "tag ${TAG} 已存在，但指向 $TAG_COMMIT 而不是当前 HEAD $HEAD_COMMIT。" >&2
    echo "请提升版本号，或删除旧 tag 后重新发布。" >&2
    exit 1
  fi
  echo "tag ${TAG} 已存在且指向当前提交，将复用。"
else
  git tag -a "$TAG" -m "MathPrinter ${TAG}"
fi
git push origin "$TAG"

if gh release view "$TAG" >/dev/null 2>&1; then
  gh release edit "$TAG" --title "$TITLE" --notes-file "$NOTES_FILE"
  gh release upload "$TAG" "$DMG" --clobber
else
  gh release create "$TAG" "$DMG" --title "$TITLE" --notes-file "$NOTES_FILE"
fi

echo
echo "发布完成：https://github.com/duozi2015/mathprinter/releases/tag/${TAG}"
