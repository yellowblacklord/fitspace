# -*- coding: utf-8 -*-
"""通用 PDF 文本抽取（页标记，供知识库使用）。

用法：python scripts\\extract_pdf_text.py --pdf X.pdf --out data\\books\\x.txt
"""
from __future__ import annotations

import argparse
import os
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=0, help="0 = 到末页")
    a = ap.parse_args()

    import fitz
    t0 = time.time()
    doc = fitz.open(a.pdf)
    n = doc.page_count
    end = a.end or n
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    pieces = []
    blank = 0
    with open(a.out, "w", encoding="utf-8") as f:
        for i in range(a.start - 1, min(end, n)):
            try:
                t = doc[i].get_text()
            except Exception as e:
                t = ""
                print(f"p{i+1} 失败 {type(e).__name__}")
            if len(t.strip()) < 20:
                blank += 1
            f.write(f"\n===== p.{i+1} =====\n{t}")
            if (i + 1) % 500 == 0:
                print(f"  {i+1}/{end}  {time.time()-t0:.0f}s", flush=True)
    doc.close()
    size = os.path.getsize(a.out)
    print(f"[ok] {a.out}  {a.out and ''}{end - a.start + 1} 页  {size/1e6:.1f} MB  空白/极少文本页 {blank}  用时 {time.time()-t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
