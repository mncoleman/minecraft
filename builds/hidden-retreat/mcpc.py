"""Call the minecraft MCP tools from a script (same connection and rights as in the chat)."""
import json, os, urllib.request
_c = json.load(open(os.path.expanduser("~/.claude.json")))["mcpServers"]["minecraft"]
def tool(_t, **args):
    r = urllib.request.Request(_c["url"], json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": _t, "arguments": args}}).encode(),
                               {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": "claude-code-build", **_c.get("headers", {})})
    t = urllib.request.urlopen(r, timeout=60).read().decode()
    if t.lstrip().startswith(("event", "data")): t = next(l[5:] for l in t.splitlines() if l.startswith("data:"))
    d = json.loads(t); q = d.get("result", d); return q.get("isError", "error" in d), (q["content"][0]["text"] if "content" in q else str(q))
