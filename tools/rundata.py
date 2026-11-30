"""Shared reading of a run directory: flow classes, SSE parsing, message assembly.

Used by tools/inventory, tools/extract and tools/verify. The dump flows.mitm is
the source of truth; everything computed here is derived from it.
"""

import collections
import hashlib
import json
import re
import zlib
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from mitmproxy import http
from mitmproxy import io as mitm_io
from mitmproxy.net import encoding

SAFE_HEADER_VALUES = ("anthropic-version", "anthropic-beta", "content-type", "x-claude-code-request-class")

# (class, host regex, method regex, path regex) — full match, path without query.
# Only endpoints that were observed and recorded in docs/FINDINGS.md, or that
# are documented (E-1), belong here. Everything else is UNKNOWN.
API = r"api\.anthropic\.com"
RULES = [
    ("inference", API, "POST", r"/v1/messages"),
    ("count_tokens", API, "POST", r"/v1/messages/count_tokens"),
    ("telemetry", API, "POST", r"/api/event_logging/v2/batch"),
    ("telemetry", r"http-intake\.logs\.us5\.datadoghq\.com", "POST", r"/api/v2/logs"),
    ("feature_flags", API, "POST", r"/api/eval/sdk-[A-Za-z0-9]+"),
    ("client_config", API, "GET", r"/api/claude_cli/bootstrap"),
    ("client_config", API, "GET", r"/api/claude_code_penguin_mode"),
    ("client_config", API, "GET", r"/api/claude_code_grove"),
    ("client_config", API, "GET", r"/api/organizations/[^/]+/model_selector/cc"),
    ("account", API, "GET", r"/api/oauth/profile"),
    ("account", API, "GET", r"/api/oauth/account/settings"),
    ("account", API, "GET", r"/api/oauth/organizations/[^/]+/referral/eligibility"),
    ("skill_registry", API, "GET", r"/api/oauth/organizations/[^/]+/skills/list-skills"),
    ("plugin_registry", API, "GET", r"/api/oauth/organizations/[^/]+/plugins/list-plugins"),
    ("plugin_registry", API, "GET", r"/api/oauth/organizations/[^/]+/marketplaces"),
    ("mcp_registry", API, "GET", r"/v1/mcp_servers"),
    ("mcp_directory", API, "GET", r"/api/directory/server-urls"),
    ("mcp", r"mcp-proxy\.anthropic\.com", "POST", r"/v1/mcp/[^/]+"),
    ("mcp", r"api\.githubcopilot\.com", "GET|POST", r"/mcp/"),
]
# A flow of these classes without a complete response is a problem; for the
# rest (e.g. telemetry cut off when the CLI exits) it is only a note.
MUST_COMPLETE = {"inference", "count_tokens", "UNKNOWN"}
# Classes that exist only because of the user-level configuration (plugins,
# MCP servers, account skills). The clean profile must leave none of them (F-021).
CLEAN_REMOVES = {"mcp", "mcp_registry", "plugin_registry", "skill_registry"}

KNOWN_SSE_EVENTS = {
    "message_start", "content_block_start", "content_block_delta", "content_block_stop",
    "message_delta", "message_stop", "ping", "error",
}
KNOWN_BLOCK_TYPES = {"text", "thinking", "redacted_thinking", "tool_use"}
KNOWN_DELTA_TYPES = {"text_delta", "thinking_delta", "signature_delta", "input_json_delta"}
# Request side (F-007): roles of "messages" entries and types of their content blocks.
KNOWN_REQUEST_ROLES = {"user", "assistant", "system"}
KNOWN_REQUEST_BLOCK_TYPES = {"text", "tool_use", "tool_result", "thinking", "redacted_thinking", "tool_addition"}
CREDENTIAL_HEADERS = {"authorization", "x-api-key", "cookie", "proxy-authorization"}
USAGE_FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")

