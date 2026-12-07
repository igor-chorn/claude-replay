"""What tools/replay_autonomous and tools/replay_verbatim share (docs/PLAN.md, "Replay rules").

Reading the JSON side of a run, the gate of tools/verify and --force, the adaptation of a recording
made under the subscription, the one deliberate damage, the key, sending one request and storing
what came back, the first lines of the output, and the options both tools take. Neither tool
imports the other: what they have in common is here, and nothing else is.
"""

import argparse
import datetime
import http.client
import json
import ssl
import sys
import time
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import keyfile  # noqa: E402
from announce import announce  # noqa: E402
from extracted import (  # noqa: E402
    FORCEABLE, ExtractError, load_index, load_manifest, not_verified, read_extract_file, verify_state, verify_text,
)
from streams import SAYS_NOTHING, api_error, sha256  # noqa: E402

API_BASE = "https://api.anthropic.com"
KEY_HEADER = "x-api-key"
# a guard against a mistake, not a budget
DEFAULT_MAX_REQUESTS = 200
# seconds before a request answered with 429 or 529 is sent once more, and the socket timeout
BUSY_WAIT = 60.0
TIMEOUT = 600.0
EXIT_NOT_SENT = 3


def user_agent() -> str:
    project = tomllib.loads((TOOLS.parent / "pyproject.toml").read_text())["project"]
    return f"claude-replay/{project['version']}"


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


class Refusal(Exception):
    """Nothing is sent, and why."""


class NotVerified(Refusal):
    """Nothing is sent because tools/verify does not stand behind the extract; the message is the whole line."""


# ---- the one deliberate damage (check SK) ---------------------------------------

DAMAGE = "halve-system-message"


class DamageError(Exception):
    pass


def halve_system_message(body: dict) -> None:
    """Cut the text of the first system-role message in "messages" to its first half."""
    found = [m for m in body.get("messages") or [] if m.get("role") == "system"]
    if not found:
        raise DamageError("the request has no system-role message")
    message = found[0]
    content = message.get("content")
    if isinstance(content, str):
        holder, key = message, "content"
    elif (isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict)
          and content[0].get("type") == "text" and isinstance(content[0].get("text"), str)):
        holder, key = content[0], "text"
    else:
        raise DamageError("the first system-role message is neither a string nor one text block")
    if not holder[key]:
        raise DamageError("the first system-role message is empty")
    holder[key] = holder[key][:len(holder[key]) // 2]


# ---- adaptations: named, ordered changes to what is sent for a recording of another auth kind ----

OAUTH_BETA = "oauth-2025-04-20"


def drop_oauth_beta(headers: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], dict]:
    """Remove the value oauth-2025-04-20 from anthropic-beta; the other values keep their order."""
    out, removed = [], 0
    for name, value in headers:
        if name == "anthropic-beta":
            values = value.split(",")
            kept = [v for v in values if v.strip() != OAUTH_BETA]
            removed += len(values) - len(kept)
            if not kept:
                continue
            value = ",".join(kept)
        out.append((name, value))
    return out, {"header": "anthropic-beta", "removed_value": OAUTH_BETA, "removed": removed}


# name -> the auth kind of the recordings it is for, its steps in order, and what they do, in words
ADAPTATIONS = {"oauth-to-key": {"for": "oauth", "steps": [("drop-oauth-beta", drop_oauth_beta)],
                                "says": f"the value {OAUTH_BETA} is dropped from anthropic-beta"}}


def adaptation_of(entry: dict) -> str | None:
    """The adaptation a record is sent with ("" for a strict replay), or None if it cannot be replayed."""
    if entry["auth_kind"] == "api_key":
        return ""
    return next((name for name, a in ADAPTATIONS.items() if a["for"] == entry["auth_kind"]), None)


def request_headers(entry: dict) -> tuple[list[tuple[str, str]], str | None, list[dict] | None]:
    """What a request for this record goes out with, the key apart: the recorded headers a replay
    carries, after every step of the adaptation the recording needs, and our own user-agent. Also
    the name of that adaptation and one entry per step saying what it did; None for a strict replay."""
    headers = [(name, value) for name, value in entry["replay_headers"]]
    adaptation, changes = adaptation_of(entry) or None, None
    if adaptation:
        changes = []
        for step, change in ADAPTATIONS[adaptation]["steps"]:
            headers, done = change(headers)
            changes.append({"step": step} | done)
    headers.append(("user-agent", user_agent()))
    return headers, adaptation, changes


# ---- what may be sent -----------------------------------------------------------

