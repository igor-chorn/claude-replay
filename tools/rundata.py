"""Shared reading of a run directory: flow classes, SSE parsing, message assembly.

Used by tools/inventory, tools/extract, tools/verify and tools/replay. The dump flows.mitm is
the source of truth; everything computed here is derived from it.
"""

import collections
import datetime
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
    ("telemetry", API, "POST", r"/api/claude_code/metrics"),
    ("feature_flags", API, "POST", r"/api/eval/sdk-[A-Za-z0-9]+"),
    ("client_config", API, "GET", r"/api/claude_cli/bootstrap"),
    ("client_config", API, "GET", r"/api/claude_code_penguin_mode"),
    ("client_config", API, "GET", r"/api/claude_code_grove"),
    ("client_config", API, "GET", r"/api/organizations/[^/]+/model_selector/cc"),
    ("client_config", API, "GET", r"/api/claude_code/settings"),
    ("client_config", API, "GET", r"/api/claude_code/policy_limits"),
    ("client_config", API, "GET", r"/api/claude_code/organizations/metrics_enabled"),
    ("client_config", r"downloads\.claude\.ai", "GET", r"/model-catalog/v1/catalog\.json(\.raw-sig\.json)?"),
    ("account", API, "GET", r"/api/oauth/profile"),
    ("account", API, "GET", r"/api/oauth/account/settings"),
    ("account", API, "GET", r"/api/oauth/organizations/[^/]+/referral/eligibility"),
    ("skill_registry", API, "GET", r"/api/oauth/organizations/[^/]+/skills/list-skills"),
    ("plugin_registry", API, "GET", r"/api/oauth/organizations/[^/]+/plugins/list-plugins"),
    ("plugin_registry", API, "GET", r"/api/oauth/organizations/[^/]+/marketplaces"),
    ("plugin_directory", API, "GET", r"/api/directory/plugins"),
    ("plugin_directory", r"downloads\.claude\.ai", "GET",
     r"/claude-code-releases/plugins/claude-plugins-official/latest"),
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
    """Assistant message ids/usage and result events from the saved stream-json output.

    "messages" and "results" cover the whole run; "steps" holds the same per step number.
    """
    cli = {"types": collections.Counter(), "messages": {}, "results": [], "steps": {}}
    for path in sorted(run_dir.glob("steps/*/stdout.jsonl")):
        step = path.parent.name
        per_step = cli["steps"].setdefault(int(step), {"messages": {}, "results": [], "session_ids": set()})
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
            if ev.get("session_id"):
                per_step["session_ids"].add(ev["session_id"])
            if kind == "assistant":
                msg = ev.get("message", {})
                for target in (cli, per_step):
                    target["messages"].setdefault(msg.get("id"), []).append(usage_numbers(msg.get("usage")))
            elif kind == "result":
                per_step["results"].append(None)
                cli["results"].append({
                    "step": step,
                    "subtype": ev.get("subtype"),
                    "is_error": ev.get("is_error"),
                    "num_turns": ev.get("num_turns"),
                    "result": ev.get("result"),
                    "result_chars": len(ev["result"]) if isinstance(ev.get("result"), str) else None,
                    "usage": usage_numbers(ev.get("usage")),
                })
                per_step["results"][-1] = cli["results"][-1]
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
    out |= analyse_response(resp.status_code, resp.headers.get("content-type", ""),
                            resp.headers.get("content-encoding", ""), resp.raw_content or b"")
    errors += out.pop("response_errors")
    return out


def analyse_response(status: int, content_type: str, content_encoding: str, raw: bytes) -> dict:
    """An inference response body, recorded or replayed: decoded, parsed and assembled as far as it goes.

    "response_errors" lists what is wrong with it; the first problem ends the analysis.
    """
    out = {"raw": raw, "encoding": content_encoding, "decoded": None, "is_stream": False, "events": None,
           "message": None, "response_errors": []}
    errors = out["response_errors"]
    if not raw:
        errors.append("response body is missing")
        return out
    try:
        out["decoded"] = decompress(raw, content_encoding) if content_encoding else raw
    except ValueError as e:
        errors.append(f"response body does not decompress ({content_encoding}): {e}")
        return out
    out["is_stream"] = content_type.startswith("text/event-stream")
    if not out["is_stream"]:
        errors.append(f"response is not an event stream (status {status})")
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


def _epoch(iso: str) -> float:
    return datetime.datetime.fromisoformat(iso).timestamp()


