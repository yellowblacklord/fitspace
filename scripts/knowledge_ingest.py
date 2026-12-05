# -*- coding: utf-8 -*-
"""知识入库：把新资料放到 data/knowledge/inbox/，抽取文本并登记 manifest。

用法：
  python scripts\\knowledge_ingest.py --inbox data\\knowledge\\inbox
  python scripts\\knowledge_ingest.py --list

支持：.pdf（PyMuPDF）、.docx（python-docx）、.txt / .md、.xlsx/.xls（只登记不抽正文）

产物：
  data/knowledge/docs/<原名>         原文件副本（本地，gitignored）
  data/knowledge/text/<stem>.txt     抽取的正文
  data/knowledge/manifest.json       清单（sha256/页数/字符数/时间）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "data", "knowledge")
DOCS = os.path.join(BASE, "docs")
TEXT = os.path.join(BASE, "text")
MANIFEST = os.path.join(BASE, "manifest.json")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest():
    if os.path.exists(MANIFEST):
        try:
            return json.load(open(MANIFEST, encoding="utf-8"))
        except Exception:
            pass
    return {"docs": []}


def save_manifest(m):
    os.makedirs(BASE, exist_ok=True)
    json.dump(m, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def extract_pdf(src, dst):
    import fitz
    d = fitz.open(src)
    parts = [pg.get_text() for pg in d]
    pages = d.page_count
    d.close()
    txt = "\n".join(parts)
    open(dst, "w", encoding="utf-8").write(txt)
    return pages, len(txt)


def extract_docx(src, dst):
    import docx
    doc = docx.Document(src)
    parts = [p.text for p in doc.paragraphs]
    txt = "\n".join(parts)
    open(dst, "w", encoding="utf-8").write(txt)
    return None, len(txt)


def extract_plain(src, dst):
    txt = open(src, encoding="utf-8", errors="replace").read()
    open(dst, "w", encoding="utf-8").write(txt)
    return None, len(txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default=os.path.join(BASE, "inbox"))
    ap.add_argument("--list", action="store_true", help="只列出已入库文档")
    a = ap.parse_args()

    m = load_manifest()
    if a.list:
        print(f"已入库 {len(m['docs'])} 份")
        for d in m["docs"][-20:]:
            print(f"  {d.get('added_at', '')[:16]}  {d['file']}  "
                  f"{d.get('pages') or '-'} 页  {d.get('chars', 0)} 字符")
        return 0

    os.makedirs(DOCS, exist_ok=True)
    os.makedirs(TEXT, exist_ok=True)
    if not os.path.isdir(a.inbox):
        os.makedirs(a.inbox, exist_ok=True)
        print(f"收件目录已创建：{a.inbox}")
        print("把新资料放进去，再重跑本命令。")
        return 0

    known = {d["sha256"] for d in m["docs"]}
    added = 0
    for name in sorted(os.listdir(a.inbox)):
        src = os.path.join(a.inbox, name)
        if not os.path.isfile(src):
            continue
        h = sha256(src)
        if h in known:
            print(f"跳过（已入库）{name}")
            continue
        dst = os.path.join(DOCS, name)
        shutil.copy2(src, dst)
        stem, ext = os.path.splitext(name)
        ext = ext.lower()
        text_path = os.path.join(TEXT, stem + ".txt")
        pages = None
        chars = 0
        try:
            if ext == ".pdf":
                pages, chars = extract_pdf(dst, text_path)
            elif ext == ".docx":
                pages, chars = extract_docx(dst, text_path)
            elif ext in (".txt", ".md"):
                pages, chars = extract_plain(dst, text_path)
            else:
                print(f"登记（不抽正文）{name} [{ext}]")
        except Exception as e:
            print(f"抽取失败 {name}: {type(e).__name__}: {e}")
            text_path = None
        m["docs"].append({
            "file": name,
            "sha256": h,
            "bytes": os.path.getsize(src),
            "pages": pages,
            "chars": chars,
            "text": os.path.relpath(text_path, ROOT) if text_path and os.path.exists(text_path) else None,
            "added_at": datetime.now().isoformat(timespec="seconds"),
        })
        known.add(h)
        added += 1
        print(f"入库 {name}  {pages or '-'} 页  {chars} 字符")

    save_manifest(m)
    print(f"\n本次新增 {added} 份，共 {len(m['docs'])} 份")
    print("下一步：让 agent 从 text/ 里提炼候选规则 → data/sops/_candidates/ → 校验后合并进 spec/checks/draft/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
