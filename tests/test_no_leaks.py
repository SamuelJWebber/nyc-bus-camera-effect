"""Static hygiene checks: no leaked emails, home paths, cache/raw files, or external page/fetch URLs."""
from __future__ import annotations

import re
import subprocess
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
