"""从 GitHub Releases 检查和安装 MathPrinter 更新。

设计原则：

* 只使用标准库（``urllib`` / ``json`` / ``hashlib``），不增加运行时依赖；
* 下载后必须校验 SHA-256，校验失败绝不安装；
* 只有在打包后的 ``.app`` 中、且应用目录可写时才自动替换，
  否则退回到 Finder 打开 DMG，让用户手动拖入 Applications。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from . import __version__

GITHUB_REPO = "duozi2015/mathprinter"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
USER_AGENT = f"MathPrinter-Updater/{__version__}"

_CHUNK_SIZE = 256 * 1024
_MAX_RELEASE_BYTES = 2 * 1024 * 1024

_SHA256_RE = re.compile(r"(?i)sha[\s_-]*256[^0-9a-f]{0,8}([0-9a-f]{64})")
_VERSION_RE = re.compile(r"^\d+(?:\.\d+)*$")

ProgressCallback = Callable[[int, int | None], None]


class UpdateError(RuntimeError):
    """更新流程中可以直接展示给用户的错误。"""


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    title: str
    page_url: str
    notes: str
    dmg_url: str
    dmg_name: str
    sha256: str | None = None
    size: int | None = None
    published_at: str = ""


# ---------------------------------------------------------------------------
# 版本与发布信息
# ---------------------------------------------------------------------------


def normalize_version(text: str) -> str:
    value = str(text).strip()
    if value[:1] in {"v", "V"}:
        value = value[1:]
    if not _VERSION_RE.fullmatch(value):
        raise UpdateError(f"无法识别的版本号：{text!r}")
    return value


def parse_version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in normalize_version(text).split("."))


def _comparison_key(text: str) -> tuple[int, ...]:
    parts = list(parse_version(text))
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    return _comparison_key(latest) > _comparison_key(current)


def sha256_from_text(text: str) -> str | None:
    match = _SHA256_RE.search(text or "")
    return match.group(1).lower() if match else None


def _asset_sha256(asset: Mapping[str, Any]) -> str | None:
    digest = asset.get("digest")
    if isinstance(digest, str):
        match = re.search(r"(?i)sha256:([0-9a-f]{64})", digest)
        if match:
            return match.group(1).lower()
    return None


def _select_dmg_asset(
    assets: list[Mapping[str, Any]], version: str
) -> Mapping[str, Any] | None:
    candidates = [
        asset
        for asset in assets
        if isinstance(asset.get("name"), str)
        and asset["name"].lower().endswith(".dmg")
        and asset.get("browser_download_url")
    ]
    if not candidates:
        return None

    exact_name = f"mathprinter-{version}.dmg"
    for asset in candidates:
        if asset["name"].lower() == exact_name:
            return asset
    for asset in candidates:
        if asset["name"].lower().startswith("mathprinter"):
            return asset
    return candidates[0]


def parse_release(payload: Mapping[str, Any]) -> ReleaseInfo:
    if not isinstance(payload, Mapping):
        raise UpdateError("更新服务器返回了无法识别的数据")

    tag = str(payload.get("tag_name") or "").strip()
    version = normalize_version(tag)
    notes = str(payload.get("body") or "")

    assets = payload.get("assets")
    if not isinstance(assets, list):
        assets = []
    asset = _select_dmg_asset(assets, version)
    if asset is None:
        raise UpdateError(f"v{version} 的发布页缺少 DMG 安装包")

    name = Path(str(asset["name"])).name
    url = str(asset["browser_download_url"])
    digest = _asset_sha256(asset) or sha256_from_text(notes)
    size = asset.get("size")
    if not isinstance(size, int):
        size = None

    return ReleaseInfo(
        version=version,
        tag=tag,
        title=str(payload.get("name") or tag),
        page_url=str(payload.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"),
        notes=notes,
        dmg_url=url,
        dmg_name=name,
        sha256=digest,
        size=size,
        published_at=str(payload.get("published_at") or ""),
    )


def fetch_latest_release(
    *,
    api_url: str = LATEST_RELEASE_API,
    timeout: float = 10.0,
    opener: Callable[..., Any] | None = None,
) -> ReleaseInfo:
    """读取 GitHub 的 latest release；网络/HTTP/格式错误统一抛 UpdateError。"""
    request = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=timeout) as response:
            raw = response.read(_MAX_RELEASE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("还没有发布任何版本") from exc
        if exc.code in {403, 429}:
            raise UpdateError("GitHub 暂时限制了更新检查，请稍后再试") from exc
        raise UpdateError(f"检查更新失败（HTTP {exc.code}）") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"无法连接更新服务器：{reason}") from exc
    except TimeoutError as exc:
        raise UpdateError("检查更新超时，请稍后再试") from exc

    if len(raw) > _MAX_RELEASE_BYTES:
        raise UpdateError("更新信息过大，已停止处理")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("更新服务器返回了无法解析的数据") from exc
    return parse_release(payload)


# ---------------------------------------------------------------------------
# 下载与校验
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def update_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "MathPrinter" / "Updates"


def download_update(
    release: ReleaseInfo,
    *,
    dest_dir: Path | None = None,
    timeout: float = 30.0,
    progress: ProgressCallback | None = None,
    opener: Callable[..., Any] | None = None,
) -> Path:
    """下载 DMG 到本地并校验 SHA-256，返回安装包路径。"""
    if not release.sha256:
        raise UpdateError("发布信息缺少 SHA-256 校验值，已停止下载")
    expected = release.sha256.lower()

    target_dir = Path(dest_dir) if dest_dir is not None else update_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    name = Path(release.dmg_name).name
    if not name.lower().endswith(".dmg"):
        raise UpdateError("发布附件不是 DMG 安装包")
    destination = target_dir / name

    if destination.is_file() and sha256_file(destination) == expected:
        return destination

    partial = destination.with_name(destination.name + ".part")
    partial.unlink(missing_ok=True)

    request = urllib.request.Request(
        release.dmg_url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"},
    )
    open_url = opener or urllib.request.urlopen
    digest = hashlib.sha256()
    downloaded = 0

    try:
        with open_url(request, timeout=timeout) as response:
            total_header = response.headers.get("Content-Length")
            try:
                total = int(total_header) if total_header is not None else None
            except (TypeError, ValueError):
                total = None
            with partial.open("wb") as handle:
                while True:
                    chunk = response.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    if progress is not None:
                        progress(downloaded, total)
    except urllib.error.HTTPError as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"下载更新失败（HTTP {exc.code}）") from exc
    except urllib.error.URLError as exc:
        partial.unlink(missing_ok=True)
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"下载更新失败：{reason}") from exc
    except OSError as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"无法写入更新文件：{exc}") from exc
    except Exception:
        partial.unlink(missing_ok=True)
        raise

    actual = digest.hexdigest()
    if actual != expected:
        partial.unlink(missing_ok=True)
        raise UpdateError(
            "下载的安装包校验失败（SHA-256 不匹配），已删除，请稍后重试"
        )

    os.replace(partial, destination)
    return destination


def freeze_app_path() -> Path | None:
    """返回当前运行中的 .app 路径；开发模式返回 None。"""
    if not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable).resolve()
    for parent in executable.parents:
        if parent.suffix.lower() == ".app":
            return parent
    return None


def can_auto_install(app_path: Path | None = None) -> bool:
    app = Path(app_path) if app_path is not None else freeze_app_path()
    if app is None:
        return False
    # Gatekeeper 的 App Translocation 会把 DMG 里的应用复制到随机只读路径。
    # 那里不是真正的安装位置，不能原地替换，必须让用户拖入 Applications。
    if any(part.lower() == "apptranslocation" for part in app.parts):
        return False
    try:
        return app.is_dir() and os.access(app.parent, os.W_OK)
    except OSError:
        return False


def verify_dmg(dmg_path: Path, *, timeout: float = 90.0) -> None:
    """挂载 DMG，确认其中包含可校验签名的 MathPrinter.app。"""
    dmg = Path(dmg_path)
    if not dmg.is_file():
        raise UpdateError("找不到已下载的 DMG 安装包")

    mount = Path(tempfile.mkdtemp(prefix="mathprinter-dmg-"))
    attached = False
    try:
        try:
            result = subprocess.run(
                [
                    "hdiutil",
                    "attach",
                    "-nobrowse",
                    "-readonly",
                    "-mountpoint",
                    str(mount),
                    str(dmg),
                ],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateError(f"无法挂载更新安装包：{exc}") from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise UpdateError(f"无法挂载更新安装包：{detail[:160]}")
        attached = True

        bundle = mount / "MathPrinter.app"
        if not bundle.is_dir():
            raise UpdateError("更新安装包中缺少 MathPrinter.app")

        try:
            check = subprocess.run(
                ["codesign", "--verify", "--deep", "--strict", str(bundle)],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise UpdateError(f"无法校验更新签名：{exc}") from exc
        if check.returncode != 0:
            detail = (check.stderr or check.stdout or "").strip()
            raise UpdateError(f"更新签名校验失败：{detail[:160]}")
    finally:
        if attached:
            try:
                subprocess.run(
                    ["hdiutil", "detach", str(mount), "-quiet"],
                    capture_output=True,
                    timeout=30,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            mount.rmdir()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# 安装 / 打开
# ---------------------------------------------------------------------------


def launch_install_helper(
    dmg_path: Path,
    app_path: Path | None = None,
    *,
    wait_pid: int | None = None,
) -> Path:
    """启动一个脱离当前进程的安装脚本，返回日志路径。

    脚本会等待当前应用退出，然后挂载 DMG、替换 .app、重新启动。
    替换前会保留旧版本；复制失败时自动回滚。
    """
    dmg = Path(dmg_path).resolve()
    app = Path(app_path).resolve() if app_path is not None else freeze_app_path()
    if app is None or not app.is_dir():
        raise UpdateError("当前不是可替换的 .app 运行环境")
    if not dmg.is_file():
        raise UpdateError("找不到已下载的 DMG 安装包")

    pid = int(wait_pid if wait_pid is not None else os.getpid())
    work = Path(tempfile.mkdtemp(prefix="mathprinter-update-"))
    log_path = work / "install.log"
    script_path = work / "install.sh"

    script = f"""#!/bin/sh