def assign_steps(records: list[dict], manifest: dict | None, cli: dict) -> None:
    """Set record["step"]; a record that fits no step gets an error and step None.

    With a manifest: the step whose time window [started_at, ended_at] holds the
    start of the request. The steps of a run are separate processes that run
    one after the other, so the windows do not overlap. The message id is then
    cross-checked against the CLI output: it must not be listed by another step.
    Without a manifest (a recording made by hand): the step whose CLI output
    lists the record's message id.
    """
    windows = [(s["n"], _epoch(s["started_at"]), _epoch(s["ended_at"]))
               for s in (manifest or {}).get("steps", []) if s.get("started_at") and s.get("ended_at")]
    listed_by = collections.defaultdict(set)
    for number, step in cli["steps"].items():
        for message_id in step["messages"]:
            listed_by[message_id].add(number)
    for record in records:
        message_id = record["message"]["id"] if record["message"] else None
        if windows:
            fits = [n for n, start, end in windows if start <= record["started"] <= end]
            # a step ends at the instant the next one starts
            record["step"] = fits[0] if fits else None
            if not fits:
                record["errors"].append("belongs to no step: the request started outside every step's time window")
            elif listed_by.get(message_id, set()) - {record["step"]}:
                other = sorted(listed_by[message_id] - {record["step"]})
                record["errors"].append(f"time window says step {record['step']}, but the CLI output of step "
                                        f"{other[0]} lists its message id")
        else:
            steps = sorted(listed_by.get(message_id, ()))
            record["step"] = steps[0] if len(steps) == 1 else None
            if len(steps) != 1:
                record["errors"].append("belongs to no step: no manifest, and its message id is in the CLI output "
                                        f"of {len(steps)} steps")


def build_chains(records: list[dict]) -> tuple[list[dict], list[str]]:
    """Group records into chains, order them, set record["chain"] and record["position"].

    A chain is one conversation as the model sees it. Its key is the session id
    header, the agent id header and the request class: all three stay the same
    across --resume (F-026). Inside a chain records are ordered by the start
    time of the request. Returns (chains, errors).
    """
    chains: dict[tuple, dict] = {}
    errors = []
    for record in sorted(records, key=lambda r: r["started"]):
        key = record["chain_key"]
        if key[0] is None:
            record["chain"], record["position"] = None, None
            record["errors"].append("no x-claude-code-session-id header: cannot be placed in a chain")
            continue
        chain = chains.setdefault(key, {"id": f"c{len(chains) + 1}", "session_id": key[0], "agent_id": key[1],
                                        "request_class": key[2], "records": []})
        chain["records"].append(record)
        record["chain"], record["position"] = chain["id"], len(chain["records"])
    for chain in chains.values():
        steps = [r["step"] for r in chain["records"] if r["step"] is not None]
        for missing in sorted(set(range(min(steps, default=0), max(steps, default=-1) + 1)) - set(steps)):
            errors.append(f"chain {chain['id']} has a gap: no record in step {missing}")
    return list(chains.values()), errors


def analyse_run(run_dir: Path) -> dict:
    """Manifest, flows, CLI output and every inference record with its number, step, chain and position.

    Records are numbered from 1 in the order their requests started.
    """
    manifest = load_manifest(run_dir)
    flows = load_flows(run_dir)
    cli_problems: list[str] = []
    cli = read_cli(run_dir, cli_problems)
    records = []
    for number, flow in enumerate(flows, start=1):
        if flow_class(flow) != "inference":
            continue
        record = analyse_inference(flow)
        headers = flow.request.headers
        record |= {"flow": number, "flow_obj": flow, "started": flow.request.timestamp_start,
                   "chain_key": (headers.get("x-claude-code-session-id"), headers.get("x-claude-code-agent-id"),
                                 headers.get("x-claude-code-request-class"))}
        records.append(record)
    records.sort(key=lambda r: r["started"])
    for number, record in enumerate(records, start=1):
        record["number"] = number
    assign_steps(records, manifest, cli)
    chains, chain_errors = build_chains(records)
    return {"manifest": manifest, "flows": flows, "cli": cli, "cli_problems": cli_problems, "records": records,
            "chains": chains, "chain_errors": chain_errors}


# ---- T2: request N+1 against request N and response N ---------------------

MISSING = object()
# New content after the expected prefix may be user input (prompts, tool
# results) and injected system-role messages. An assistant message there was
# produced by a response that is not in the chain.
NEW_CONTENT_ROLES = {"user", "system"}