# mitmdump.log: lines that are expected in every run. A log record starts with
# "[time]", optionally followed by "[client address]"; the other lines are the
# flow summaries printed by mitmdump itself.
LOG_RECORD = re.compile(r"\[\d\d:\d\d:\d\d\.\d+\](\[[^\]]*\])? (.*)")
LOG_ROUTINE = re.compile(
    r"client (dis)?connect|server (dis)?connect .*|Streaming (response from|request to) \S+|"
    r"HTTP\(S\) proxy listening at \S+"
)
LOG_FLOW_SUMMARY = re.compile(r"\S+:\d+: [A-Z]+ \S+( HTTP/\S+)?|\s+<< .*")
TLS_FAILURE = re.compile(r"Client TLS handshake failed\.(?:.*? for ([^\s,]+))?")

UUID_RE = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def classify(method: str, host: str, path: str) -> str:
    path = path.split("?", 1)[0]
    for cls, host_re, rule_method, path_re in RULES:
        if re.fullmatch(rule_method, method) and re.fullmatch(host_re, host) and re.fullmatch(path_re, path):
            return cls
    return "UNKNOWN"

def sanitize_path(path: str) -> str:
    """Mask path segments and query values that could be identifiers."""
    parts = urlsplit(path)
    segs = []
    for seg in parts.path.split("/"):
        if UUID_RE.fullmatch(seg):
            seg = "<uuid>"
        elif "@" in seg or (len(seg) >= 16 and re.search(r"[0-9A-Z]", seg)):
            seg = "<id>"
        segs.append(seg)
    out = "/".join(segs)
    if parts.query:
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        out += "?" + "&".join(
            f"{k}={v}" if re.fullmatch(r"true|false|\d{1,6}", v) else f"{k}=<v>" for k, v in pairs
        )
    return out

def parse_sse(data: bytes) -> list[tuple[str, str]]:
    """Return (event, data) pairs; raises ValueError on non-UTF-8 input."""
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    events = []
    for block in text.split("\n\n"):
        name, payload, seen = "message", [], False
        for line in block.split("\n"):
            if not line or line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                name, seen = value, True
            elif field == "data":
                payload.append(value)
                seen = True
        if seen:
            events.append((name, "\n".join(payload)))
    return events

def decompress(body: bytes, content_encoding: str) -> bytes:
    """Strict decoding: mitmproxy's own gzip decoder returns partial data for a truncated stream."""
    if content_encoding != "gzip":
        return encoding.decode(body, content_encoding)
    try:
        unpacker = zlib.decompressobj(wbits=31)
        out = unpacker.decompress(body)
    except zlib.error as e:
        raise ValueError(str(e)) from None
    if not unpacker.eof or unpacker.unused_data:
        raise ValueError("gzip stream is truncated or has trailing data")
    return out

def usage_numbers(usage) -> dict:
    if not isinstance(usage, dict):
        return {}
    return {k: usage[k] for k in USAGE_FIELDS if isinstance(usage.get(k), int)}

def read_proxy_log(path: Path) -> tuple[collections.Counter, collections.Counter]:
    """TLS handshake failures per host, and every other line that is not routine."""
    tls, other = collections.Counter(), collections.Counter()
    for line in path.read_text(errors="replace").splitlines():
        record = LOG_RECORD.fullmatch(line)
        if record is None:
            if line.strip() and not LOG_FLOW_SUMMARY.fullmatch(line):
                other[line.strip()] += 1
            continue
        message = record[2]
        failure = TLS_FAILURE.match(message)
        if failure:
            tls[re.sub(r":\d+$", "", failure[1] or "?")] += 1
        elif not LOG_ROUTINE.fullmatch(message):
            other[message] += 1
    return tls, other

