# -*- coding: utf-8 -*-
"""把五本文献抽成可检索的纯文本（带页码/章节标记）。

输出：data/books/<slug>.txt + data/books/manifest.json
PDF 逐页抽取并记录"空白页"数（判断是否为扫描件）；
EPUB 按内部文件顺序抽取 XHTML。
"""
import html
import json
import os
import re
import zipfile

import pymupdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "books")
# 书放在哪由环境变量决定，不要把本机路径写进仓库
DL = os.environ.get("BOOKS_SRC_DIR") or os.path.expanduser("~/Downloads")

BOOKS = [
    ("boothroyd_dfma", "Product Design for Manufacture and Assembly ( etc.) (z-library.sk, 1lib.sk, z-lib.sk).epub"),
    ("zhongyuan_dfma", "面向制造和装配的产品设计指南 (钟元) (z-library.sk, 1lib.sk, z-lib.sk).pdf"),
    ("chase_survey", "A survey of research in the application of tolerance analysis to the design of mechanical assemblies (Kenneth W. Chase Alan R. Parkinson) (z-library.sk, 1lib.sk, z-lib.sk).pdf"),
    ("chase_3d", "Generalized 3-D tolerance analysis of mechanical assemblies with small kinematic adjustments (GAO, JINSONG CHASE, KENNETH W. MAGLEBY etc.) (z-library.sk, 1lib.sk, z-lib.sk).pdf"),
    ("meyer_platforms", "The power of product platforms  building value and cost leadership (Meyer, Marc H, Lehnerd, Alvin P) (z-library.sk, 1lib.sk, z-lib.sk).pdf"),
]


def strip_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>", "\n", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def pdf_to_text(path):
    doc = pymupdf.open(path)
    chunks, blanks = [], 0
    for i, page in enumerate(doc):
        t = page.get_text("text") or ""
        if len(t.strip()) < 20:
            blanks += 1
        chunks.append(f"\n\n===== p.{i + 1} =====\n{t}")
    return "".join(chunks), {"pages": doc.page_count, "blank_pages": blanks}


def epub_to_text(path):
    parts = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))]
        names.sort()
        for n in names:
            try:
                raw = z.read(n).decode("utf-8", errors="ignore")
            except Exception:
                continue
            txt = strip_html(raw)
            if len(txt) < 50:
                continue
            parts.append(f"\n\n===== {n} =====\n{txt}")
    return "".join(parts), {"files": len(parts)}


def main():
    os.makedirs(OUT, exist_ok=True)
    manifest = []
    for slug, fname in BOOKS:
        path = os.path.join(DL, fname)
        if not os.path.exists(path):
            print("MISSING", fname)
            continue
        if fname.lower().endswith(".epub"):
            text, meta = epub_to_text(path)
        else:
            text, meta = pdf_to_text(path)
        dst = os.path.join(OUT, f"{slug}.txt")
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        entry = {"slug": slug, "file": fname, "chars": len(text), **meta,
                 "out": os.path.relpath(dst, ROOT)}
        manifest.append(entry)
        print(f"[ok] {slug:18} {meta} chars={len(text):,}")
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
