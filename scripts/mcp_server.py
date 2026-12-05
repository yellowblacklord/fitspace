# -*- coding: utf-8 -*-
"""Fitspace MCP server（stdio，JSON-RPC 2.0，按行分隔）。

用法（在 MCP 客户端里注册）：
    python scripts\\mcp_server.py

暴露的工具：
    check_step(step, aspects, ctx?, profile?)
    suggest_process(step)
    list_rules()
    list_aspects()
    tolerance_chain(path)

只读写本地文件，不联网。stdout 只用于协议消息，日志写 stderr。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(*a):
    print(*a, file=sys.stderr, flush=True)


TOOLS = [
    {
        "name": "check_step",
        "description": "对 STEP/STP 文件跑设计规则检查，返回 findings 与未执行清单。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "step": {"type": "string", "description": "STEP 文件绝对路径"},
                "aspects": {"type": "string",
                            "description": "方面，逗号分隔：general/cnc/injection/sheetmetal/assembly/tolerance/am/all"},
                "ctx": {"type": "object", "description": "上下文，如 {\"process\":\"cnc\"}"},
                "profile": {"type": "string", "description": "上下文档案 JSON 路径（可选）"},
            },
            "required": ["step"],
        },
    },
    {
        "name": "suggest_process",
        "description": "弱推断零件适用的工艺方面（仅建议，需人工确认）。",
        "inputSchema": {
            "type": "object",
            "properties": {"step": {"type": "string"}},
            "required": ["step"],
        },
    },
    {
        "name": "list_rules",
        "description": "列出规则库（id/标题/方面/是否可执行/出处）。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_aspects",
        "description": "列出方面及各自规则。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "tolerance_chain",
        "description": "评估公差链 JSON，返回 WC/RSS/修正 RSS 与判定。",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "链 JSON 文件路径"}},
            "required": ["path"],
        },
    },
]


def call_tool(name, args):
    from fitspace import api

    if name == "check_step":
        return api.run_check(args["step"], aspects=args.get("aspects", "general"),
                             ctx=args.get("ctx"), profile=args.get("profile"))
    if name == "suggest_process":
        return api.suggest_process(args["step"])
    if name == "list_rules":
        return api.list_rules()
    if name == "list_aspects":
        return api.list_aspects()
    if name == "tolerance_chain":
        return api.tolerance_chain(args["path"])
    raise ValueError(f"未知工具 {name}")


def reply(id_, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main():
    log("fitspace MCP server started (stdio)")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        method = req.get("method")
        id_ = req.get("id")
        params = req.get("params") or {}

        if method == "initialize":
            reply(id_, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fitspace", "version": "0.2.0"},
            })
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            reply(id_, {})
        elif method == "tools/list":
            reply(id_, {"tools": TOOLS})
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                out = call_tool(name, args)
                reply(id_, {"content": [{"type": "text",
                                         "text": json.dumps(out, ensure_ascii=False)}],
                            "isError": False})
            except Exception as e:
                log(f"tool {name} failed: {type(e).__name__}: {e}")
                reply(id_, {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}],
                            "isError": True})
        else:
            if id_ is not None:
                reply(id_, error={"code": -32601, "message": f"unknown method {method}"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
