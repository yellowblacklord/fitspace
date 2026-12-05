# -*- coding: utf-8 -*-
"""对无文本层的扫描 PDF 做 OCR（RapidOCR + PyMuPDF）。

用法：python scripts\\ocr_scans.py
输出：data/sops/_text/<stem>__ocr.txt（带 ===== p.N ===== 页标记）
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TARGETS = [
    r"data\sops\SOP-3D设计规范\SOP-3D设计规范\机构设计禁忌SOP .pdf",
    r"data\sops\SOP-2D出图规范\SOP-2D出图规范\尺寸公差与配合选择参考规范SOP.pdf",
    r"data\sops\SOP-2D出图规范\SOP-2D出图规范\表面粗糙度的应用.pdf",
    r"data\sops\SOP-2D出图规范\SOP-2D出图规范\GB5847-2004-尺寸链-计算方法.pdf",
    r"data\sops\SOP-3D设计规范\SOP-3D设计规范\风琴罩设计规范 .pdf",
]
OUT = os.path.join(ROOT, "data", "sops", "_text")


def main():
    import fitz
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    engine = RapidOCR()
    os.makedirs(OUT, exist_ok=True)
    zoom = 2.5
    for rel in TARGETS:
        src = os.path.join(ROOT, rel)
        if not os.path.exists(src):
            print(f"缺失 {rel}")
            continue
        stem = os.path.splitext(os.path.basename(src))[0].strip()
        dst = os.path.join(OUT, stem + "__ocr.txt")
        if os.path.exists(dst) and os.path.getsize(dst) > 100:
            print(f"已存在，跳过 {stem}")
            continue
        t0 = time.time()
        doc = fitz.open(src)
        parts = []
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 3:
                img = img[:, :, ::-1]           # RGB -> BGR
            try:
                res, _ = engine(img)
            except Exception as e:
                print(f"  p{i+1} OCR 失败 {type(e).__name__}")
                res = None
            text = "\n".join(x[1] for x in (res or []))
            parts.append(f"===== p.{i+1} =====\n{text}")
            print(f"  {stem} p{i+1}/{doc.page_count}  {len(text)} 字符")
        doc.close()
        open(dst, "w", encoding="utf-8").write("\n\n".join(parts))
        print(f"[ok] {dst}  {os.path.getsize(dst)} 字节  用时 {time.time()-t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