def _describe(value) -> dict | None:
    if value is MISSING:
        return None
    return {"json_type": {dict: "object", list: "array", str: "string", bool: "boolean", type(None): "null"}
            .get(type(value), "number"),
            "length": len(value) if isinstance(value, (str, list, dict)) else None,
            "sha256": sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())}


def diff_json(before, after, path: str, block_type=None) -> list[dict]:
    """Structural differences between two parsed JSON values; never the values themselves."""
    if isinstance(before, dict) and isinstance(before.get("type"), str):
        block_type = before["type"]
    elif isinstance(after, dict) and isinstance(after.get("type"), str):
        block_type = after["type"]
    if before is MISSING or after is MISSING:
        return [{"path": path, "kind": "added" if before is MISSING else "removed", "block_type": block_type,
                 "before": _describe(before), "after": _describe(after)}]
    if type(before) is type(after) and before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for key in [*before, *(k for k in after if k not in before)]:
            out += diff_json(before.get(key, MISSING), after.get(key, MISSING), f"{path}.{key}", block_type)
        return out
    if isinstance(before, list) and isinstance(after, list):
        out = []
        for i in range(max(len(before), len(after))):
            out += diff_json(before[i] if i < len(before) else MISSING, after[i] if i < len(after) else MISSING,
                             f"{path}[{i}]", block_type)
        return out
    entry = {"path": path, "kind": "changed", "block_type": block_type,
             "before": _describe(before), "after": _describe(after)}
    if isinstance(before, str) and isinstance(after, str):
        entry["first_difference"] = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b),
                                         min(len(before), len(after)))
    return [entry]


# Rules R0 and R2-R5 of the allow-list in docs/PLAN.md. R2 is an equivalence.
# R0 and R3-R5 are checks: the value may change, but only to the value the log
# predicts. R0 covers the first record of a chain, R3-R5 every following one.
# R5, and the data_flow condition of R0, apply to a chain whose requests carry
# data_flow (subscription login); a chain recorded with the API key has none (F-042).
BILLING_HEADER = "x-anthropic-billing-header"
BILLING_PREDICTED = {"cc_prompt_id", "cc_prev_req", "cc_turn_index", "cch"}
R2_BLOCK_KEYS = {"type", "text", "cache_control"}
R2_PATH = re.compile(r"messages\[(\d+)\]\.content")
RULE_PATHS = {"R3": "system[0].text", "R4": "diagnostics.previous_message_id",
              "R5": "data_flow.previous_message_ids"}


def parse_billing(text) -> dict | None:
    """Fields of the billing-header line 'x-anthropic-billing-header: name=value; ...', or None."""
    if not isinstance(text, str):
        return None
    head, colon, rest = text.partition(":")
    if not colon or head.strip() != BILLING_HEADER:
        return None
    fields = {}
    for part in rest.split(";"):
        if not part.strip():
            continue
        name, equals, value = part.strip().partition("=")
        if not equals or not name or name in fields:
            return None
        fields[name] = value
    return fields


def _system0_text(request: dict):
    system = request.get("system")
    if isinstance(system, list) and system and isinstance(system[0], dict):
        return system[0].get("text", MISSING)
    return MISSING


def _previous_message_id(request: dict):
    diagnostics = request.get("diagnostics")
    return diagnostics.get("previous_message_id", MISSING) if isinstance(diagnostics, dict) else MISSING


def _previous_message_ids(request: dict):
    data_flow = request.get("data_flow")
    return data_flow.get("previous_message_ids", MISSING) if isinstance(data_flow, dict) else MISSING


def data_flow_count(records: list[dict]) -> int:
    """How many requests of a chain carry the top-level key data_flow."""
    return sum(isinstance(r["request"], dict) and "data_flow" in r["request"] for r in records)


def chain_start_problems(records: list[dict]) -> list[str]:
    """R0 for the chain `records`: what its first record says about a predecessor. Empty list = nothing,
    as it must. Also the chain-wide condition: data_flow in every request or in none."""
    request = records[0]["request"]
    if request is None:
        return ["the request body is not valid JSON"]
    problems = []
    carrying = data_flow_count(records)
    if carrying not in (0, len(records)):
        problems.append(f"data_flow is in {carrying} of the {len(records)} requests of the chain, "
                        f"not in all or in none")
    billing = parse_billing(_system0_text(request))
    if billing is None:
        problems.append("system[0].text is not a billing-header line")
    elif "cc_prev_req" in billing:
        problems.append("cc_prev_req is present in the billing line")
    previous_id = _previous_message_id(request)
    if previous_id is not None:
        problems.append("diagnostics.previous_message_id is " + ("missing" if previous_id is MISSING else "not null"))
    previous_ids = _previous_message_ids(request)
    if carrying and previous_ids != []:
        problems.append("data_flow.previous_message_ids is "
                        + ("missing" if previous_ids is MISSING else "not an empty list"))
    return problems


