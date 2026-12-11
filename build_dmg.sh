#!/usr/bin/env bash
# 构建 MathPrinter.app 并打包成可拖入 /Applications 的 DMG。
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  echo "找不到 $PYTHON，请先创建 .venv 并安装 requirements.txt" >&2
  exit 1
fi

VERSION="$("$PYTHON" -c 'import mathprinter; print(mathprinter.__version__)')"
APP="dist/MathPrinter.app"
DMG="dist/MathPrinter-${VERSION}.dmg"
STAGE="build/dmg"

if ! "$PYTHON" -c 'import PyInstaller' >/dev/null 2>&1; then
  echo "安装 PyInstaller…"
  "$PYTHON" -m pip install pyinstaller
fi

echo "生成应用图标…"
"$PYTHON" scripts/make_icon.py

echo "构建 ${APP}…"
rm -rf build/MathPrinter dist/MathPrinter.app "$DMG"
"$PYTHON" -m PyInstaller --noconfirm --clean MathPrinter.spec

if [[ ! -d "$APP" ]]; then
  echo "构建失败：没有生成 $APP" >&2
  exit 1
fi

# 本地构建用 ad-hoc 签名即可；从网络下载时仍可能需要在“隐私与安全性”里放行。
echo "ad-hoc 签名…"
codesign --force --deep --sign - "$APP"

echo "准备 DMG 内容…"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

echo "生成 ${DMG}…"
hdiutil create \
  -volname "MathPrinter" \
  -srcfolder "$STAGE" \
  -ov \
  -format UDZO \
  -fs HFS+ \
  "$DMG" >/dev/null

echo
echo "完成：$DMG"
shasum -a 256 "$DMG"
echo "发布到 GitHub Releases：./scripts/publish_release.sh"

if [[ "${SMOKE:-0}" == "1" ]]; then
  echo "启动应用做 5 秒冒烟测试…"
  MATHPINTER_REDUCED_MOTION=1 "$APP/Contents/MacOS/MathPrinter" >/tmp/mathprinter-smoke.log 2>&1 &
  pid=$!
  sleep 5
  if kill -0 "$pid" >/dev/null 2>&1; then
    kill "$pid" >/dev/null 2>&1 || true
    wait "$pid" >/dev/null 2>&1 || true
    echo "冒烟测试通过：进程保持运行"
  else
    echo "冒烟测试失败，日志：" >&2
    cat /tmp/mathprinter-smoke.log >&2 || true
    exit 1
  fi
fi
