"""A synthetic run directory, shaped like the ones tools/run_case leaves behind."""

import copy
import datetime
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
SESSION_ID = "SENTINEL-SESSION"
# metadata.user_id as Claude Code sends it: a JSON string that names the device, the account and the session (F-078)
USER_ID_JSON = json.dumps({"device_id": "SENTINEL-DEVICE", "account_uuid": USER_ID, "session_id": SESSION_ID},
                          separators=(",", ":"))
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


T0 = 1_800_000_000.0  # start of step 1; step n runs from T0 + 100 n to T0 + 100 n + 99


def iso(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat(timespec="milliseconds")


def step_window(n: int) -> dict:
    return {"n": n, "exit_code": 0, "started_at": iso(T0 + 100 * n), "ended_at": iso(T0 + 100 * n + 99)}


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
         "cases_files": [{"file": "cases/A.toml", "sha256": "0" * 64}], "adhoc": False}


def make_run(tmp_path, stream: bytes, extra_flows=(), content_encoding=None, log=ROUTINE_LOG, manifest_extra=NAMED):
    """A run directory whose inference response body is `stream`, stored as given."""
    run = tmp_path / "run"
    (run / "cli_output" / "01").mkdir(parents=True)
    request = {
        "model": "claude-test", "max_tokens": 100, "stream": True,
        "metadata": {"user_id": USER_ID},
        "system": [{"type": "text", "text": billing_line({"cc_version": "9.9.9.abc", "cch": "abc00",
                                                          "cc_prompt_id": "prompt-1", "cc_turn_index": "0"})},
                   {"type": "text", "text": BODY_SENTINEL, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": [{"type": "text", "text": "Say hello."}]}],
        "tools": [],
        "thinking": {"type": "adaptive"},
        "data_flow": {"previous_message_ids": []},
        "diagnostics": {"previous_message_id": None},
    }
    flow = make_flow("api.anthropic.com", "POST", "/v1/messages?beta=true",
                     json.dumps(request).encode(), "text/event-stream")
    flow.request.timestamp_start = T0 + 110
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
    (run / "cli_output" / "01" / "stdout.jsonl").write_text("".join(json.dumps(e) + "\n" for e in cli))
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "synthetic", "auth_kind": "oauth", **manifest_extra,
        "steps": [step_window(1)], "claude_env_names": ["HOME", "PATH"],
    }))
    return run


# ---- runs with several records: steps and chains ---------------------------

def events_for(message_id: str, blocks: list, output_tokens: int = 5) -> list:
    """SSE events that assemble to exactly `blocks`."""
    events = [("message_start", {"type": "message_start", "message": {
        "id": message_id, "model": "claude-test", "role": "assistant", "content": [], "usage": USAGE_START}})]

    def delta(index, **fields):
        events.append(("content_block_delta", {"type": "content_block_delta", "index": index, "delta": fields}))

    for index, block in enumerate(blocks):
        empty = {"text": {"type": "text", "text": ""},
                 "thinking": {"type": "thinking", "thinking": "", "signature": ""},
                 "tool_use": block | {"input": {}}}[block["type"]]
        events.append(("content_block_start", {"type": "content_block_start", "index": index, "content_block": empty}))
        if block["type"] == "text":
            half = len(block["text"]) // 2
            delta(index, type="text_delta", text=block["text"][:half])
            delta(index, type="text_delta", text=block["text"][half:])
        elif block["type"] == "thinking":
            delta(index, type="thinking_delta", thinking=block["thinking"])
            delta(index, type="signature_delta", signature=block["signature"])
        elif block["input"]:
            delta(index, type="input_json_delta", partial_json=json.dumps(block["input"]))
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    events += [("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
                                  "usage": {"output_tokens": output_tokens}}),
               ("message_stop", {"type": "message_stop"})]
    return events


def user(text: str) -> dict:
    return {"role": "user", "content": [{"type": "text", "text": text}]}


def tool_use(n, name="Read") -> dict:
    return {"type": "tool_use", "id": f"toolu_{n}", "name": name, "input": {"file_path": f"/tmp/file-{n}"}}


def results(*numbers, text="file text") -> dict:
    """A user message that answers the tool_use blocks toolu_<n>, in the order given."""
    return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"toolu_{n}",
                                         "content": f"{text} {n}", "is_error": False} for n in numbers]}


def note(text="a note that travels with the request") -> dict:
    return {"role": "system", "content": [{"type": "text", "text": text}]}


THINKING = {"type": "thinking", "thinking": "Let me think.", "signature": "c2lnbmF0dXJl"}
TWO_STEPS = [
    {"step": 1, "new": [user("first prompt")], "blocks": [THINKING, {"type": "text", "text": "First answer."}]},
    {"step": 2, "new": [user("second prompt")], "blocks": [{"type": "text", "text": "Second answer."}]},
]
# step 1 is a tool loop of two requests, step 2 resumes the session
THREE_RECORDS = [
    {"step": 1, "new": [user("first prompt")],
     "blocks": [THINKING, {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "/tmp/x"}}]},
    {"step": 1, "new": [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1",
                                                      "content": "file text"}]}],
     "blocks": [{"type": "text", "text": "It says: file text."}]},
    {"step": 2, "new": [user("second prompt")], "blocks": [THINKING, {"type": "text", "text": "Second answer."}]},
]


def billing_line(fields: dict) -> str:
    return "x-anthropic-billing-header: " + " ".join(f"{name}={value};" for name, value in fields.items())


def billing_fields(text: str) -> dict:
    return dict(part.strip().split("=", 1) for part in text.partition(":")[2].split(";") if part.strip())