def _r2_problem(before, after) -> str | None:
    """None if R2 makes the two spellings of a message content equal, else what breaks the rule."""
    blocks, text = (before, after) if isinstance(before, list) else (after, before)
    if not isinstance(blocks, list) or not isinstance(text, str):
        return "not an array on one side and a string on the other"
    if len(blocks) != 1 or not isinstance(blocks[0], dict) or blocks[0].get("type") != "text":
        return "the array does not hold exactly one text block"
    extra = sorted(set(blocks[0]) - R2_BLOCK_KEYS)
    if extra:
        return f"the block has a key besides type, text, cache_control: {', '.join(extra)}"
    if blocks[0].get("text") != text:
        return "the string differs from the text of the block"
    return None


def _r3_problems(previous: dict, following: dict, first: bool) -> list[str]:
    """R3: the billing-header line of request N+1 against request N and the headers of the log."""
    before = parse_billing(_system0_text(previous["request"]))
    after = parse_billing(_system0_text(following["request"]))
    problems = []
    if before is None:
        problems.append(f"system[0].text of flow {previous['flow']} is not a billing-header line")
    if after is None:
        problems.append(f"system[0].text of flow {following['flow']} is not a billing-header line")
    if problems:
        return problems

    def own_record(record, fields, label):
        prompt_id = record["flow_obj"].request.headers.get("x-claude-code-prompt-id")
        if "cc_prompt_id" not in fields:
            problems.append(f"{label}cc_prompt_id is missing")
        elif fields["cc_prompt_id"] != prompt_id:
            problems.append(f"{label}cc_prompt_id is not the x-claude-code-prompt-id header of its request")
        if not re.fullmatch(r"[0-9a-f]{5}", fields.get("cch", "")):
            problems.append(f"{label}cch is missing or not 5 hex characters")

    if first:
        label = f"first record of the chain (flow {previous['flow']}): "
        own_record(previous, before, label)
    own_record(following, after, "")

    response = previous["flow_obj"].response
    request_id = response.headers.get("request-id") if response is not None else None
    if "cc_prev_req" not in after:
        problems.append("cc_prev_req is missing")
    elif request_id is None or after["cc_prev_req"] != request_id:
        problems.append("cc_prev_req is not the request-id header of the previous response")

    turns = [fields.get("cc_turn_index", "") for fields in (before, after)]
    if not all(turn.isdigit() for turn in turns):
        problems.append("cc_turn_index is missing or not a number")
    elif int(turns[1]) < int(turns[0]):
        problems.append("cc_turn_index decreased")

    for name in sorted((set(before) | set(after)) - {"cc_prev_req"}):
        if name not in after:
            problems.append(f"field {name} removed")
        elif name not in before:
            problems.append(f"field {name} added")
        elif name not in BILLING_PREDICTED and before[name] != after[name]:
            problems.append(f"field {name} changed")
    return problems


def _r4_problems(previous: dict, following: dict) -> list[str]:
    """R4: diagnostics.previous_message_id names the response of the previous record."""
    value = _previous_message_id(following["request"])
    if value is MISSING:
        return ["it is missing"]
    if value != previous["message"]["id"]:
        return ["it is not the message id of the previous response"]
    return []


def _r5_problems(previous: dict, following: dict) -> list[str]:
    """R5: data_flow.previous_message_ids is a list of one entry, the message id of the previous response."""
    ids = _previous_message_ids(following["request"])
    if ids is MISSING:
        return ["it is missing"]
    if not isinstance(ids, list):
        return ["it is not a list"]
    if len(ids) != 1:
        return [f"it has {len(ids)} entries, not exactly one"]
    if ids[0] != previous["message"]["id"]:
        return ["its entry is not the message id of the previous response"]
    return []


