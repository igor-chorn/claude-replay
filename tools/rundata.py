"""Shared reading of the dump of a run directory: flow classes, records, steps, chains, T2.

Used by tools/inventory, tools/extract and tools/verify, the tools that read flows.mitm. The dump
is the source of truth; everything computed here is derived from it. What needs no mitmproxy
lives in streams.py and extracted.py and is re-exported from here.
"""

import collections
import copy
import datetime
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from mitmproxy import http
from mitmproxy import io as mitm_io
from mitmproxy.net import encoding

from extracted import FORMAT_VERSION, REPLAYED_HEADERS, load_manifest  # noqa: F401
from streams import (  # noqa: F401
    KNOWN_BLOCK_TYPES, KNOWN_DELTA_TYPES, KNOWN_SSE_EVENTS, StreamError, analyse_response, assemble, gunzip,
    message_text, parse_sse, sha256,
)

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

def decompress(body: bytes, content_encoding: str) -> bytes:
    """Strict decoding: mitmproxy's own gzip decoder returns partial data for a truncated stream."""
    if content_encoding != "gzip":
        return encoding.decode(body, content_encoding)
    return gunzip(body)

def usage_numbers(usage) -> dict:
    if not isinstance(usage, dict):
        return {}
    return {k: usage[k] for k in USAGE_FIELDS if isinstance(usage.get(k), int)}

def content_sha256(value) -> str:
    """sha256 of a parsed JSON value, the same for every spelling of the same value."""
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


def tool_results(messages) -> list[dict]:
    """The tool_result blocks of a list of messages: the tool_use id each answers and the sha256 of its content."""
    found = []
    for message in messages or []:
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                found.append({"tool_use_id": block.get("tool_use_id"),
                              "content_sha256": content_sha256(block.get("content"))})
    return found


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
    empty = {"messages": {}, "results": [], "session_ids": set(), "tool_results": []}
    for path in sorted(run_dir.glob("steps/*/stdout.jsonl")):
        step = path.parent.name
        per_step = cli["steps"].setdefault(int(step), copy.deepcopy(empty))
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
            elif kind == "user":
                per_step["tool_results"] += tool_results([ev.get("message")])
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


def load_flows(run_dir: Path) -> list:
    with open(run_dir / "flows.mitm", "rb") as f:
        return list(mitm_io.FlowReader(f).stream())


