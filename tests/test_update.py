"""更新检查、下载校验与设置持久化测试（全部离线）。"""

import hashlib
import json
import shutil
import sys

import pytest

from mathprinter import update


def _release_payload(**overrides):
    body = overrides.pop(
        "body",
        "SHA-256: `c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85`",
    )
    assets = overrides.pop(
        "assets",
        [
            {
                "name": "MathPrinter-1.4.0.dmg",
                "browser_download_url": "https://example.com/old.dmg",
                "size": 10,
                "digest": "sha256:" + "a" * 64,
            },
            {
                "name": "MathPrinter-1.5.0.dmg",
                "browser_download_url": "https://example.com/new.dmg",
                "size": 20,
                "digest": "sha256:" + "b" * 64,
            },
        ],
    )
    payload = {
        "tag_name": "v1.5.0",
        "name": "MathPrinter v1.5.0",
        "html_url": "https://github.com/duozi2015/mathprinter/releases/tag/v1.5.0",
        "body": body,
        "published_at": "2026-12-11T00:00:00Z",
        "assets": assets,
    }
    payload.update(overrides)
    return payload


def test_version_parsing_and_comparison():
    assert update.parse_version("v1.5.0") == (1, 5, 0)
    assert update.parse_version("1.5") == (1, 5)
    assert update.is_newer("v1.5.0", "1.4.9")
    assert update.is_newer("1.10.0", "1.9.9")
    assert not update.is_newer("1.4.0", "v1.4.0")
    assert not update.is_newer("1.4.0", "1.5.0")
    assert not update.is_newer("1.5", "1.5.0")
    assert update.is_newer("1.5.1", "1.5")

    with pytest.raises(update.UpdateError):
        update.normalize_version("latest")


def test_parse_release_selects_matching_dmg_and_digest():
    release = update.parse_release(_release_payload())

    assert release.version == "1.5.0"
    assert release.tag == "v1.5.0"
    assert release.dmg_name == "MathPrinter-1.5.0.dmg"
    assert release.dmg_url == "https://example.com/new.dmg"
    assert release.sha256 == "b" * 64
    assert release.size == 20


def test_parse_release_can_read_sha_from_notes():
    payload = _release_payload(
        assets=[
            {
                "name": "MathPrinter-1.5.0.dmg",
                "browser_download_url": "https://example.com/new.dmg",
                "size": 20,
            }
        ]
    )
    release = update.parse_release(payload)
    assert release.sha256 == "c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85"


def test_parse_release_requires_dmg():
    with pytest.raises(update.UpdateError, match="缺少 DMG"):
        update.parse_release(_release_payload(assets=[]))


def test_sha256_from_text_ignores_unrelated_hex():
    text = "notes\nSHA-256: c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85\n"
    assert update.sha256_from_text(text) == (
        "c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85"
    )
    assert update.sha256_from_text("deadbeef") is None