set -u
LOG={shlex.quote(str(log_path))}
exec >>"$LOG" 2>&1
echo "[$(date)] MathPrinter update start"

notify_failure() {{
  echo "$1"
  /usr/bin/osascript -e 'display dialog "MathPrinter 自动更新失败。请从 GitHub Releases 手动下载安装包。" buttons {{"好"}} default button 1 with icon caution' >/dev/null 2>&1 || true
  exit 1
}}

i=0
while kill -0 {pid} 2>/dev/null; do
  i=$((i + 1))
  if [ "$i" -gt 240 ]; then
    notify_failure "timed out waiting for MathPrinter to exit"
  fi
  sleep 0.5
done
sleep 0.3

MNT=$(mktemp -d "${{TMPDIR:-/tmp}}/mathprinter-mnt.XXXXXX") || notify_failure "cannot create mount point"
cleanup() {{
  hdiutil detach "$MNT" -quiet >/dev/null 2>&1 || true
  rmdir "$MNT" >/dev/null 2>&1 || true
}}
trap cleanup EXIT

hdiutil attach -nobrowse -readonly -mountpoint "$MNT" {shlex.quote(str(dmg))} || notify_failure "cannot mount DMG"
SRC="$MNT/MathPrinter.app"
if [ ! -d "$SRC" ]; then
  notify_failure "missing MathPrinter.app in DMG"
