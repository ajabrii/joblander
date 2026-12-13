"""Claude through the Claude Code CLI, using your own login.

Job posts are written by strangers, so the model gets no tools, no MCP
servers, no plugins and no hooks: the worst a hostile post can do is skew
its own score."""

import json
import subprocess
import tempfile


def ask(prompt, schema, model="sonnet", runner=subprocess.run):
    cmd = [
        "claude", "-p", "--safe-mode", "--tools", "", "--strict-mcp-config",
        "--no-session-persistence", "--model", model, "--output-format", "json",
        "--json-schema", json.dumps(schema),
    ]
    with tempfile.TemporaryDirectory() as empty:
        done = runner(cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd=empty)
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        reply = {}
    if done.returncode != 0 and not reply.get("result"):
        raise RuntimeError(f"claude failed: {(done.stderr or done.stdout)[-400:]}")
    if done.returncode != 0 or reply.get("is_error"):
        raise RuntimeError(f"claude failed: {str(reply.get('result'))[:400]}")
    if isinstance(reply.get("structured_output"), dict):
        return reply["structured_output"]
    result = str(reply.get("result", ""))
    start, end = result.find("{"), result.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError("claude returned no JSON")
    return json.loads(result[start : end + 1])
