# -*- coding: utf-8 -*-
"""OCR 扫描版 PDF（钟元《面向制造和装配的产品设计指南》）。

逐页渲染 → RapidOCR → 追加到 txt，带页码标记；支持断点续跑。
用法：
  python scripts/ocr_book.py --pdf <path> --out data/books/zhongyuan_dfma_ocr.txt --dpi 200
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "books", "zhongyuan_dfma_ocr.txt"))
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=0, help="0 = 到最后一页")
    a = ap.parse_args()

    prog_path = a.out + ".progress.jsonl"
    done = set()
    if os.path.exists(prog_path):
        for line in open(prog_path, encoding="utf-8"):
            try:
                done.add(json.loads(line)["page"])
            except Exception:
                pass
    mode = "a" if done else "w"

    doc = pymupdf.open(a.pdf)
    end = a.end or doc.page_count
    engine = RapidOCR()
    t0 = time.time()
    n_new = 0

    with open(a.out, mode, encoding="utf-8") as out, open(prog_path, "a", encoding="utf-8") as prog:
        for pno in range(a.start, end + 1):
            if pno in done:
                continue
            page = doc[pno - 1]
            pix = page.get_pixmap(dpi=a.dpi)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                img = img[:, :, :3]
            img = img[:, :, ::-1]  # RGB → BGR
            ts = time.time()
            try:
                result, _ = engine(img)
            except Exception as e:
                result = None
                print(f"[warn] p.{pno}: {type(e).__name__}", flush=True)
            txt = "\n".join(r[1] for r in result) if result else ""
            out.write(f"\n\n===== p.{pno} =====\n{txt}\n")
            out.flush()
            rec = {"page": pno, "chars": len(txt), "secs": round(time.time() - ts, 2)}
            prog.write(json.dumps(rec) + "\n")
            prog.flush()
            n_new += 1
            if n_new % 10 == 0:
                print(f"[ocr] {pno}/{end}  {sum(1 for _ in open(prog_path, encoding='utf-8'))} pages done  "
                      f"elapsed {time.time() - t0:.0f}s", flush=True)
    print(f"[ok] OCR 完成：新增 {n_new} 页，输出 {a.out}", flush=True)


if __name__ == "__main__":
    main()