fi

APP={shlex.quote(str(app))}
OLD="$APP.old"
if [ ! -d "$APP" ] && [ -d "$OLD" ]; then
  mv "$OLD" "$APP" || notify_failure "cannot restore the previous app"
fi
rm -rf "$OLD"
mv "$APP" "$OLD" || notify_failure "cannot move the old app"
if ! ditto "$SRC" "$APP"; then
  echo "copy failed, rolling back"
  rm -rf "$APP"
  mv "$OLD" "$APP"
  notify_failure "cannot copy the new app"
fi
rm -rf "$OLD"
echo "installed, launching"
open "$APP"
"""
    script_path.write_text(script, encoding="utf-8")
    script_path.chmod(0o755)

    try:
        subprocess.Popen(
            ["/bin/sh", str(script_path)],
            cwd="/",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
    except OSError as exc:
        raise UpdateError(f"无法启动安装程序：{exc}") from exc
    return log_path


def open_path(path: Path) -> None:
    """用 Finder 打开文件或目录。"""
    if sys.platform != "darwin":
        raise UpdateError("当前系统不支持自动打开 DMG")
    try:
        subprocess.Popen(
            ["open", str(path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
    except OSError as exc:
        raise UpdateError(f"无法打开安装包：{exc}") from exc


# ---------------------------------------------------------------------------
# 设置
# ---------------------------------------------------------------------------


def settings_path() -> Path:
    return Path.home() / "Library" / "Application Support" / "MathPrinter" / "settings.json"


def load_settings(path: Path | None = None) -> dict[str, Any]:
    target = Path(path) if path is not None else settings_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(data: Mapping[str, Any], path: Path | None = None) -> None:
    target = Path(path) if path is not None else settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    text = json.dumps(dict(data), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, target)


def update_settings(path: Path | None = None, **changes: Any) -> dict[str, Any]:
    data = load_settings(path)
    data.update(changes)
    save_settings(data, path)
    return data


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def auto_check_enabled() -> bool:
    """自动检查只在打包后的应用中运行，开发/测试环境保持离线。"""
    if os.environ.get("MATHPINTER_DISABLE_UPDATE_CHECK") == "1":
        return False
    return bool(getattr(sys, "frozen", False))
