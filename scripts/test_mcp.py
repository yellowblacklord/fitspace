# -*- coding: utf-8 -*-
"""MCP server 冒烟测试：initialize / tools/list / tools/call。"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRV = os.path.join(ROOT, "scripts", "mcp_server.py")


def main():
    sample = os.path.join(ROOT, "samples", "AM-602", "bad.step")
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "check_step",
                    "arguments": {"step": sample, "aspects": "am",
                                  "ctx": {"process": "am"}}}},
    ]
    inp = "\n".join(json.dumps(m) for m in msgs) + "\n"
    p = subprocess.run([sys.executable, SRV], input=inp, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=180)
    lines = [x for x in (p.stdout or "").splitlines() if x.strip()]
    ok = True
    replies = {}
    for ln in lines:
        try:
            r = json.loads(ln)
        except Exception:
            continue
        replies[r.get("id")] = r

    init = replies.get(1, {}).get("result", {})
    if init.get("serverInfo", {}).get("name") != "fitspace":
        print("FAIL initialize", init)
        ok = False

    tools = replies.get(2, {}).get("result", {}).get("tools", [])
    if len(tools) != 5:
        print("FAIL tools/list 数量", len(tools))
        ok = False

    call = replies.get(3, {}).get("result", {})
    text = (call.get("content") or [{}])[0].get("text", "[]")
    try:
        data = json.loads(text)
        n = len(data.get("findings", []))
    except Exception:
        n = -1
    if n != 1:
        print("FAIL check_step findings", n, text[:200])
        ok = False

    print(f"MCP: initialize={'OK' if init else 'FAIL'} tools={len(tools)} "
          f"check_step findings={n}")
    print("结果:", "全部通过" if ok else "有失败")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