def edge(tool_use_id: str) -> dict:
    return {"source": {"type": "anthropic_tool", "id": "SENTINEL-TOOL-SOURCE", "tool_name": "Read"}, "action": "called_by",
            "destination": {"type": "claude_code_session", "id": SESSION_ID},
            "trigger": {"type": "tool_use", "tool_use_id": tool_use_id}}


def result_ids(new: list) -> list:
    return [block["tool_use_id"] for message in new if isinstance(message["content"], list)
            for block in message["content"] if block.get("type") == "tool_result"]


def chain_run(tmp_path, records=TWO_STEPS, markers=False, manifest_extra=None, threads=False):
    """A run whose inference requests continue each other exactly as T2 expects.

    Request k+1 = messages of request k + the assistant message of response k +
    record["new"], with the bookkeeping that rules R0 and R3-R5 predict: the
    billing line in system[0], diagnostics.previous_message_id and
    data_flow.previous_message_ids. With markers=True every request carries a
    cache_control marker on the last block of its last message.

    With threads=True the requests are shaped as Claude Code shapes them in a
    tool loop (F-067, rules R6 and R7): a record whose new content starts with
    tool results is a continue request, which carries that new content alone;
    every other record is a create request with the whole conversation.
    """
    run = tmp_path / "run"
    messages, flows, cli, earlier_ids, edges = [], [], {}, [], []
    for k, record in enumerate(records):
        messages = messages + copy.deepcopy(record["new"])
        edges = edges + [edge(i) for i in result_ids(record["new"])]
        prompt_id = f"prompt-of-step-{record['step']}"
        billing = {"cc_version": "9.9.9.abc", "cc_entrypoint": "sdk-cli", "cch": f"{0xabc00 + k:05x}"}
        if k:
            billing["cc_prev_req"] = f"req_test{k}"
        billing |= {"cc_prompt_id": prompt_id, "cc_turn_origin": "cli", "cc_prompt_index": "0", "cc_turn_index": str(k)}
        request = {
            "model": "claude-test", "max_tokens": 100, "stream": True, "metadata": {"user_id": USER_ID_JSON},
            "system": [{"type": "text", "text": billing_line(billing)}, {"type": "text", "text": BODY_SENTINEL}],
            "messages": copy.deepcopy(messages),
            "tools": [{"name": "Read", "description": "read", "input_schema": {}},
                      {"name": "Write", "description": "write", "input_schema": {}}],
            "thinking": {"type": "adaptive"},
            "data_flow": {"session": {"type": "claude_code_session", "id": SESSION_ID},
                          "previous_message_ids": earlier_ids[-1:], "complete": True},
            "diagnostics": {"previous_message_id": earlier_ids[-1] if earlier_ids else None},
        }
        if threads:
            request["thread"] = {"type": "create"}
            request["data_flow"]["edges"] = copy.deepcopy(edges)
            if result_ids(record["new"][:1]):
                del request["tools"]
                request |= {"thread": {"type": "continue", "previous_message_id": earlier_ids[-1]},
                            "messages": copy.deepcopy(record["new"]), "system": request["system"][:1]}
                request["data_flow"]["edges"] = [edge(i) for i in result_ids(record["new"])]
        if markers:
            request["messages"][-1]["content"][-1]["cache_control"] = {"type": "ephemeral"}
        message_id = f"msg_test{k + 1}"
        earlier_ids.append(message_id)
        flow = make_flow("api.anthropic.com", "POST", "/v1/messages?beta=true",
                         json.dumps(request).encode(), "text/event-stream")
        flow.request.headers["x-claude-code-prompt-id"] = prompt_id
        flow.response.headers["request-id"] = f"req_test{k + 1}"
        flow.request.timestamp_start = T0 + 100 * record["step"] + 10 + k
        flow.response.raw_content = sse(*events_for(message_id, record["blocks"]))
        flows.append(flow)
        messages = messages + [{"role": "assistant", "content": copy.deepcopy(record["blocks"])}]

        step = cli.setdefault(record["step"], {"assistant": [], "text": "", "output_tokens": 0, "records": 0})
        # the CLI reports every tool result as a user event of its own
        step["assistant"] += [{"type": "user", "message": {"role": "user", "content": [block]}}
                              for message in record["new"] if isinstance(message["content"], list)
                              for block in message["content"] if block.get("type") == "tool_result"]
        step["assistant"] += [{"type": "assistant", "message": {"id": message_id, "content": [block],
                                                               "usage": USAGE_START}} for block in record["blocks"]]
        step["text"] = "".join(b["text"] for b in record["blocks"] if b["type"] == "text")
        step["records"] += 1

    write_flows_to(run, flows)
    (run / "mitmdump.log").write_text(ROUTINE_LOG)
    for n, step in cli.items():
        usage = {k: v * step["records"] for k, v in USAGE_FINAL.items()}
        events = [{"type": "system", "subtype": "init", "session_id": "SENTINEL-SESSION"}, *step["assistant"],
                  {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
                   "result": step["text"], "usage": usage}]
        (run / "cli_output" / f"{n:02d}").mkdir(parents=True)
        (run / "cli_output" / f"{n:02d}" / "stdout.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "synthetic", "auth_kind": "oauth", "profile": "clean", **(manifest_extra or NAMED),
        "steps": [step_window(n) for n in sorted(cli)], "claude_env_names": ["HOME", "PATH"],
    }))
    return run


def write_flows_to(run, flows) -> None:
    run.mkdir(parents=True, exist_ok=True)
    write_flows(run, flows)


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