def compare_pair(records: list[dict], position: int) -> dict:
    """T2 for records[position - 1] and records[position], consecutive records of one chain.

    Expected: messages(N+1) = messages(N) + assistant message assembled from
    response N + new content; system, tools and every other top-level key
    unchanged. Each difference is tagged with the allow-list rule that covers
    it ("rule"), or names the rule it breaks ("violates"), or neither.
    """
    previous, following = records[position - 1], records[position]
    first = position == 1
    r5_applies = data_flow_count(records) > 0
    result = {"flows": [previous["flow"], following["flow"]], "steps": [previous["step"], following["step"]],
              "differences": [], "rules": collections.Counter(), "tail": [], "prefix_messages": None,
              "prefix_stops_at": None, "problem": None, "r5_applies": r5_applies}
    a, b = previous["request"], following["request"]
    if a is None or b is None:
        result["problem"] = "a request body is not valid JSON"
        return result
    if previous["message"] is None or not previous["message"]["complete"]:
        result["problem"] = f"the response of flow {previous['flow']} could not be assembled to message_stop"
        return result

    from_request = a.get("messages") or []
    expected = [*from_request, {"role": "assistant", "content": previous["message"]["content"]}]
    actual = b.get("messages") or []
    differences = diff_json(expected, actual[:len(expected)], "messages")
    result["prefix_messages"] = len(expected)
    for offset, message in enumerate(actual[len(expected):]):
        content = message.get("content")
        blocks = collections.Counter(str(x.get("type")) if isinstance(x, dict) else "?" for x in content) \
            if isinstance(content, list) else {"(string content)": 1}
        result["tail"].append({"role": message.get("role"), "blocks": dict(blocks)})
        if message.get("role") not in NEW_CONTENT_ROLES:
            # an assistant message nobody answered in this log: a response is missing between the two records
            differences.append({"path": f"messages[{len(expected) + offset}]", "kind": "added", "block_type": None,
                                "before": None, "after": _describe(message), "unaccounted": True})
    for key in ("system", "tools"):
        differences += diff_json(a.get(key, MISSING), b.get(key, MISSING), key)
    for key in [*a, *(k for k in b if k not in a)]:
        if key not in ("messages", "system", "tools"):
            differences += diff_json(a.get(key, MISSING), b.get(key, MISSING), key)

    # R3-R5 govern three values: take them out of the plain comparison and check them instead.
    governed = {rule: [d for d in differences if d["path"] == path or d["path"].startswith(path + "[")]
                for rule, path in RULE_PATHS.items()}
    taken = {id(d) for entries in governed.values() for d in entries}
    differences = [d for d in differences if id(d) not in taken]
    values = {"R3": (_system0_text(a), _system0_text(b)),
              "R4": (_previous_message_id(a), _previous_message_id(b)),
              "R5": (_previous_message_ids(a), _previous_message_ids(b))}
    problems = {"R3": _r3_problems(previous, following, first),
                "R4": _r4_problems(previous, following),
                "R5": _r5_problems(previous, following) if r5_applies else []}
    for rule, path in RULE_PATHS.items():
        before, after = values[rule]
        entry = {"path": path, "kind": "changed", "block_type": "text" if rule == "R3" else None,
                 "before": _describe(before), "after": _describe(after)}
        for problem in problems[rule]:
            differences.append(entry | {"rule": None, "violates": rule, "note": problem})
        if not problems[rule] and governed[rule]:
            differences.append(entry | {"rule": rule})

    combined = expected + actual[len(expected):]
    for difference in differences:
        at = re.match(r"messages\[(\d+)\]", difference["path"])
        if at:
            message = combined[int(at[1])] if int(at[1]) < len(combined) else None
            difference["message_role"] = message.get("role") if isinstance(message, dict) else None
        if "rule" in difference:
            continue
        difference["rule"] = None
        # R2 speaks of the messages of request N, not of the assistant message assembled from response N
        r2 = R2_PATH.fullmatch(difference["path"])
        if r2 and int(r2[1]) < len(from_request) and {difference["before"]["json_type"],
                                                     difference["after"]["json_type"]} == {"array", "string"}:
            index = int(r2[1])
            problem = _r2_problem(expected[index].get("content"), actual[index].get("content"))
            if problem is None:
                difference["rule"] = "R2"
            else:
                difference |= {"violates": "R2", "note": problem}
    for difference in differences:
        if difference["rule"]:
            result["rules"][difference["rule"]] += 1
    result["differences"] = differences
    stops = [int(re.match(r"messages\[(\d+)\]", d["path"])[1])
             for d in differences if d["rule"] is None and d["path"].startswith("messages[")]
    result["prefix_stops_at"] = min(stops) if stops else None
    return result
