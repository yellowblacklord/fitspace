# -*- coding: utf-8 -*-
"""并行 OCR 驱动：把 PDF 切成 N 片，各起一个进程，最后按页合并。

用法：python scripts/ocr_parallel.py --pdf <path> --pages 324 --shards 5 --dpi 200
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "books")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--pages", type=int, required=True)
    ap.add_argument("--shards", type=int, default=5)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--threads", type=int, default=2, help="每个子进程的线程上限（防超订）")
    ap.add_argument("--out", default=os.path.join(DATA, "zhongyuan_dfma_ocr.txt"))
    a = ap.parse_args()

    os.makedirs(DATA, exist_ok=True)
    step = (a.pages + a.shards - 1) // a.shards
    procs = []
    t0 = time.time()
    for i in range(a.shards):
        s = i * step + 1
        e = min(a.pages, (i + 1) * step)
        if s > e:
            break
        out = os.path.join(DATA, f"_shard_{i}.txt")
        for p in (out, out + ".progress.jsonl"):
            if os.path.exists(p):
                os.remove(p)
        cmd = [sys.executable, os.path.join(ROOT, "scripts", "ocr_book.py"),
               "--pdf", a.pdf, "--out", out, "--start", str(s), "--end", str(e), "--dpi", str(a.dpi)]
        env = os.environ.copy()
        for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            env[k] = str(a.threads)
        procs.append((i, s, e, out, subprocess.Popen(cmd, env=env)))
        print(f"[shard {i}] p.{s}-{e}", flush=True)

    for i, s, e, out, p in procs:
        p.wait()
        n = 0
        pf = out + ".progress.jsonl"
        if os.path.exists(pf):
            n = sum(1 for _ in open(pf, encoding="utf-8"))
        print(f"[shard {i}] done {n}/{e - s + 1} pages  ({time.time() - t0:.0f}s)", flush=True)

    # 合并
    pages = {}
    for f in sorted(glob.glob(os.path.join(DATA, "_shard_*.txt"))):
        if f.endswith(".progress.jsonl"):
            continue
        txt = open(f, encoding="utf-8").read()
        for m in re.finditer(r"===== p\.(\d+) =====\n(.*?)(?=\n===== p\.|\Z)", txt, re.S):
            pages[int(m.group(1))] = m.group(2).strip()
    with open(a.out, "w", encoding="utf-8") as fh:
        for k in sorted(pages):
            fh.write(f"\n\n===== p.{k} =====\n{pages[k]}\n")
    print(f"[ok] merged {len(pages)} pages -> {a.out}  ({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
