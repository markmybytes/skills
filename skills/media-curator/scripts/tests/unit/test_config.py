"""Tests for shared path normalization and config.json path values."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import media_curator.config as config
import media_curator.init as init_mod


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("\\\\192.168.5.6\\media", "//192.168.5.6/media"),
        ("\\192.168.5.6\\media", "//192.168.5.6/media"),
        ("\\\\192.168.5.6\\media\\", "//192.168.5.6/media"),
        ("//192.168.5.6/media", "//192.168.5.6/media"),
        ("/home/user/media/", "/home/user/media"),
        ("/home/user/media", "/home/user/media"),
        ("C:\\Users\\me\\media\\", "C:/Users/me/media"),
        ("電影/4K/", "電影/4K"),
        ("", ""),
    ],
)
def test_normalize_path_cases(raw: str, expected: str) -> None:
    assert config.normalize_path(raw) == expected


def test_normalize_path_posix_normal_path_is_noop() -> None:
    assert config.normalize_path("/srv/media/Movies") == "/srv/media/Movies"


def test_default_config_driver_path_root_keeps_leading_slashes() -> None:
    assert config.normalize_path("C:\\") == "C:/"
    assert config.normalize_path("/") == "/"


def test_config_load_normalizes_path_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "config.json"
    file.write_text(
        json.dumps(
            {
                "runtime_root": "\\\\192.168.5.6\\media\\",
                "qbit_mount": "\\192.168.5.6\\downloads\\",
                "custom": "keep",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config, "config_path", lambda: file)
    data = config.load_config()
    assert data == {
        "runtime_root": "//192.168.5.6/media",
        "qbit_mount": "//192.168.5.6/downloads",
        "custom": "keep",
    }
    assert config.runtime_root_from(None) == ("//192.168.5.6/media", "config")


def test_runtime_root_from_flag_normalizes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "config_path", lambda: tmp_path / "absent.json")
    assert config.runtime_root_from(Path("\\192.168.5.6\\media")) == (
        "//192.168.5.6/media",
        "flag",
    )


def test_compose_share_path_normalizes_unc_relative() -> None:
    composed = init_mod.compose_share_path("\\\\192.168.5.6\\media\\", "TV\\Movies\\")
    assert config.normalize_path(composed) == "//192.168.5.6/media/TV/Movies"
    assert config.normalize_path(init_mod.compose_share_path("//192.168.5.6/media", "TV")) == (
        "//192.168.5.6/media/TV"
    )