def flow_class(flow) -> str:
    if not isinstance(flow, http.HTTPFlow):
        return "UNKNOWN"
    return classify(flow.request.method, flow.request.pretty_host, flow.request.path)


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
                            resp.headers.get("content-encoding", ""), resp.raw_content or b"", decode=decompress)
    errors += out.pop("response_errors")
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
    """Put records into chains, order them, set record["chain"] and record["position"].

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


THREAD_KINDS = ("create", "continue")


def request_kind(request) -> str | None:
    """create: the request carries the whole conversation; continue: it continues a thread kept by the
    server and carries only the new messages (F-067). A request without the key thread carries the
    whole conversation too. None: thread says something else."""
    if not isinstance(request, dict):
        return None
    if "thread" not in request:
        return "create"
    kind = request["thread"].get("type") if isinstance(request["thread"], dict) else None
    return kind if kind in THREAD_KINDS else None


def set_kinds(records: list[dict], chains: list[dict]) -> None:
    """record["kind"], and record["conversation"]: the numbers of the records whose requests together
    hold the conversation this request is about — a create request alone, a continue request with the
    create request it follows and the continue requests in between. None where the log does not say."""
    for record in records:
        record["kind"], record["conversation"] = request_kind(record["request"]), None
    for chain in chains:
        thread = []
        for record in chain["records"]:
            if record["kind"] == "create":
                thread = [record["number"]]
            elif record["kind"] == "continue" and thread:
                thread.append(record["number"])
            else:
                thread = []
            record["conversation"] = list(thread) or None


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
    set_kinds(records, chains)
    return {"manifest": manifest, "flows": flows, "cli": cli, "cli_problems": cli_problems, "records": records,
            "chains": chains, "chain_errors": chain_errors}


# ---- the extract: what tools/extract writes and tools/verify compares with the dump ----

def auth_kind_of(header_names) -> str:
    """The kind of credential a request carried, from the names of its headers alone."""
    names = frozenset(name.lower() for name in header_names) & {"x-api-key", "authorization"}
    return {frozenset({"x-api-key"}): "api_key", frozenset({"authorization"}): "oauth"}.get(names, "unknown")


def json_document(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode()


def message_document(record: dict) -> bytes | None:
    """The bytes of NNN.message.json: the assembled message and the hashes of what it came from."""
    if record["message"] is None:
        return None
    return json_document(record["message"] | {"flow": record["flow"], "derived_from": {
        "response_raw_sha256": sha256(record["raw"]),
        "response_sse_sha256": sha256(record["decoded"]) if record["is_stream"] else None}})


def index_entry(record: dict) -> dict:
    """The entry of one inference record in extract/index.json. Everything in it follows from the dump,
    so tools/verify can build it again and compare."""
    request, raw, message = record["flow_obj"].request, record["raw"], record["message"]
    stem = f"{record['flow']:03d}"
    files = {"request": f"{stem}.request.json", "request_meta": f"{stem}.request.meta.json"}
    if record["decoded"] is not None and not record["is_stream"]:
        files["response_body"] = f"{stem}.response.body"
    if record["is_stream"]:
        files["response_sse"] = f"{stem}.response.sse"
    if record["events"] is not None:
        files["response_events"] = f"{stem}.response.events.jsonl"
    document = message_document(record)
    if document is not None:
        files["message"] = f"{stem}.message.json"
    return {
        "flow": record["flow"],
        "flow_id": record["flow_obj"].id,
        "record": record["number"],
        "step": record["step"],
        "chain": record["chain"],
        "position": record["position"],
        "chain_key": {
            "session_id": request.headers.get("x-claude-code-session-id"),
            "agent_id": request.headers.get("x-claude-code-agent-id"),
            "request_class": record["request_class"],
        },
        "method": request.method,
        "path": request.path,
        "replay_headers": [[name, value] for name in REPLAYED_HEADERS for value in request.headers.get_all(name)],
        "auth_kind": auth_kind_of(request.headers.keys()),
        "request_timestamp": request.timestamp_start,
        "request_model": record["request"].get("model") if isinstance(record["request"], dict) else None,
        "kind": record["kind"],
        "conversation": record["conversation"],
        "request_bytes": len(record["request_raw"]),
        "request_sha256": sha256(record["request_raw"]),
        "status": record["status"],
        "response_encoding": record["encoding"] or None,
        "response_raw_bytes": len(raw) if raw is not None else None,
        "response_raw_sha256": sha256(raw) if raw is not None else None,
        "response_sse_sha256": sha256(record["decoded"]) if record["is_stream"] else None,
        "message_sha256": sha256(document) if document is not None else None,
        "message_id": message["id"] if message is not None else None,
        "model": message["model"] if message is not None else None,
        "stop_reason": message["stop_reason"] if message is not None else None,
        "complete": message["complete"] if message is not None else False,
        "files": files,
        "errors": list(record["errors"]),
    }


def build_index(run: dict, dump_sha256: str) -> dict:
    """extract/index.json for the result of analyse_run, as plain JSON values."""
    chains = [{"id": c["id"], "session_id": c["session_id"], "agent_id": c["agent_id"],
               "request_class": c["request_class"], "flows": [r["flow"] for r in c["records"]],
               "records": [r["number"] for r in c["records"]], "steps": [r["step"] for r in c["records"]]}
              for c in run["chains"]]
    index = {"format_version": FORMAT_VERSION, "dump_sha256": dump_sha256,
             "inference": [index_entry(record) for record in run["records"]],
             "chains": chains, "chain_errors": run["chain_errors"]}
    return json.loads(json.dumps(index))


# ---- T2: every request of a chain against what the log before it predicts ----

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
            "sha256": content_sha256(value)}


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


# Rules R0 and R2-R7 of the allow-list in docs/PLAN.md. R2 is an equivalence.
# R0 and R3-R5 are checks: the value may change, but only to the value the log
# predicts. R0 covers the first record of a chain, R3-R5 every following one.
# R5, and the data_flow condition of R0, apply to a chain whose requests carry
# data_flow (subscription login); a chain recorded with the API key has none (F-042).
# R6 and R7 say what a whole request must be: R7 a create request, R6 a continue request.
BILLING_HEADER = "x-anthropic-billing-header"
BILLING_PREDICTED = {"cc_prompt_id", "cc_prev_req", "cc_turn_index", "cch"}
R2_BLOCK_KEYS = {"type", "text", "cache_control"}
R2_PATH = re.compile(r"messages\[(\d+)\]\.content")
RULE_PATHS = {"R3": "system[0].text", "R4": "diagnostics.previous_message_id",
              "R5": "data_flow.previous_message_ids"}
EDGES_PATH = "data_flow.edges"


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
    as it must. Also the chain-wide conditions: data_flow, and thread, in every request or in none."""
    request = records[0]["request"]
    if request is None:
        return ["the request body is not valid JSON"]
    problems = []
    carrying = data_flow_count(records)
    if carrying not in (0, len(records)):
        problems.append(f"data_flow is in {carrying} of the {len(records)} requests of the chain, "
                        f"not in all or in none")
    threads = sum(isinstance(r["request"], dict) and "thread" in r["request"] for r in records)
    if threads not in (0, len(records)):
        problems.append(f"thread is in {threads} of the {len(records)} requests of the chain, not in all or in none")
    if records[0]["kind"] != "create":
        problems.append("the first request is not a create request: thread.type is "
                        + ("continue" if records[0]["kind"] == "continue" else "neither create nor continue"))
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