def read_cli(run_dir: Path, problems: list[str]) -> dict:
    """Assistant message ids/usage and result events from the saved stream-json output."""
    cli = {"types": collections.Counter(), "messages": {}, "results": []}
    for path in sorted(run_dir.glob("steps/*/stdout.jsonl")):
        step = path.parent.name
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                problems.append(f"step {step}: stdout line {n} is not JSON")
                continue
            kind = ev.get("type")
            cli["types"][f"{kind}/{ev['subtype']}" if ev.get("subtype") else str(kind)] += 1
            if kind == "assistant":
                msg = ev.get("message", {})
                cli["messages"].setdefault(msg.get("id"), []).append(usage_numbers(msg.get("usage")))
            elif kind == "result":
                cli["results"].append({
                    "step": step,
                    "subtype": ev.get("subtype"),
                    "is_error": ev.get("is_error"),
                    "num_turns": ev.get("num_turns"),
                    "result": ev.get("result"),
                    "result_chars": len(ev["result"]) if isinstance(ev.get("result"), str) else None,
                    "usage": usage_numbers(ev.get("usage")),
                })
    return cli


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_flows(run_dir: Path) -> list:
    with open(run_dir / "flows.mitm", "rb") as f:
        return list(mitm_io.FlowReader(f).stream())


def flow_class(flow) -> str:
    if not isinstance(flow, http.HTTPFlow):
        return "UNKNOWN"
    return classify(flow.request.method, flow.request.pretty_host, flow.request.path)


def load_manifest(run_dir: Path) -> dict | None:
    path = run_dir / "manifest.json"
    return json.loads(path.read_text()) if path.is_file() else None


class StreamError(Exception):
    """The stream holds something the assembler does not know or cannot place."""


def check_request_types(body: dict) -> None:
    """Raise StreamError for a role or content block type that is not on the known lists."""
    for message in body.get("messages") or []:
        role = message.get("role")
        if role not in KNOWN_REQUEST_ROLES:
            raise StreamError(f"unknown request role {role!r}")
        content = message.get("content")
        if isinstance(content, str):
            continue
        for block in content or []:
            kind = block.get("type") if isinstance(block, dict) else None
            if kind not in KNOWN_REQUEST_BLOCK_TYPES:
                raise StreamError(f"unknown request content block type {kind!r}")


def assemble(events: list[tuple[str, str]]) -> dict:
    """Assistant message from the (event, data) pairs of one SSE stream.

    Unknown event, block or delta types raise StreamError with the type name.
    A stream without message_stop, or with an error event, is returned with
    complete = False (and error set), not raised: it is a fact about the
    recording, not about our parser.
    """
    message = {"id": None, "model": None, "role": None, "content": [], "stop_reason": None,
               "stop_sequence": None, "usage": {}, "usage_message_start": {}, "complete": False, "error": None}
    partial_json: dict[int, str] = {}
    open_blocks: set[int] = set()
    started = False
    for name, payload in events:
        if name not in KNOWN_SSE_EVENTS:
            raise StreamError(f"unknown SSE event type {name!r}")
        try:
            data = json.loads(payload)
        except ValueError:
            raise StreamError(f"SSE event {name!r} has non-JSON data") from None
        if data.get("type") != name:
            raise StreamError(f"SSE event {name!r} carries data type {data.get('type')!r}")
        if name == "ping":
            continue
        if name == "error":
            message["error"] = (data.get("error") or {}).get("type") or "unknown"
            continue
        if message["complete"]:
            raise StreamError(f"SSE event {name!r} after message_stop")
        if name == "message_start":
            if started:
                raise StreamError("second message_start in one stream")
            started = True
            start = data.get("message") or {}
            for key in ("id", "model", "role", "stop_reason", "stop_sequence"):
                message[key] = start.get(key)
            if start.get("content"):
                raise StreamError("message_start already carries content blocks")
            message["usage_message_start"] = dict(start.get("usage") or {})
            message["usage"] = dict(start.get("usage") or {})
            continue
        if not started:
            raise StreamError(f"SSE event {name!r} before message_start")
        if name == "content_block_start":
            block = dict(data.get("content_block") or {})
            if block.get("type") not in KNOWN_BLOCK_TYPES:
                raise StreamError(f"unknown content block type {block.get('type')!r}")
            if data.get("index") != len(message["content"]):
                raise StreamError(f"content block index {data.get('index')!r} out of order")
            message["content"].append(block)
            open_blocks.add(data["index"])
        elif name == "content_block_delta":
            delta = data.get("delta") or {}
            kind, index = delta.get("type"), data.get("index")
            if kind not in KNOWN_DELTA_TYPES:
                raise StreamError(f"unknown delta type {kind!r}")
            if index not in open_blocks:
                raise StreamError(f"delta for content block {index!r} that is not open")
            block = message["content"][index]
            expected = {"text_delta": "text", "input_json_delta": "tool_use",
                        "thinking_delta": "thinking", "signature_delta": "thinking"}[kind]
            if block["type"] != expected:
                raise StreamError(f"delta type {kind!r} in a {block['type']!r} block")
            if kind == "text_delta":
                block["text"] = block.get("text", "") + delta.get("text", "")
            elif kind == "thinking_delta":
                block["thinking"] = block.get("thinking", "") + delta.get("thinking", "")
            elif kind == "signature_delta":
                block["signature"] = block.get("signature", "") + delta.get("signature", "")
            else:
                partial_json[index] = partial_json.get(index, "") + delta.get("partial_json", "")
        elif name == "content_block_stop":
            index = data.get("index")
            if index not in open_blocks:
                raise StreamError(f"content_block_stop for block {index!r} that is not open")
            open_blocks.discard(index)
            if partial_json.get(index):
                try:
                    message["content"][index]["input"] = json.loads(partial_json[index])
                except ValueError:
                    raise StreamError("tool_use input is not valid JSON once assembled") from None
        elif name == "message_delta":
            for key, value in (data.get("delta") or {}).items():
                message[key] = value
            message["usage"].update(data.get("usage") or {})
        elif name == "message_stop":
            if open_blocks:
                raise StreamError("message_stop while a content block is open")
            message["complete"] = True
    return message


