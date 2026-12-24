"""Static hygiene checks: no leaked emails, home paths, cache/raw files, or external page/fetch URLs."""
from __future__ import annotations

import re
import struct
import subprocess
import zlib
from pathlib import Path

from nbc import page

ROOT = Path(__file__).resolve().parents[1]

# Benign public/repo addresses (not personal emails)
ALLOWED_EMAILS = {"noreply@anthropic.com", "opendata@mtahq.org"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME_PATH_RE = re.compile(r"(?:[A-Za-z]:\\Users\\|(?<![A-Za-z0-9.:/])/(?:Users|home)/[A-Za-z0-9._-]+)")


def _tracked_files() -> list[str]:
    out = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                                  cwd=ROOT, text=True, encoding="utf-8")
    return [line.strip() for line in out.splitlines() if line.strip()]


def test_no_tracked_cache_or_raw_files():
    tracked = _tracked_files()
    bad = [f for f in tracked if f.startswith("cache/") or f.startswith("data/raw/")]
    assert bad == [], f"tracked cache or raw files found: {bad}"


def test_no_personal_emails_or_local_home_paths():
    tracked = _tracked_files()
    text_exts = (".py", ".md", ".toml", ".html", ".json", ".csv", ".txt", ".yml", ".yaml")
    leaks = []
    for rel in tracked:
        if not rel.endswith(text_exts):
            continue
        p = ROOT / rel
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if HOME_PATH_RE.search(txt):
            leaks.append(f"{rel}: local home path")
        emails = {e.lower() for e in EMAIL_RE.findall(txt)} - ALLOWED_EMAILS
        if emails:
            leaks.append(f"{rel}: email(s) {sorted(emails)}")
    assert leaks == [], f"leaks found: {leaks}"


# a file link, a drive-letter path with at least one folder, or a user folder
LOCAL_PATH_RE = re.compile(rb"file:/|(?<![A-Za-z0-9])[A-Za-z]:[\\/]{1,2}[\w .-]{3,}[\\/]|(?<![A-Za-z0-9.:/])/(?:Users|home)/[\w.-]+/", re.I)
BINARY_EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico")


def _parts(data: bytes) -> list[bytes]:
    """The bytes as they are, then what is packed inside: PDF streams, compressed PNG text."""
    out = [data]
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            out.append(zlib.decompressobj().decompress(m.group(1)))
        except zlib.error:
            pass
    if data.startswith(b"\x89PNG"):
        at = 8
        while at + 8 <= len(data):
            size, kind = struct.unpack(">I4s", data[at:at + 8])
            body = data[at + 8:at + 8 + size]
            if kind in (b"zTXt", b"iTXt"):
                for k in (i for i in range(len(body)) if body[i] == 0x78):  # where a zlib stream may start
                    try:
                        out.append(zlib.decompressobj().decompress(body[k:]))
                    except zlib.error:
                        pass
            at += 12 + size
    return out + [p.replace(b"\0", b"") for p in out if b"\0" in p]  # text stored as UTF-16


def _local_paths(data: bytes) -> list[bytes]:
    return [m.group(0) for p in _parts(data) for m in LOCAL_PATH_RE.finditer(p)]


def test_no_pdf_or_picture_carries_a_local_path():
    files = [f for f in _tracked_files() if f.lower().endswith(BINARY_EXTS) and (ROOT / f).exists()]
    assert "paper/paper.pdf" in files and "docs/img/page.png" in files
    assert {f: hits for f in files if (hits := _local_paths((ROOT / f).read_bytes()))} == {}


def test_the_local_path_check_sees_plain_packed_and_utf16_text():
    link = b"/URI (file:///X:/Some/place/a.md)"
    chunk = b"Comment\0\0" + zlib.compress(link)
    png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4s", len(chunk), b"zTXt") + chunk + b"0000"
    for data in (link, b"5 0 obj stream\n" + zlib.compress(link) + b"\nendstream", png,
                 "X:\\Some folder\\a.md".encode("utf-16-le"), b"(/" + b"Users/someone/a.md)"):
        assert _local_paths(data), data
    assert not _local_paths(b"/URI (https://data.ny.gov/d/ki2b-sg5y) /URI (https://example.org/home/press-release/)")


def test_no_forbidden_fetch_urls_in_src_or_dist():
    for py in (ROOT / "src" / "nbc").glob("*.py"):
        txt = py.read_text(encoding="utf-8")
        assert "https://new.mta.info" not in txt and "http://mta.info" not in txt, str(py)
    dist = page.DEFAULT_OUT
    if dist.exists():
        html = dist.read_text(encoding="utf-8")
        urls = re.findall(r'https?://[^\s"\'<>]+', html)
        bad = [u for u in urls if not (u.startswith("https://data.ny.gov/d/") or u == "http://www.w3.org/2000/svg")]
        assert bad == [], f"unexpected external URLs in dist/index.html: {bad}"
