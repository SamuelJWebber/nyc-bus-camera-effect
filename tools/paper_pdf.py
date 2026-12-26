"""Print paper/paper.md to paper/paper.pdf: pandoc makes the HTML, headless Chrome prints it (Letter, 10.5 pt, 8 pages).

The text is set in Liberation Serif where it is installed (Linux) and in Times New Roman elsewhere (Windows, macOS): the two
have the same letter widths, so the lines break alike and the page count does not depend on the machine. File names are
in DejaVu Sans Mono or Consolas; they are few, and a trial print with a wider typewriter face kept the 8 pages.

    python tools/paper_pdf.py [--profile FOLDER]

Needs pandoc and Chrome, which pip does not install, so reproduce.py leaves this step out. On Windows start it from
PowerShell, not from a Git Bash pipe.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / "paper" / "paper.md", ROOT / "paper" / "paper.pdf"
CHROME = ["chrome", "google-chrome", "chromium", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
CSS = """
@page{size:Letter;margin:15mm 18mm 14mm}
body{font:10.5pt/1.23 "Liberation Serif","Times New Roman",Georgia,serif;color:#111;margin:0}
h1{font-size:17pt;line-height:1.2;margin:0 0 4pt} h2{font-size:13pt;margin:11pt 0 3pt} h3{font-size:11pt;margin:9pt 0 3pt}
h1,h2,h3{break-after:avoid} p,ul,ol{margin:0 0 5pt} ul,ol{padding-left:16pt} li{margin:0 0 2.5pt} li p{margin:0}
table{border-collapse:collapse;width:100%;font-size:9.2pt;line-height:1.2;margin:2pt 0 8pt} table,pre,p:has(>em:only-child){break-inside:avoid}
th,td{border-bottom:.5pt solid #999;padding:1.8pt 6pt 1.8pt 0;text-align:left;vertical-align:top} thead{display:table-header-group}
td code{white-space:nowrap} code{font:9.3pt "DejaVu Sans Mono",Consolas,Menlo,monospace;overflow-wrap:anywhere} pre{background:#f3f3f3;padding:5pt 7pt;margin:0 0 6pt}
img{width:100%;max-height:62mm;object-fit:contain;display:block} figure{margin:0} figcaption{display:none}
a{color:#0b4a8f;text-decoration:none;overflow-wrap:anywhere} p:has(+table),p:has(>img){break-after:avoid} table,p:has(>em:only-child){margin-bottom:5pt}
th,td:not(:first-child):not(:last-child){hyphens:none} td.n{white-space:nowrap}
table:first-of-type{break-inside:auto} tr{break-inside:avoid}
"""


def find(names: list[str]) -> str:
    hit = next((shutil.which(n) or (n if Path(n).exists() else None) for n in names
                if shutil.which(n) or Path(n).exists()), None)
    return hit or sys.exit(f"not found: {names[0]}")


def set_author(pdf: bytes, author: str) -> bytes:
    """Chrome writes no author. Append a second version of the properties record that has one (an incremental update)."""
    size, root, info = re.search(rb"trailer\s*<</Size (\d+)\s*/Root (\d+ 0 R)\s*/Info (\d+) 0 R>>", pdf).groups()
    prev = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", pdf).group(1)
    record = re.search(rb"(?<!\d)" + info + rb" 0 obj\s*<<(.*?)>>\s*endobj", pdf, re.S).group(1)
    out = pdf + info + b" 0 obj\n<</Author (" + author.encode("ascii") + b")\n" + record + b">>\nendobj\n"
    return (out + b"xref\n%s 1\n%010d 00000 n \ntrailer\n<</Size %s\n/Root %s\n/Info %s 0 R\n/Prev %s>>\nstartxref\n%d\n%%%%EOF\n"
            % (info, len(pdf), size, root, info, prev, len(out)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", help="Chrome profile folder to use (default: a temporary one)")
    args = ap.parse_args()
    body = subprocess.run([find(["pandoc"]), "-f", "gfm", "-t", "html5", str(SRC)], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout
    title = re.search(r"^# (.+)$", SRC.read_text(encoding="utf-8"), re.M).group(1)
    author = re.search(r"^\*([A-Z][\w. ]+), \w+ \d{4}\.", SRC.read_text(encoding="utf-8"), re.M).group(1)  # the byline
    base = SRC.parent.as_uri() + "/"
    # in-repository links mean nothing in a PDF that has left the repository, so only web links stay links
    body = re.sub(r'<a\s+href="(?!https://)[^"]*"[^>]*>(.*?)</a>', r"\1", body, flags=re.S)
    left = [h for h in re.findall(r'href="([^"]*)"', body) if not h.startswith("https://")]
    if left:
        sys.exit(f"links that would carry a local path into the PDF: {left}")
    body = re.sub(r"<td([^>]*)>(?=[-+]?\d[\d.]*%( to [-+][\d.]+%)?</td>)", r'<td class="n"\1>', body)
    page = (f'<!doctype html><html lang="en"><meta charset="utf-8"><base href="{base}"><title>{title}</title>'
            f"<style>{CSS}</style><body>{body}</body></html>")
    with tempfile.TemporaryDirectory(prefix="paper-", ignore_cleanup_errors=True) as tmp:
        html = Path(tmp) / "paper.html"
        html.write_text(page, encoding="utf-8")
        subprocess.run([find(CHROME), "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
                        "--allow-file-access-from-files", f"--user-data-dir={args.profile or Path(tmp) / 'profile'}",
                        f"--print-to-pdf={OUT}", html.as_uri()], check=True, timeout=120, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    OUT.write_bytes(set_author(OUT.read_bytes(), author))
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