def load_run(run_dir: Path) -> dict:
    manifest = load_manifest(run_dir)
    if manifest is None:
        raise Refusal(f"{run_dir / 'manifest.json'} not found")
    try:
        index, index_sha256 = load_index(run_dir)
    except ExtractError as e:
        raise Refusal(str(e)) from None
    return {"dir": run_dir, "manifest": manifest, "index": index, "index_sha256": index_sha256,
            "records": {entry["record"]: entry for entry in index["inference"]}}


def gate(run: dict, force: bool, tool: str) -> None:
    """Nothing of a run is sent unless verify passed on the extract that is present, or --force
    overrides just that. Sets run["verify"] (the state of verify now) and run["forced"]."""
    if run["manifest"].get("error"):
        raise Refusal(f"the manifest records an error, the run is not valid: {run['manifest']['error']}")
    state = verify_state(run["dir"], run["index_sha256"])
    if state["state"] != "passed" and not (force and state["state"] in FORCEABLE):
        raise NotVerified(not_verified(state, tool, "replay", "send"))
    run["verify"], run["forced"] = state, state["state"] != "passed"


def record_problem(run: dict, entry: dict) -> str | None:
    """Why this record may not be sent in any form, or None."""
    number, kind = entry["record"], entry["auth_kind"]
    if kind != run["manifest"].get("auth_kind"):
        return (f"record {number} was recorded with auth kind {kind!r}, the manifest says "
                f"{run['manifest'].get('auth_kind')!r}")
    if adaptation_of(entry) is None:
        return f"record {number} was recorded with auth kind {kind!r}: neither the API key nor the subscription"
    if entry["method"] != "POST":
        return f"record {number} is a {entry['method']} request"
    try:
        read_extract_file(run["dir"], entry, "request", "request_sha256")
    except ExtractError as e:
        return f"record {number}: {e}"
    return None


def kind_problem(entry: dict) -> str | None:
    """Why a record whose kind the extract does not name is not sent, or None."""
    if entry["kind"] not in ("create", "continue"):
        return f"record {entry['record']}: the extract does not say whether it is a create or a continue request"
    return None


def numbered(run_dir: Path, names: tuple[str, str], *below: str) -> list[int]:
    """The numbers already used for sessions, or for the attempts of a record, under the directory
    written now and under the one written before 2026-12-04."""
    return [int(p.name) for name in names for p in run_dir.joinpath(name, *below).glob("[0-9]*") if p.name.isdigit()]


# ---- what the tools say first -----------------------------------------------------

def how_sent(run: dict) -> str:
    """ "strict" for a recording made with the key, else the adaptation every request goes out with."""
    adaptation = adaptation_of({"auth_kind": run["manifest"].get("auth_kind")})
    return f"adapted ({adaptation})" if adaptation else "strict"


def notes(run: dict) -> list[str]:
    """Whether the run is forced, and whether its requests are adapted and how."""
    lines = []
    if run["forced"]:
        lines.append(f"forced: {verify_text(run['verify'])}; what is sent is stored as forced and is no evidence")
    kind = run["manifest"].get("auth_kind")
    adaptation = adaptation_of({"auth_kind": kind})
    if adaptation:
        lines.append(f"adapted: the recording was made under the subscription (auth kind {kind}), every request "
                     f"goes out with the API key and {ADAPTATIONS[adaptation]['says']} ({adaptation}); the results "
                     f"are judged in rows of their own")
    return lines


def say_where(run: dict, name: str) -> None:
    """The first lines of a call that sends: where the output goes, then the notes."""
    announce(run["dir"] / name, "dir")
    for line in notes(run):
        print(line, flush=True)


def say_what(run: dict) -> None:
    """The first lines of --list: the run and the state of verify, then the notes. Nothing is written."""
    manifest = run["manifest"]
    print(f"run {manifest.get('run_id')}: {len(run['records'])} inference record(s); recording auth kind "
          f"{manifest.get('auth_kind')}; model asked {manifest.get('model') or 'not recorded'}; "
          f"extract format {run['index']['format_version']}")
    if not run["forced"]:
        print(f"verify: passed on this extract (index sha256 {run['index_sha256'][:12]})")
    for line in notes(run):
        print(line)


def record_line(entry: dict, stored: str) -> str:
    """One record in a listing; `stored` says what is already on disk for it."""
    return (f"{entry['record']:>6} {entry['step']} {entry['chain']} {entry['position']} {entry['kind']} "
            f"{entry['chain_key']['request_class']} {entry['request_bytes']} {entry['request_model']} "
            f"{entry['auth_kind']} {stored}")


RECORD_HEADER = "record step chain position kind class body_bytes model auth_kind"


