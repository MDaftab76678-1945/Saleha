"""A minimal, spec-shaped MCP server over stdio, for testing the MCP client.

Tools: `add` (adds two numbers), `echo` (returns its text), `boom` (an error
result). Prints a line to stderr at start, as real servers often do.
"""

import json
import sys

TOOLS = [
    {"name": "add", "description": "Add two numbers", "inputSchema": {
        "type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]}},
    {"name": "echo", "description": "Echo text back", "inputSchema": {
        "type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "boom", "description": "Always fails", "inputSchema": {"type": "object", "properties": {}}},
]


def reply(msg_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()


def main():
    sys.stderr.write("mini mcp server ready\n")
    sys.stderr.flush()
    initialized = False
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        method = msg.get("method")
        if "id" not in msg:
            if method == "notifications/initialized":
                initialized = True
            continue
        if method == "initialize":
            reply(msg["id"], {"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}},
                              "serverInfo": {"name": "mini", "version": "1.0"}})
        elif not initialized:
            reply(msg["id"], error={"code": -32002, "message": "not initialized"})
        elif method == "tools/list":
            reply(msg["id"], {"tools": TOOLS})
        elif method == "tools/call":
            name = msg["params"]["name"]
            args = msg["params"].get("arguments") or {}
            if name == "add":
                reply(msg["id"], {"content": [{"type": "text", "text": str(args["a"] + args["b"])}]})
            elif name == "echo":
                reply(msg["id"], {"content": [{"type": "text", "text": args["text"]}]})
            elif name == "boom":
                reply(msg["id"], {"content": [{"type": "text", "text": "it broke"}], "isError": True})
            else:
                reply(msg["id"], error={"code": -32602, "message": f"unknown tool {name}"})
        else:
            reply(msg["id"], error={"code": -32601, "message": f"no method {method}"})


if __name__ == "__main__":
    main()