def _edges(request: dict):
    data_flow = request.get("data_flow")
    return data_flow.get("edges", MISSING) if isinstance(data_flow, dict) else MISSING


def _tool_use_ids(message: dict) -> list:
    return [block.get("id") for block in message["content"] if block.get("type") == "tool_use"]


def _describe_messages(messages) -> list[dict]:
    """Role and block types of messages, for the row of a pair: never their content."""
    out = []
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else None
        blocks = collections.Counter(str(x.get("type")) if isinstance(x, dict) else "?" for x in content) \
            if isinstance(content, list) else {"(string content)": 1}
        out.append({"role": message.get("role") if isinstance(message, dict) else None, "blocks": dict(blocks)})
    return out


def _r6_problems(previous: dict, following: dict, with_edges: bool) -> dict[str, list[str]]:
    """R6, the parts of a continue request it words, by top-level path: what is wrong with each."""
    request = following["request"]
    expected_ids = _tool_use_ids(previous["message"])
    problems = {"thread": [], "messages": [], "system": [], "tools": []}

    thread = request.get("thread")
    if thread.get("previous_message_id", MISSING) is MISSING:
        problems["thread"].append("previous_message_id is missing")
    elif thread["previous_message_id"] != previous["message"]["id"]:
        problems["thread"].append("previous_message_id is not the message id of the previous response")
    extra = sorted(set(thread) - {"type", "previous_message_id"})
    if extra:
        problems["thread"].append(f"it has a key besides type and previous_message_id: {', '.join(extra)}")

    messages = request.get("messages")
    first = messages[0] if isinstance(messages, list) and messages else None
    blocks = first.get("content") if isinstance(first, dict) else None
    sent_ids = None
    if not isinstance(first, dict) or first.get("role") != "user" or not isinstance(blocks, list) or not blocks \
            or any(not isinstance(b, dict) or b.get("type") != "tool_result" for b in blocks):
        problems["messages"].append("the first message is not a user message of tool_result blocks only")
    else:
        sent_ids = [block.get("tool_use_id") for block in blocks]
        unknown = [n for n, sent in enumerate(sent_ids) if sent not in expected_ids]
        if unknown:
            problems["messages"].append(f"{len(unknown)} tool_result block(s) name a tool_use id that the previous "
                                        f"response does not have")
        if len(sent_ids) != len(expected_ids):
            problems["messages"].append(f"{len(sent_ids)} tool_result block(s) for the {len(expected_ids)} tool_use "
                                        f"block(s) of the previous response")
        elif not unknown and sent_ids != expected_ids:
            problems["messages"].append("the tool_result blocks are not in the order of the tool_use blocks, or one "
                                        "of them comes twice")
        for index, message in enumerate(messages[1:], start=1):
            role = message.get("role") if isinstance(message, dict) else None
            if role != "system":
                problems["messages"].append(f"messages[{index}] is a {role} message: only system-role messages "
                                            f"may follow the tool results")

    system = request.get("system")
    if not isinstance(system, list) or len(system) != 1:
        size = f"{len(system)} blocks" if isinstance(system, list) else "no list of blocks"
        problems["system"].append(f"it has {size}, not the billing line alone")
    if "tools" in request:
        problems["tools"].append("it is present")
    if with_edges:
        edges = _edges(request)
        named = [edge.get("trigger", {}).get("tool_use_id") if isinstance(edge, dict)
                 and isinstance(edge.get("trigger"), dict) else None for edge in edges] \
            if isinstance(edges, list) else None
        problems[EDGES_PATH] = [] if sent_ids is not None and named == sent_ids else [
            "it does not have one entry per tool result, with the tool_use ids of the results in order"]
    return problems


