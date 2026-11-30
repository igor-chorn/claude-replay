"""A synthetic run directory, shaped like the ones tools/run_case leaves behind."""

import json
import subprocess
import sys

from mitmproxy import http
from mitmproxy import io as mitm_io
from mitmproxy.test import tflow

from conftest import TOOLS

SECRET = "sk-test-SECRET-TOKEN-VALUE"
BODY_SENTINEL = "SENTINEL-SYSTEM-PROMPT-TEXT"
USER_ID = "user_SENTINEL_ACCOUNT"
USAGE_START = {"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 20, "output_tokens": 1}
USAGE_FINAL = USAGE_START | {"output_tokens": 5}
ROUTINE_LOG = """\
[14:48:58.321] HTTP(S) proxy listening at 127.0.0.1:8080.
[14:48:59.100][127.0.0.1:43602] client connect
[14:48:59.200][127.0.0.1:43602] server connect api.anthropic.com:443 (192.0.2.10:443)
[14:48:59.300][127.0.0.1:43602] Streaming request to api.anthropic.com.
[14:48:59.400][127.0.0.1:43602] Streaming response from api.anthropic.com.
127.0.0.1:43602: POST https://api.anthropic.com/v1/messages?beta=true
              << 200 OK 763b
127.0.0.1:43610: POST https://api.anthropic.com/api/event_logging/v2/batch
 << Client disconnected.
[14:49:00.000][127.0.0.1:43602] server disconnect api.anthropic.com:443 (192.0.2.10:443)
[14:49:00.100][127.0.0.1:43602] client disconnect
"""


def sse(*events) -> bytes:
    return b"".join(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode() for name, data in events)


def good_events() -> list:
    return [
        ("message_start", {"type": "message_start",
                           "message": {"id": "msg_test1", "model": "claude-test", "role": "assistant",
                                       "content": [], "usage": USAGE_START}}),
        ("content_block_start", {"type": "content_block_start", "index": 0,
                                 "content_block": {"type": "text", "text": ""}}),
        ("ping", {"type": "ping"}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": "Hel"}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": "lo"}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
                           "usage": {"output_tokens": 5}}),
        ("message_stop", {"type": "message_stop"}),
    ]


def good_stream() -> bytes:
    return sse(*good_events())


def make_flow(host: str, method: str, path: str, body: bytes = b"", content_type: str = "application/json"):
    flow = tflow.tflow(resp=True)
    flow.request.host, flow.request.port, flow.request.scheme = host, 443, "https"
    flow.request.method, flow.request.path = method, path
    flow.request.headers = http.Headers(
        host=host,
        authorization=SECRET,
        content_type="application/json",
        anthropic_version="2023-06-01",
    )
    flow.request.headers["x-claude-code-request-class"] = "main"
    flow.request.headers["x-claude-code-session-id"] = "SENTINEL-SESSION"
    flow.request.content = body
    flow.response.headers = http.Headers(content_type=content_type)
    flow.response.content = b""
    return flow


NAMED = {"category": "A", "scenario": None, "cases": ["A1"], "prompts": ["Say hello."],
         "cases_file": "cases/A.toml", "cases_file_sha256": "0" * 64, "adhoc": False}


def make_run(tmp_path, stream: bytes, extra_flows=(), content_encoding=None, log=ROUTINE_LOG, manifest_extra=NAMED):
    """A run directory whose inference response body is `stream`, stored as given."""
    run = tmp_path / "run"
    (run / "steps" / "01").mkdir(parents=True)
    request = {
        "model": "claude-test", "max_tokens": 100, "stream": True,
        "metadata": {"user_id": USER_ID},
        "system": [{"type": "text", "text": "attribution"},
                   {"type": "text", "text": BODY_SENTINEL, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": [{"type": "text", "text": "Say hello."}]}],
        "tools": [],
        "thinking": {"type": "adaptive"},
    }
    flow = make_flow("api.anthropic.com", "POST", "/v1/messages?beta=true",
                     json.dumps(request).encode(), "text/event-stream")
    if content_encoding:
        flow.response.headers["content-encoding"] = content_encoding
    flow.response.raw_content = stream
    with open(run / "flows.mitm", "wb") as f:
        writer = mitm_io.FlowWriter(f)
        for fl in (flow, *extra_flows):
            writer.add(fl)
    (run / "mitmdump.log").write_text(log)

    cli = [
        {"type": "system", "subtype": "init", "session_id": "SENTINEL-SESSION"},
        {"type": "assistant", "message": {"id": "msg_test1", "usage": USAGE_START}},
        {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
         "result": "Hello", "usage": USAGE_FINAL},
    ]
    (run / "steps" / "01" / "stdout.jsonl").write_text("".join(json.dumps(e) + "\n" for e in cli))
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "synthetic", "auth_kind": "oauth", **manifest_extra,
        "steps": [{"n": 1, "exit_code": 0}], "claude_env_names": ["HOME", "PATH"],
    }))
    return run


def read_flows(run) -> list:
    with open(run / "flows.mitm", "rb") as f:
        return list(mitm_io.FlowReader(f).stream())


def write_flows(run, flows) -> None:
    with open(run / "flows.mitm", "wb") as f:
        writer = mitm_io.FlowWriter(f)
        for flow in flows:
            writer.add(flow)


def run_tool(name: str, run):
    return subprocess.run([sys.executable, str(TOOLS / name), str(run)], capture_output=True, text=True)