def test_fetch_latest_release_uses_json_payload():
    payload = _release_payload()
    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size=-1):
            return json.dumps(payload).encode("utf-8")

    def fake_open(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["ua"] = request.get_header("User-agent")
        return FakeResponse()

    release = update.fetch_latest_release(opener=fake_open, timeout=3)
    assert release.version == "1.5.0"
    assert seen["url"].endswith("/releases/latest")
    assert seen["timeout"] == 3
    assert seen["ua"].startswith("MathPrinter-Updater/")


def test_download_update_verifies_and_reuses_file(tmp_path):
    source = tmp_path / "MathPrinter-1.5.0.dmg"
    content = b"MathPrinter DMG test payload" * 100
    source.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    release = update.ReleaseInfo(
        version="1.5.0",
        tag="v1.5.0",
        title="MathPrinter v1.5.0",
        page_url="https://example.com",
        notes="",
        dmg_url=source.as_uri(),
        dmg_name="MathPrinter-1.5.0.dmg",
        sha256=digest,
        size=len(content),
    )
    progress = []

    destination = update.download_update(
        release,
        dest_dir=tmp_path / "out",
        progress=lambda done, total: progress.append((done, total)),
    )

    assert destination.read_bytes() == content
    assert update.sha256_file(destination) == digest
    assert progress
    assert progress[-1][0] == len(content)

    # 已存在且哈希正确时直接复用，不再写 .part
    again = update.download_update(release, dest_dir=tmp_path / "out")
    assert again == destination
    assert not list((tmp_path / "out").glob("*.part"))


def test_download_update_rejects_bad_hash(tmp_path):
    source = tmp_path / "MathPrinter-1.5.0.dmg"
    source.write_bytes(b"tampered")
    release = update.ReleaseInfo(
        version="1.5.0",
        tag="v1.5.0",
        title="",
        page_url="",
        notes="",
        dmg_url=source.as_uri(),
        dmg_name="MathPrinter-1.5.0.dmg",
        sha256="0" * 64,
    )

    with pytest.raises(update.UpdateError, match="SHA-256"):
        update.download_update(release, dest_dir=tmp_path / "out")
    assert not (tmp_path / "out" / "MathPrinter-1.5.0.dmg").exists()
    assert not list((tmp_path / "out").glob("*.part"))


def test_download_update_requires_sha(tmp_path):
    release = update.ReleaseInfo(
        version="1.5.0",
        tag="v1.5.0",
        title="",
        page_url="",
        notes="",
        dmg_url="https://example.com/new.dmg",
        dmg_name="MathPrinter-1.5.0.dmg",
        sha256=None,
    )
    with pytest.raises(update.UpdateError, match="SHA-256"):
        update.download_update(release, dest_dir=tmp_path)


def test_install_helper_waits_and_can_roll_back(tmp_path, monkeypatch):
    app = tmp_path / "MathPrinter.app"
    app.mkdir()
    dmg = tmp_path / "MathPrinter-1.5.0.dmg"
    dmg.write_bytes(b"dmg")
    calls = []

    class FakePopen:
        def __init__(self, args, **kwargs):
            calls.append((args, kwargs))

    monkeypatch.setattr(update.subprocess, "Popen", FakePopen)
    log = update.launch_install_helper(dmg, app, wait_pid=4321)
    try:
        script = (log.parent / "install.sh").read_text(encoding="utf-8")
        assert "kill -0 4321" in script
        assert "ditto" in script
        assert "rolling back" in script
        assert "open \"$APP\"" in script
        assert calls and calls[0][0][0] == "/bin/sh"
        assert calls[0][1]["start_new_session"] is True
    finally:
        shutil.rmtree(log.parent, ignore_errors=True)


def test_settings_round_trip_and_corruption(tmp_path):
    path = tmp_path / "settings.json"
    update.save_settings({"skipped_version": "1.4.0"}, path)
    assert update.load_settings(path) == {"skipped_version": "1.4.0"}

    merged = update.update_settings(path, last_check="2026-12-11T00:00:00+00:00")
    assert merged["skipped_version"] == "1.4.0"
    assert merged["last_check"].startswith("2026-12-11")

    path.write_text("not json", encoding="utf-8")
    assert update.load_settings(path) == {}


def test_auto_install_requires_writable_app_bundle(tmp_path, monkeypatch):
    app = tmp_path / "MathPrinter.app"
    app.mkdir()
    assert update.can_auto_install(app)

    translocated = tmp_path / "AppTranslocation" / "ABC" / "MathPrinter.app"
    translocated.mkdir(parents=True)
    assert not update.can_auto_install(translocated)

    monkeypatch.setattr(update.os, "access", lambda *args, **kwargs: False)
    assert not update.can_auto_install(app)
    assert not update.can_auto_install(tmp_path / "Missing.app")


def test_auto_check_gate(monkeypatch):
    monkeypatch.delenv("MATHPINTER_DISABLE_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert not update.auto_check_enabled()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert update.auto_check_enabled()

    monkeypatch.setenv("MATHPINTER_DISABLE_UPDATE_CHECK", "1")
    assert not update.auto_check_enabled()