def _under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "[") or path.startswith(root + ".")


def compare_pair(records: list[dict], position: int) -> dict:
    """T2 for records[position], a record of a chain that is not its first, against the log before it.

    A create request (R7): its messages start with the conversation rebuilt from the log — the
    messages of the previous create request, then for each continue request since then the assistant
    message assembled from the response before it and that request's messages, then the assistant
    message assembled from the last response — followed by new content only; system, tools and the
    other keys equal those of the previous create request. A continue request (R6): the increment its
    predecessor calls for; every key R6 does not word equals that of the create request it follows.
    R3-R5 compare with the previous record in both cases. Each difference is tagged with the rule
    that covers it ("rule"), or names the rule it breaks ("violates"), or neither.
    """
    previous, following = records[position - 1], records[position]
    first = position == 1
    r5_applies = data_flow_count(records) > 0
    kind = following["kind"]
    result = {"flows": [previous["flow"], following["flow"]], "steps": [previous["step"], following["step"]],
              "kinds": [previous["kind"], kind], "checked_by": {"create": "R7", "continue": "R6"}.get(kind),
              "differences": [], "rules": collections.Counter(), "tail": [], "prefix_messages": None,
              "prefix_stops_at": None, "rebuilt_from": None, "reference_flow": None, "problem": None,
              "r5_applies": r5_applies}
    if previous["request"] is None or following["request"] is None:
        result["problem"] = "a request body is not valid JSON"
        return result
    if kind is None:
        result["problem"] = f"thread.type of flow {following['flow']} is neither create nor continue"
        return result
    creates = [i for i in range(position) if records[i]["kind"] == "create"]
    if not creates:
        result["problem"] = "no create request before it in the chain"
        return result
    since = records[creates[-1]:position]
    reference = since[0]
    result["reference_flow"] = reference["flow"]
    for record in since:
        if record["request"] is None:
            result["problem"] = "a request body is not valid JSON"
        elif record is not reference and record["kind"] != "continue":
            result["problem"] = f"thread.type of flow {record['flow']} is neither create nor continue"
        elif record["message"] is None or not record["message"]["complete"]:
            result["problem"] = f"the response of flow {record['flow']} could not be assembled to message_stop"
        if result["problem"]:
            return result
    a, b = reference["request"], following["request"]
    differences = []
    # (rule, path, value before, value after, problems): values that a rule predicts instead of keeping
    predicted = [("R3", RULE_PATHS["R3"], _system0_text(previous["request"]), _system0_text(b),
                  _r3_problems(previous, following, first)),
                 ("R4", RULE_PATHS["R4"], _previous_message_id(previous["request"]), _previous_message_id(b),
                  _r4_problems(previous, following)),
                 ("R5", RULE_PATHS["R5"], _previous_message_ids(previous["request"]), _previous_message_ids(b),
                  _r5_problems(previous, following) if r5_applies else [])]
    compared_plainly = [key for key in [*a, *(k for k in b if k not in a)] if key != "messages"]
    expected, from_request, actual = [], [], []

    if kind == "create":
        for record in since:
            messages = record["request"].get("messages") or []
            expected += [*messages, {"role": "assistant", "content": record["message"]["content"]}]
            from_request += [True] * len(messages) + [False]
        actual = b.get("messages") or []
        differences += diff_json(expected, actual[:len(expected)], "messages")
        result["prefix_messages"] = len(expected)
        result["rebuilt_from"] = [record["flow"] for record in since]
        result["tail"] = _describe_messages(actual[len(expected):])
        for offset, message in enumerate(actual[len(expected):]):
            if message.get("role") not in NEW_CONTENT_ROLES:
                # an assistant message nobody answered in this log: a response is missing between the two records
                differences.append({"path": f"messages[{len(expected) + offset}]", "kind": "added",
                                    "block_type": None, "before": None, "after": _describe(message),
                                    "unaccounted": True})
        if r5_applies:
            edges = []
            for record in since:
                found = _edges(record["request"])
                edges = MISSING if edges is MISSING or not isinstance(found, list) else edges + found
            predicted.append(("R7", EDGES_PATH, _edges(a), _edges(b), [] if edges == _edges(b) else [
                "it is not the edges of the previous create request followed by those of the continue "
                "requests since"]))
    else:
        problems = _r6_problems(previous, following, r5_applies)
        # R6 words these whole; the billing line in system[0] stays with R3
        compared_plainly = [key for key in compared_plainly if key not in ("thread", "tools", "system")]
        a0, b0 = ([system[0]] if isinstance(system, list) and system else MISSING
                  for system in (a.get("system"), b.get("system")))
        differences += diff_json(a0, b0, "system")
        predicted += [("R6", path, a.get(path, MISSING), b.get(path, MISSING), problems[path])
                      for path in ("thread", "messages", "system", "tools")]
        if r5_applies:
            predicted.append(("R6", EDGES_PATH, _edges(a), _edges(b), problems[EDGES_PATH]))
        result["tail"] = _describe_messages(b.get("messages") if isinstance(b.get("messages"), list) else [])

    for key in ("system", "tools"):
        if key in compared_plainly:
            differences += diff_json(a.get(key, MISSING), b.get(key, MISSING), key)
    for key in compared_plainly:
        if key not in ("system", "tools"):
            differences += diff_json(a.get(key, MISSING), b.get(key, MISSING), key)

    # take the predicted values out of the plain comparison and check them instead; of system, R6
    # words only the number of blocks, so what was compared inside system[0] stays
    absorbing = [path for _, path, *_ in predicted if path != "system"]
    differences = [d for d in differences if not any(_under(d["path"], path) for path in absorbing)]
    for rule, path, before, after, problems in predicted:
        entry = {"path": path, "kind": "changed", "block_type": "text" if rule == "R3" else None,
                 "before": _describe(before), "after": _describe(after)}
        for problem in problems:
            differences.append(entry | {"rule": None, "violates": rule, "note": problem})
        if not problems and not (type(before) is type(after) and before == after):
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
        # R2 speaks of messages that a request carried, not of an assistant message assembled from a response
        r2 = R2_PATH.fullmatch(difference["path"])
        if r2 and int(r2[1]) < len(expected) and from_request[int(r2[1])] \
                and {difference["before"]["json_type"], difference["after"]["json_type"]} == {"array", "string"}:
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