# ---- send -----------------------------------------------------------------------

def read_key(key_file: Path) -> str:
    try:
        return keyfile.read_key(key_file)
    except keyfile.KeyFileError as e:
        raise Refusal(str(e)) from None


def post(base_url: str, method: str, path: str, headers: list[tuple[str, str]], body: bytes) -> dict:
    """One request, no retry. Returns the response as received, and the error that ended it, if any."""
    base = urlsplit(base_url)
    if base.scheme == "https":
        conn = http.client.HTTPSConnection(base.hostname, base.port, timeout=TIMEOUT,
                                           context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(base.hostname, base.port, timeout=TIMEOUT)
    out = {"response": None, "body": b"", "error": None}
    started = time.monotonic()
    try:
        # no Accept-Encoding: the body comes back as the API produced it
        conn.putrequest(method, path, skip_accept_encoding=True)
        for name, value in headers:
            conn.putheader(name, value)
        conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        response = conn.getresponse()
        out["response"] = {"status": response.status, "reason": response.reason,
                           "headers": [list(pair) for pair in response.getheaders()],
                           "headers_seconds": round(time.monotonic() - started, 3)}
        pieces = []
        try:
            while piece := response.read(65536):
                pieces.append(piece)
            if response.length:
                # a sized read returns short at a premature end instead of raising
                raise http.client.IncompleteRead(b"", response.length)
        finally:
            out["body"] = b"".join(pieces)
    except (OSError, http.client.HTTPException) as e:
        out["error"] = {"type": type(e).__name__, "message": str(e)}
    finally:
        conn.close()
    out["seconds"] = round(time.monotonic() - started, 3)
    return out


def store_response(meta_path: Path, meta: dict, result: dict) -> None:
    """What came back, written next to what was sent."""
    meta["error"] = result["error"]
    meta["seconds"] = result["seconds"]
    meta["received_at"] = utc_now()
    if result["response"] is not None:
        (meta_path.parent / "response.body").write_bytes(result["body"])
        meta["response"] = result["response"] | {"body_file": "response.body", "body_bytes": len(result["body"]),
                                                 "body_sha256": sha256(result["body"])}
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")


def outcome_of(result: dict, label: str) -> tuple[str, str]:
    """ "ok" for a 200 whose body arrived whole, "busy" for a 429 or 529, "stop" for anything else;
    and the line that says so, with the API's error type and message as they came."""
    if result["response"] is None:
        return "stop", f"{label}: no response, {result['error']['type']}: {result['error']['message']}"
    status = result["response"]["status"]
    cut = f", then {result['error']['type']}: {result['error']['message']}" if result["error"] else ""
    if status == 200:
        return ("stop" if result["error"] else "ok"), f"{label}: status 200{cut}"
    error = api_error(result["body"])
    detail = f"error {error[0]}: {error[1]}" if error else f"body of {len(result['body'])} bytes is not an API error"
    return ("busy" if status in SAYS_NOTHING and not result["error"] else "stop"), f"{label}: status {status}, {detail}{cut}"


# ---- the options both tools take ----------------------------------------------------

def add_options(ap: argparse.ArgumentParser, attempts_help: str) -> None:
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--attempts", type=int, default=1, metavar="N", help=attempts_help)
    ap.add_argument("--list", action="store_true",
                    help="print what would be sent with these options, and send nothing")
    ap.add_argument("--force", action="store_true",
                    help="send although verify has a FAIL, has not been run or is out of date; overrides nothing "
                         "else; what is sent is stored as forced and is no evidence")
    ap.add_argument("--key-file", type=Path, default=keyfile.DEFAULT_KEY_FILE, help="file holding the API key, mode 600")
    ap.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS, metavar="M",
                    help=f"a guard against a mistake: refuse what may need more than M requests, and never send "
                         f"more than M in one call, repeats included (default {DEFAULT_MAX_REQUESTS})")
    # where to send; anything but the default is for the tests
    ap.add_argument("--base-url", default=API_BASE, help=argparse.SUPPRESS)


def parse(ap: argparse.ArgumentParser, argv) -> argparse.Namespace:
    args = ap.parse_args(argv)
    if args.attempts < 1 or args.max_requests < 1:
        ap.error("--attempts and --max-requests take a positive number")
    return args


def run_tool(tool: str, work) -> int:
    """Run `work`; a refusal is one line on stderr and exit code 2."""
    try:
        return work()
    except Refusal as e:
        print(str(e) if isinstance(e, NotVerified) else f"{tool}: refused: {e}", file=sys.stderr)
        return 2
