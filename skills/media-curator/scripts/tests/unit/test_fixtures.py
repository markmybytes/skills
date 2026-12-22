"""Structural and smoke tests for the synthetic fixture trees (status.md Part 2)."""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from media_curator import cli
from media_curator.core.media import is_subtitle, is_video
from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.features.organize.movie import organize_movie
from media_curator.features.split import load_split_plan, split_staging
from media_curator.mapping import from_dict

FIXTURES_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"


@dataclass(frozen=True)
class FixtureSpec:
    fixture_id: str
    top_level_videos: int
    total_videos: int
    subtitles: int
    required_files: tuple[str, ...]
    required_dirs: tuple[str, ...] = ()
    token_counts: tuple[tuple[str, int], ...] = ()


FIXTURE_SPECS: tuple[FixtureSpec, ...] = (
    FixtureSpec(
        fixture_id="FX-01",
        top_level_videos=13,
        total_videos=25,
        subtitles=0,
        required_files=(
            "[Kagerou-Works] Yoiyami Tentei Yakumo - 01 (BD 1920x1080 x265-10Bit FLAC_QAAC).mkv",
            "[Kagerou-Works] Yoiyami Tantei Yakumo - 03 (BD 1920x1080 x265-10Bit Flac).mkv",
            "[Kagerou-Works] Yoiyami Tantei Yakumo - 12 END "
            "(BD 1920x1080 x265-10Bit FLAC_QAAC).mkv",
            "[Kagerou-Works] Yoiyami Tantei Yakumo OVA - Akatsuki no Kai "
            "(BD 1920x1080 x265-10Bit FLAC_QAAC).mkv",
            "EXTRA/[Kagerou-Works] Yoiyami Tantei Yakumo [SP01] NCOP - 01 "
            "(BD 1920x1080 x265-10Bit Flac).mkv",
            "EXTRA/[Kagerou-Works] Yoiyami Tantei Yakumo [SP00] Menu - 09 "
            "(BD 1920x1080 x265-10Bit Flac).mkv",
            "ScreenShot/01. BD.png",
            "ScreenShot/12. MKV.png",
            "[Kagerou-Works] Yoiyami Tantei Yakumo - TV + OVA.md5",
        ),
        required_dirs=("EXTRA", "ScreenShot"),
        token_counts=(
            ("Tentei", 1),
            ("[SP01]", 1),
            ("[SP02]", 1),
            ("[SP00]", 10),
            ("FLAC_QAAC", 8),
            ("Flac", 16),
            (".png", 12),
            (".md5", 1),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-02",
        top_level_videos=24,
        total_videos=49,
        subtitles=48,
        required_files=(
            "[5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].mkv",
            "[5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].scjp.ass",
            "[5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].tcjp.ass",
            "[5³XWG-Raws][Shoumetsu Sensorium S2][05][1080P][BDRip][HEVC-10bit][FLACx2].mkv",
            "羊的呢喃/[5³XWG-Raws][Merumo no Yumegoto S2][12][1080P][BDRip][HEVC-10bit][FLAC].mkv",
            "NCOP&NCED/[5³XWG-Raws][Shoumetsu Sensorium S2][NCOP2][1080P][BDRip]"
            "[HEVC-10bit][FLAC].mkv",
            "PV/[PV][05].mkv",
            "menu/[menu][04].mkv",
            "Fonts/Fonts.7z",
            "Scans/07.jpg",
        ),
        required_dirs=("羊的呢喃", "NCOP&NCED", "PV", "menu", "Fonts", "Scans"),
        token_counts=(
            (".scjp.ass", 24),
            (".tcjp.ass", 24),
            ("[FLACx2]", 9),
            ("[menu]", 4),
            ("[PV]", 5),
            (".jpg", 7),
            ("Fonts.7z", 1),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-03",
        top_level_videos=0,
        total_videos=127,
        subtitles=0,
        required_files=(
            "[TA&KME] Ama no Jacaranda [Ma10p_1080p]/[TA&KME] Ama no Jacaranda "
            "[01][Ma10p_1080p][x265_flac].mkv",
            "[TA&KME] Ama no Jacaranda [Ma10p_1080p]/[TA&KME] Ama no Jacaranda "
            "[25][Ma10p_1080p][x265_flac].mkv",
            "[TA&KME] Ama no Jacaranda [Ma10p_1080p]/SPs/[TA&KME] Ama no Jacaranda "
            "[Chaya Gekijou 09][Ma10p_1080p][x265_flac].mkv",
            "[KME] Ama no Jacaranda Season 2 [Ma10p_1080p]/[KME] Ama no Jacaranda "
            "[25.9][Ma10p_1080p][x265_flac].mkv",
            "[KME] Ama no Jacaranda Season 2 [Ma10p_1080p]/[KME] Ama no Jacaranda "
            "[37][Ma10p_1080p][x265_flac].mkv",
            "[TA&KME] Ama no Jacaranda Season 3 [Ma10p_1080p]/[TA&KME] Ama no Jacaranda "
            "[38.5][Ma10p_1080p][x265_flac].mkv",
            "[TA&KME] Ama no Jacaranda Season 3 [Ma10p_1080p]/SPs/[TA&KME] Ama no Jacaranda "
            "Season 3 [Chaya Gekijou 07][Ma10p_1080p][x265_flac].mkv",
            "[NRZ&TA&KME] Ama no Jacaranda OADs [Ma10p_1080p]/[NRZ&TA&KME] Ama no Jacaranda "
            "[OAD04(1.5A)][Ma10p_1080p][x265_flac].mkv",
            "[NRZ&TA&KME] Ama no Jacaranda OADs [Ma10p_1080p]/[NRZ&TA&KME] Ama no Jacaranda "
            "[OAD08(？？？)][Ma10p_1080p][x265_flac].mkv",
            "[NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]/[NRZ&KME] "
            "Ama no Jacaranda [60][Ma10p_1080p][x265_flac].mkv",
            "[NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]/[NRZ&KME] "
            "Ama no Jacaranda [89-91(Kanketsu-hen Zenpen)][Ma10p_1080p][x265_flac].mkv",
            "[NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]/[NRZ&KME] "
            "Ama no Jacaranda [92-95(Kanketsu-hen Kouhen)][Ma10p_1080p][x265_flac].mkv",
            "[TA&KME] Jacaranda Movie - Hoshi no Hashi [Ma10p_1080p]/[TA&KME] "
            "Jacaranda Movie - Hoshi no Hashi [Ma10p_1080p][x265_flac].mkv",
        ),
        required_dirs=(
            "[TA&KME] Ama no Jacaranda [Ma10p_1080p]",
            "[KME] Ama no Jacaranda Season 2 [Ma10p_1080p]",
            "[TA&KME] Ama no Jacaranda Season 3 [Ma10p_1080p]",
            "[NRZ&TA&KME] Ama no Jacaranda OADs [Ma10p_1080p]",
            "[NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]",
            "[TA&KME] Jacaranda Movie - Hoshi no Hashi [Ma10p_1080p]",
        ),
        token_counts=(
            ("[25.9]", 1),
            ("[38.5]", 1),
            ("[OAD", 8),
            ("[Chaya Gekijou", 16),
            ("Kanketsu-hen", 2),
            ("[3DCG Making]", 1),
            ("[Staff Talk]", 1),
            ("[NRZ&KME]", 36),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-04",
        top_level_videos=0,
        total_videos=96,
        subtitles=0,
        required_files=(
            "Kuroneko Archive - Neko no Shou [Ma10p_1080p]/[Shizuku&NekoHouse] "
            "Kuroneko Archive - Neko no Shou [01][Ma10p_1080p][x265_flac].mkv",
            "Kuroneko Archive - Neko no Shou [Ma10p_1080p]/SPs/[EP03-04(On Air Ver.)].mkv",
            "Kuroneko Archive - Mori no Shou [Ma10p_1080p]/SPs/Transformation Sence 01.mkv",
            "Kuroneko Archive - Inu no Shou [Ma10p_1080p]/[Shizuku&NekoHouse] "
            "Kuroneko Archive - Inu no Shou [00][Ma10p_1080p][x265_flac].mkv",
            "Kuroneko Archive - Shinka no Shou [Ma10p_1080p]/SPs/[Shizuku&NekoHouse] "
            "Kuroneko Archive - Nyakatto [12][Ma10p_1080p][x265_flac].mkv",
            "Kuroneko Archive - Movie [Ma10p_1080p]/SPs/[Shizuku&NekoHouse] "
            "Kuroneko Archive - Movie [Nekobu03][Ma10p_1080p][x265_flac].mkv",
        ),
        required_dirs=(
            "Kuroneko Archive - Neko no Shou [Ma10p_1080p]",
            "Kuroneko Archive - Mori no Shou [Ma10p_1080p]",
            "Kuroneko Archive - Inu no Shou [Ma10p_1080p]",
            "Kuroneko Archive - Shinka no Shou [Ma10p_1080p]",
            "Kuroneko Archive - Movie [Ma10p_1080p]",
        ),
        token_counts=(
            ("Transformation Sence", 3),
            ("Nyakatto", 12),
            ("Nekobu", 3),
            ("Announcement", 12),
            ("Blu-ray CM", 1),
            ("Game CM", 3),
            ("Web Preview", 1),
            ("[00]", 1),
            (".png", 3),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-05",
        top_level_videos=0,
        total_videos=10,
        subtitles=0,
        required_files=(
            "[yukiware] Frontier Melon Pan [Ma10p_1080p]/[yukiware] Frontier Melon Pan "
            "[Ma10p_1080p][x265_flac].mkv",
            "[yukiware] Frontier Melon Pan [Ma10p_2160p]/[yukiware] Frontier Melon Pan "
            "[Ma10p_2160p_DoVi_P8.1][x265_flac].mkv",
            "[yukiware] Frontier Melon Pan [Ma10p_2160p]/[yukiware] Frontier Melon Pan "
            "[Ma10p_2160p_SDR][x265_flac].mkv",
            "[yukiware] Frontier Melon Pan [Ma10p_2160p]/SPs/[yukiware] Frontier Melon Pan "
            "[Menu03][Ma10p_2160p_DoVi_P8.1][x265_flac].mkv",
            "[yukiware] Frontier Melon Pan [Ma10p_1080p]/CDs/03.flac",
            "[yukiware] Frontier Melon Pan [Ma10p_1080p]/Scans/04.jpg",
        ),
        token_counts=(
            ("DoVi_P8.1", 4),
            ("Ma10p_2160p_SDR", 1),
            (".flac", 3),
            (".jpg", 4),
            (".mkv", 10),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-06",
        top_level_videos=6,
        total_videos=6,
        subtitles=0,
        required_files=(
            "[Aozora] Denji-hime [TV x264 1920x1080 AAC Sub(GB,BIG5,EN)].mkv",
            "[Aozora] Denji-hime [DVD x264 680x480 AC3(JP,EN) Sub(GB,BIG5,JP,EN)].mkv",
            "[Aozora] Garasu no Ame [BD x264 1920x1080 DTS(5.1ch) Sub(BIG5,GB,JP)].mkv",
            "[Aozora] Neko to Denki [DVD 640×480 DivX AC3 Sub(GB,BIG5,EN)].mkv",
            "[Aozora] Shuuden Aura [BD x264 1920x1080 DTS(5.1ch,JP,EN) Sub(BIG5,GB,EN,JP)].mkv",
            "[Aozora] Tokei-jaya no Shoujo [BD x264 1920x1080 AC3(5. 1ch) Sub(BIG5,GB,en,jp)].mkv",
        ),
        token_counts=(
            ("Denji-hime", 2),
            ("Sub(", 6),
            ("5. 1ch", 1),
            ("640×480", 1),
            ("en,jp", 1),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-07",
        top_level_videos=1,
        total_videos=1,
        subtitles=1,
        required_files=(
            "[HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].mkv",
            "[HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].ass",
        ),
        token_counts=((".mkv", 1), (".ass", 1)),
    ),
    FixtureSpec(
        fixture_id="FX-08",
        top_level_videos=1,
        total_videos=1,
        subtitles=0,
        required_files=(
            "[Pudding&InuHouse] Mochiduki Relay - 11 [WebRip 1080p HEVC-10bit AAC ASS].mkv",
        ),
        token_counts=((".mkv", 1),),
    ),
    FixtureSpec(
        fixture_id="FX-09",
        top_level_videos=0,
        total_videos=58,
        subtitles=0,
        required_files=(
            "DISC1/BDMV/STREAM/00000.m2ts",
            "DISC1/BDMV/STREAM/00033.m2ts",
            "DISC1/BDMV/PLAYLIST/00000.mpls",
            "DISC1/BDMV/CLIPINF/00000.clpi",
            "DISC1/BDMV/index.bdmv",
            "DISC1/BDMV/MovieObject.bdmv",
            "DISC1/BDMV/BACKUP/index.bdmv",
            "DISC1/CERTIFICATE/id.bdmv",
            "DISC2/BDMV/STREAM/00000.m2ts",
            "DISC3/BDMV/STREAM/00001.m2ts",
            "DISC4/BDMV/STREAM/00000.m2ts",
            "DISC5/BDMV/STREAM/00005.m2ts",
        ),
        required_dirs=("DISC1", "DISC2", "DISC3", "DISC4", "DISC5"),
        token_counts=(
            (".m2ts", 58),
            (".mpls", 15),
            (".clpi", 15),
            ("MovieObject.bdmv", 10),
            ("index.bdmv", 10),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-10",
        top_level_videos=13,
        total_videos=13,
        subtitles=0,
        required_files=(
            "Tsukiyo no Marionette 2018 S01E01-[1080p][BDRIP][x265.AAC].mkv",
            "Tsukiyo no Marionette 2018 S01E13-[1080p][BDRIP][x265.AAC].mkv",
        ),
        token_counts=(("S01E", 13), (".mkv", 13)),
    ),
    FixtureSpec(
        fixture_id="FX-11",
        top_level_videos=14,
        total_videos=32,
        subtitles=0,
        required_files=(
            "[Aozora] Gensou Nekosai [01][Ma10p_1080p][x265_flac_aac].mkv",
            "[Aozora] Gensou Nekosai [10][Ma10p_1080p][x265_flac_aac].mkv",
            "[Aozora] Gensou Nekosai [EX Stage 01][Ma10p_1080p][x265_flac].mkv",
            "[Aozora] Gensou Nekosai [Neko／Prototype][Ma10p_1080p][x265_flac].mkv",
            "[Aozora] Gensou Nekosai [Festival Stage][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [CM01][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [CM08][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [NCOP][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [PV03][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [SP01][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [SP02][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Aozora] Gensou Nekosai [SP03][Ma10p_1080p][x265_flac].mkv",
            "CDs/03.flac",
            "CDs/Scans/03.jpg",
            "readme.txt",
        ),
        token_counts=(
            ("[SP0", 3),
            ("[CM", 8),
            ("[Menu", 2),
            ("[NCOP]", 1),
            ("[NCED]", 1),
            ("[PV", 3),
            ("[EX Stage", 2),
            ("[Festival Stage]", 1),
            ("Neko／Prototype", 1),
            (".flac", 3),
            (".jpg", 3),
            ("readme.txt", 1),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-12",
        top_level_videos=12,
        total_videos=18,
        subtitles=0,
        required_files=(
            "[Kagerou-Works] Kagami no Sekai [01][Ma10p_1080p][x265_flac].mkv",
            "[Kagerou-Works] Kagami no Sekai [12][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [SP01-1][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [SP01-2][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [SP02][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [Menu01][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [NCOP][Ma10p_1080p][x265_flac].mkv",
            "SPs/[Kagerou-Works] Kagami no Sekai [PV01-02][Ma10p_1080p][x265_flac].mkv",
            "CDs/01.flac",
            "Scans/01.jpg",
        ),
        required_dirs=("SPs", "CDs", "Scans"),
        token_counts=(
            ("[SP01-1]", 1),
            ("[SP01-2]", 1),
            ("[SP02]", 1),
            ("[Menu01]", 1),
            ("[NCOP]", 1),
            ("[PV01-02]", 1),
            (".mkv", 18),
            (".flac", 2),
            (".jpg", 2),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-13",
        top_level_videos=4,
        total_videos=4,
        subtitles=0,
        required_files=(
            "Meitantei Kagami S01E1284 [1080p][CR WEB-DL][AAC].mkv",
            "Meitantei Kagami S01E1285 [1080p][CR WEB-DL][AAC].mkv",
            "Meitantei Kagami S01E1286 [1080p][CR WEB-DL][AAC].mkv",
            "Meitantei Kagami S01E1287 [1080p][CR WEB-DL][AAC].mkv",
        ),
        token_counts=(
            ("S01E1284", 1),
            ("S01E1285", 1),
            ("S01E1286", 1),
            ("S01E1287", 1),
            ("S01E", 4),
            (".mkv", 4),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-14",
        top_level_videos=12,
        total_videos=12,
        subtitles=0,
        required_files=(
            "[Yuki-Raws] Kagami no Tabi 第01話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
            "[Yuki-Raws] Kagami no Tabi 第 05 話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
            "[Yuki-Raws] Kagami no Tabi 第10話(BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
            "[Yuki-Raws] Kagami no Tabi 第12話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
        ),
        token_counts=(
            ("第 05 話", 1),
            ("第10話(", 1),
            ("第", 12),
            ("話", 12),
            ("HEVC-YUV420P10", 12),
            (".mkv", 12),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-15",
        top_level_videos=13,
        total_videos=13,
        subtitles=0,
        required_files=(
            "[Kagamisub]_Kagami_no_Yuki_Ep01_[720p]_(A1B2C3D4).mkv",
            "[Kagamisub]_Kagami_no_Yuki_Ep05_[720p]_(F6A7B8C9).mkv",
            "[Kagamisub]_Kagami_no_Yuki_Ep05v2_[720p]_(E5F6A7B8).mkv",
            "[Kagamisub]_Kagami_no_Yuki_Ep12_[720p]_(708192A3).mkv",
        ),
        token_counts=(
            ("Ep05v2", 1),
            ("_Ep05_", 1),
            ("_Ep01_", 1),
            ("_Ep12_", 1),
            ("[720p]", 13),
            ("[Kagamisub]", 13),
            (".mkv", 13),
        ),
    ),
    FixtureSpec(
        fixture_id="FX-16",
        top_level_videos=0,
        total_videos=15,
        subtitles=0,
        required_files=(
            "Kagami Rider Zi-Ou Complementation Project/"
            "Kagami Rider Zi-Ou Complementation Project E01 [1080p].mkv",
            "Kagami Rider Zi-Ou Complementation Project/"
            "Kagami Rider Zi-Ou Complementation Project E12 [1080p].mkv",
            "Kagami Rider Zi-Ou Complementation Project/"
            "Kagami Rider Zi-Ou Complementation Project E01.5 'What's in the Box' [1080p].mkv",
            "Kagami Rider Zi-Ou Complementation Project/"
            "Kagami Rider Zi-Ou Complementation Project E02.5 'Rules of the Mirror' "
            "[1080p][v2].mkv",
            "Kagami Rider Zi-Ou Complementation Project/"
            "Kagami Rider Zi-Ou Complementation Project E03.5 [1080p].mkv",
        ),
        required_dirs=("Kagami Rider Zi-Ou Complementation Project",),
        token_counts=(
            ("E01.5", 1),
            ("E02.5", 1),
            ("E03.5", 1),
            (".5", 3),
            ("[v2]", 1),
            ("[1080p]", 15),
            (".mkv", 15),
        ),
    ),
)


def _fixture_files(fixture_id: str) -> list[Path]:
    root = FIXTURES_ROOT / fixture_id
    return sorted(path for path in root.rglob("*") if path.is_file())


def _copy_fixture(fixture_id: str, tmp_path: Path) -> Path:
    source = FIXTURES_ROOT / fixture_id
    target = tmp_path / fixture_id
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("README.md"))
    return target.resolve()


@pytest.mark.parametrize("spec", FIXTURE_SPECS, ids=lambda spec: spec.fixture_id)
def test_fixture_structure(spec: FixtureSpec) -> None:
    root = FIXTURES_ROOT / spec.fixture_id
    readme = root / "README.md"
    assert readme.is_file()
    assert len(readme.read_text(encoding="utf-8").splitlines()) == 3

    for relative in spec.required_dirs:
        assert (root / relative).is_dir(), relative
    for relative in spec.required_files:
        assert (root / relative).is_file(), relative

    files = _fixture_files(spec.fixture_id)
    content_files = [path for path in files if path != readme]
    assert all(path.stat().st_size == 0 for path in content_files)

    videos = [path for path in content_files if is_video(path)]
    assert len(videos) == spec.total_videos
    top_level = [path for path in videos if path.parent == root]
    assert len(top_level) == spec.top_level_videos
    subtitles = [path for path in content_files if is_subtitle(path)]
    assert len(subtitles) == spec.subtitles

    basenames = [path.name for path in content_files]
    for token, expected in spec.token_counts:
        assert sum(token in name for name in basenames) == expected, token


@pytest.mark.parametrize("spec", FIXTURE_SPECS, ids=lambda spec: spec.fixture_id)
def test_inventory_smoke(spec: FixtureSpec, capsys: pytest.CaptureFixture[str]) -> None:
    root = FIXTURES_ROOT / spec.fixture_id
    code = cli._run_inventory(argparse.Namespace(path=root))
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    entries = payload["files"]
    roles = {entry["path"]: entry["role"] for entry in entries}

    expected_videos = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and is_video(path)
    }
    expected_subtitles = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and is_subtitle(path)
    }
    assert {path for path, role in roles.items() if role == "video"} == expected_videos
    assert {path for path, role in roles.items() if role == "subtitle"} == expected_subtitles


def test_fx10_s01e01_dry_run(tmp_path: Path) -> None:
    source = _copy_fixture("FX-10", tmp_path)
    library = tmp_path / "library"
    names = sorted(path.name for path in source.glob("*.mkv"))
    assert len(names) == 13
    episodes = []
    for index, name in enumerate(names, start=1):
        assert f"S01E{index:02d}-" in name
        episodes.append({"file": name, "season": 1, "episode": index, "title": f"Episode {index}"})
    episode_map = from_dict(
        {
            "series": {"title": "Tsukiyo no Marionette", "year": 2018, "tmdb_id": 990010},
            "episodes": episodes,
        }
    )

    result = organize_mapped_series(source, library, episode_map, dry_run=True)

    season_dir = library / "Tsukiyo no Marionette (2018) [tmdbid-990010]" / "Season 01"
    assert result.errors == []
    assert result.nfos.errors == []
    assert result.extras == []
    assert result.subtitles.placed == []
    assert result.files_placed == [(source / name, season_dir / name) for name in names]
    assert result.nfos.created == [season_dir / Path(name).with_suffix(".nfo") for name in names]
    assert result.nfos.updated == []
    assert result.nfos.skipped == []
    assert not library.exists()


FX06_PLAN_ITEMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Denji-hime",
        (
            "[Aozora] Denji-hime [TV x264 1920x1080 AAC Sub(GB,BIG5,EN)].mkv",
            "[Aozora] Denji-hime [DVD x264 680x480 AC3(JP,EN) Sub(GB,BIG5,JP,EN)].mkv",
        ),
    ),
    (
        "Garasu no Ame",
        ("[Aozora] Garasu no Ame [BD x264 1920x1080 DTS(5.1ch) Sub(BIG5,GB,JP)].mkv",),
    ),
    (
        "Neko to Denki",
        ("[Aozora] Neko to Denki [DVD 640×480 DivX AC3 Sub(GB,BIG5,EN)].mkv",),
    ),
    (
        "Shuuden Aura",
        ("[Aozora] Shuuden Aura [BD x264 1920x1080 DTS(5.1ch,JP,EN) Sub(BIG5,GB,EN,JP)].mkv",),
    ),
    (
        "Tokei-jaya no Shoujo",
        ("[Aozora] Tokei-jaya no Shoujo [BD x264 1920x1080 AC3(5. 1ch) Sub(BIG5,GB,en,jp)].mkv",),
    ),
)


def test_fx06_split_dry_run(tmp_path: Path) -> None:
    source = _copy_fixture("FX-06", tmp_path)
    plan_path = tmp_path / "split-plan.json"
    plan_payload = {
        "items": [{"name": name, "files": list(files)} for name, files in FX06_PLAN_ITEMS]
    }
    plan_path.write_text(json.dumps(plan_payload, ensure_ascii=False), encoding="utf-8")
    plan = load_split_plan(plan_path)
    for _name, files in FX06_PLAN_ITEMS:
        for relative in files:
            assert (source / relative).is_file(), relative

    result = split_staging(source, plan, dry_run=True)

    assert result.errors == []
    assert result.planned == 6
    assert [item.name for item in result.items] == [name for name, _files in FX06_PLAN_ITEMS]
    for item, (name, files) in zip(result.items, FX06_PLAN_ITEMS, strict=True):
        item_dir = source / "_items" / name
        assert item.destination == item_dir
        assert item.files_moved == [item_dir / relative for relative in files]
        assert item.files_skipped == []
    for _name, files in FX06_PLAN_ITEMS:
        for relative in files:
            assert (source / relative).is_file(), relative
    assert not (source / "_items").exists()


def test_fx05_blocks_multi_version(tmp_path: Path) -> None:
    source = _copy_fixture("FX-05", tmp_path)
    library = tmp_path / "library"

    result = organize_movie(source, library, "Frontier Melon Pan", dry_run=True)

    assert len(result.errors) == 1
    assert result.errors[0].startswith("Multiple videos found and no main video was designated:")
    assert result.files_placed == []
    assert result.extras == []
    assert result.movie_root is None
    assert not library.exists()


FX14_EPISODE_FILES: tuple[str, ...] = (
    "[Yuki-Raws] Kagami no Tabi 第01話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第02話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第03話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第04話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第 05 話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第06話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第07話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第08話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第09話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第10話(BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第11話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
    "[Yuki-Raws] Kagami no Tabi 第12話 (BD 1920x1080 HEVC-YUV420P10 FLAC).mkv",
)


def test_fx13_inventory_lists_absolute_scene_episodes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = FIXTURES_ROOT / "FX-13"
    code = cli._run_inventory(argparse.Namespace(path=root))
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    video_names = sorted(entry["path"] for entry in payload["files"] if entry["role"] == "video")
    assert video_names == [
        f"Meitantei Kagami S01E{number} [1080p][CR WEB-DL][AAC].mkv" for number in range(1284, 1288)
    ]
    assert all("S01E" in name for name in video_names)


def test_fx14_cjk_mapping_dry_run(tmp_path: Path) -> None:
    source = _copy_fixture("FX-14", tmp_path)
    for name in FX14_EPISODE_FILES:
        assert (source / name).is_file(), name
    library = tmp_path / "library"
    episodes = [
        {
            "file": name,
            "season": 1,
            "episode": index,
            "title": f"Episode {index}",
        }
        for index, name in enumerate(FX14_EPISODE_FILES, start=1)
    ]
    episode_map = from_dict(
        {
            "series": {"title": "Kagami no Tabi", "year": 2024, "tmdb_id": 990014},
            "episodes": episodes,
        }
    )

    result = organize_mapped_series(source, library, episode_map, dry_run=True)

    season_dir = library / "Kagami no Tabi (2024) [tmdbid-990014]" / "Season 01"
    assert result.errors == []
    assert result.nfos.errors == []
    assert result.extras == []
    assert result.subtitles.placed == []
    assert result.files_placed == [
        (source / name, season_dir / name) for name in FX14_EPISODE_FILES
    ]
    assert result.nfos.created == [
        season_dir / Path(name).with_suffix(".nfo") for name in FX14_EPISODE_FILES
    ]
    assert result.nfos.updated == []
    assert result.nfos.skipped == []
    assert not library.exists()