def message_text(message: dict) -> str:
    return "".join(block.get("text", "") for block in message["content"] if block.get("type") == "text")


def analyse_inference(flow) -> dict:
    """Everything derivable from one inference flow, plus the list of what is wrong with it."""
    req, resp = flow.request, flow.response
    out = {"request_raw": req.raw_content or b"", "request": None, "request_class":
           req.headers.get("x-claude-code-request-class"), "status": resp.status_code if resp is not None else None,
           "raw": None, "encoding": None, "decoded": None, "is_stream": False, "events": None, "message": None,
           "errors": []}
    errors = out["errors"]
    if not out["request_raw"]:
        errors.append("request body is missing")
    else:
        try:
            out["request"] = json.loads(out["request_raw"])
            check_request_types(out["request"])
        except ValueError:
            errors.append("request body is not valid JSON")
        except StreamError as e:
            errors.append(str(e))
    if resp is None:
        errors.append(f"no response ({flow.error.msg if flow.error else 'incomplete'})")
        return out
    out["raw"] = resp.raw_content or b""
    out["encoding"] = resp.headers.get("content-encoding", "")
    if not out["raw"]:
        errors.append("response body is missing")
        return out
    try:
        out["decoded"] = decompress(out["raw"], out["encoding"]) if out["encoding"] else out["raw"]
    except ValueError as e:
        errors.append(f"response body does not decompress ({out['encoding']}): {e}")
        return out
    out["is_stream"] = resp.headers.get("content-type", "").startswith("text/event-stream")
    if not out["is_stream"]:
        errors.append(f"response is not an event stream (status {resp.status_code})")
        return out
    try:
        out["events"] = parse_sse(out["decoded"])
    except ValueError:
        errors.append("response stream is not UTF-8")
        return out
    try:
        out["message"] = assemble(out["events"])
    except StreamError as e:
        errors.append(str(e))
        return out
    if out["message"]["error"]:
        errors.append(f"stream carries an error event of type {out['message']['error']!r}")
    if not out["message"]["complete"]:
        errors.append("stream is incomplete: no message_stop")
    return out
