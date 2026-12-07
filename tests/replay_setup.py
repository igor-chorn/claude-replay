"""A verified synthetic run without its dump, and a local fake API: the stage of
tools/replay_autonomous, tools/replay_verbatim and tools/compare_replay."""

import contextlib
import copy
import hashlib
import http.server
import io
import json
import subprocess
import sys
import threading
import types

import pytest

from conftest import TOOLS, load_tool
from synthetic import (
    BODY_SENTINEL, NAMED, THINKING, USAGE_START, chain_run, events_for, read_flows, results, sse, tool_use, user,
    write_flows,
)

replay_autonomous = load_tool("replay_autonomous")
replay_verbatim = load_tool("replay_verbatim")
replaying = replay_verbatim.replaying
compare_replay = load_tool("compare_replay")
# the two waits are constants of the tools; in process the tests do not sit them out
replaying.BUSY_WAIT, replaying.TIMEOUT = 0.0, 10.0
REPLAY_TOOLS = {"replay_autonomous": replay_autonomous, "replay_verbatim": replay_verbatim}
extract = load_tool("extract")
verify = load_tool("verify")

KEY = "sk-test-KEY-FILE-VALUE-0123456789"
RECORDED_CREDENTIAL = "sk-test-CREDENTIAL-SEEN-IN-THE-RECORDING"
BETA = "beta-one-2026-01-01,beta-two-2026-02-02"
# what a recording made under the subscription carries: the same, with the oauth value in the middle
OAUTH_BETA = "beta-one-2026-01-01,oauth-2025-04-20,beta-two-2026-02-02"
ORIGINAL_TEXT = "the sieve crosses out every multiple of each prime and keeps what is left"
SYSTEM_TEXT = "SYSTEM-ROLE MESSAGE: twenty words of standing instructions for the session"
RECORDS = [
    {"step": 1, "new": [user("prompt 1"), {"role": "system", "content": SYSTEM_TEXT}],
     "blocks": [{"type": "text", "text": "Hello there."}]},
    {"step": 2, "new": [user("prompt 2")], "blocks": [THINKING, {"type": "text", "text": "Second answer."}]},
    {"step": 3, "new": [user("prompt 3")], "blocks": [{"type": "text", "text": ORIGINAL_TEXT}]},
]
# a tool loop as Claude Code sends it: a create request, a continue request, a create request (F-067)
THREAD_RECORDS = [
    {"step": 1, "new": [user("prompt 1"), {"role": "system", "content": SYSTEM_TEXT}], "blocks": [tool_use(1)]},
    {"step": 1, "new": [results(1)], "blocks": [{"type": "text", "text": "Hello there."}]},
    {"step": 2, "new": [user("prompt 2")], "blocks": [{"type": "text", "text": ORIGINAL_TEXT}]},
]
# the recorded responses count 3 + 10 + 20 input tokens (synthetic.USAGE_START)
SAME_TOTAL_OTHER_SPLIT = {"input_tokens": 3, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 30}
OTHER_TOTAL = {"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 19}
ERROR_BODY = json.dumps({"type": "error", "error": {"type": "invalid_request_error",
                                                    "message": "messages.1: unexpected role"}}).encode()
BAD_REQUEST = {"status": 400, "content_type": "application/json", "body": ERROR_BODY}
MISMATCH = {"anthropic-thinking-prefix-mismatch": "position=3; detail=SENTINEL-HEADER-VALUE"}
COUNTED = ("session", "session_adapted", "strict", "adapted", "continue", "continue_adapted", "forced")
READ = {"type": "tool_use", "id": "toolu_9", "name": "Read", "input": {"file_path": "/tmp/x"}}


def marked(text) -> dict:
    """A system-role message with the cache marker, as Claude Code sends one after each prompt and
    after each batch of tool results (F-070)."""
    return {"role": "system", "content": [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]}


def say(text) -> dict:
    return {"type": "text", "text": text}


# three steps without tools, and three steps with a tool loop: what an autonomous replay follows as a script
PLAIN = [
    {"step": 1, "new": [user("prompt 1"), marked("note 1")], "blocks": [say("Recorded answer one.")]},
    {"step": 2, "new": [user("prompt 2"), marked("note 2")], "blocks": [THINKING, say("Recorded answer two.")]},
    {"step": 3, "new": [user("prompt 3"), marked("note 3")], "blocks": [say(ORIGINAL_TEXT)]},
]
LOOP = [
    {"step": 1, "new": [user("prompt 1"), marked("note 1")], "blocks": [tool_use(1, "Bash")]},
    {"step": 1, "new": [results(1), marked("note 1b")], "blocks": [say("Recorded answer one.")]},
    {"step": 2, "new": [user("prompt 2"), marked("note 2")],
     "blocks": [THINKING, tool_use(2, "Bash"), tool_use(3, "Read")]},
    {"step": 2, "new": [results(2, 3), marked("note 2b")], "blocks": [tool_use(4, "Bash")]},
    {"step": 2, "new": [results(4), marked("note 2c")], "blocks": [say("Recorded answer two.")]},
    {"step": 3, "new": [user("prompt 3"), marked("note 3")], "blocks": [say(ORIGINAL_TEXT)]},
]
OWN_THINKING = {"type": "thinking", "thinking": "My own thought.", "signature": "b3duLXNpZ25hdHVyZQ=="}


def call(n, name="Bash") -> dict:
    """A tool call of the fake API's own: its own id and its own input."""
    return {"type": "tool_use", "id": f"toolu_own{n}", "name": name, "input": {"command": f"own command {n}"}}


def answer(n, *blocks, usage=None, output=None, **more) -> dict:
    """The n-th answer of the fake API's own script, under its own message id and request id; `output`
    is the number of output tokens it reports."""
    stop = "tool_use" if any(block["type"] == "tool_use" for block in blocks) else "end_turn"
    return {"status": 200, "content_type": "text/event-stream", "request_id": f"req_own{n}",
            "body": stream(list(blocks), usage=usage, stop_reason=stop, message_id=f"msg_own{n}", output=output)} | more


NEVER_PRINTED = (ORIGINAL_TEXT, SYSTEM_TEXT, BODY_SENTINEL, "prompt 3", KEY, RECORDED_CREDENTIAL, "unexpected role",
                 "SENTINEL-HEADER-VALUE")


class _Api(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append({"path": self.path, "headers": self.headers.items(), "body": body})
        # a queue of replies for a batch, else the standing reply
        reply = self.server.replies.pop(0) if self.server.replies else self.server.reply
        self.send_response(reply["status"])
        self.send_header("Content-Type", reply["content_type"])
        self.send_header("Content-Length", str(len(reply["body"])))
        self.send_header("request-id", reply.get("request_id", "req_replay"))
        for name, value in reply.get("headers", {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(reply["body"][:len(reply["body"]) // 2] if reply.get("cut") else reply["body"])
        self.wfile.flush()
        self.close_connection = True


def stream(blocks, usage=None, stop_reason="end_turn", complete=True, extra=(), message_id="msg_replay",
           output=None) -> bytes:
    """An SSE body that assembles to `blocks`, with the given final input usage."""
    events = copy.deepcopy(events_for(message_id, blocks))
    events[0][1]["message"]["usage"] = dict(USAGE_START | (usage or {}))
    events[-2][1]["delta"]["stop_reason"] = stop_reason
    if output is not None:
        events[-2][1]["usage"]["output_tokens"] = output
    if not complete:
        events = events[:-1]
    return sse(*events, *extra)


def text_reply(text=ORIGINAL_TEXT, **kwargs) -> dict:
    return {"status": 200, "content_type": "text/event-stream; charset=utf-8",
            "body": stream([{"type": "text", "text": text}], **kwargs)}


def tool_reply(tool, text=None):
    blocks = ([{"type": "text", "text": text}] if text else []) + [tool]
    return {"status": 200, "content_type": "text/event-stream", "body": stream(blocks, stop_reason="tool_use")}


def busy_reply(status=429, kind="rate_limit_error"):
    body = json.dumps({"type": "error", "error": {"type": kind, "message": "try again later"}}).encode()
    return {"status": status, "content_type": "application/json", "body": body}


def in_process(tool: str, arguments: list[str]):
    """A replay tool run in this process: what a subprocess would give back, without its start-up."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = REPLAY_TOOLS[tool].main(arguments)
        except SystemExit as stop:
            code = stop.code
    return types.SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())


def as_program(tool: str, arguments: list[str]):
    """A tool as the user runs it. The waits are the real ones here: not for a busy API."""
    return subprocess.run([sys.executable, str(TOOLS / tool), *arguments], capture_output=True, text=True, timeout=60)


class Setup:
    """A run that was extracted and verified and then lost its dump: all that a replay tool may rely on."""

    def __init__(self, tmp_path, server, records=RECORDS, auth_kind="api_key", threads=False, shaped=False,
                 marked_results=False):
        self.server = server
        self.base = f"http://127.0.0.1:{server.server_port}"
        self.run = chain_run(tmp_path, records, manifest_extra=NAMED | {"auth_kind": auth_kind}, threads=threads)
        self.flows = read_flows(self.run)
        for flow, record in zip(self.flows, records):
            if shaped:
                # as Claude Code spells a body: compact JSON, and a system-role message that has moved
                # into the history is a string (R2)
                body = json.loads(flow.request.raw_content)
                if body.get("thread", {}).get("type") != "continue":
                    for message in body["messages"][:len(body["messages"]) - len(record["new"])]:
                        if message["role"] == "system" and isinstance(message["content"], list):
                            message["content"] = message["content"][0]["text"]
                if marked_results and body.get("thread", {}).get("type") == "continue":
                    # the request ends with tool results: the cache marker sits on the last of them (F-092)
                    body["messages"] = body["messages"][:1]
                    body["messages"][0]["content"][-1]["cache_control"] = {"type": "ephemeral"}
                flow.request.content = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
            if auth_kind == "api_key":
                del flow.request.headers["authorization"]
                flow.request.headers["x-api-key"] = RECORDED_CREDENTIAL
            else:
                flow.request.headers["authorization"] = RECORDED_CREDENTIAL
            flow.request.headers["anthropic-beta"] = BETA if auth_kind == "api_key" else OAUTH_BETA
            flow.request.headers["user-agent"] = "claude-cli/9.9.9 (external, sdk-cli)"
            flow.request.headers["x-app"] = "cli"
            flow.request.headers["x-stainless-lang"] = "js"
        self.recorded = [flow.request.raw_content for flow in self.flows]
        assert self.prepare() == 0
        self.key_file = tmp_path / "keydir" / "key"
        self.key_file.parent.mkdir()
        self.key_file.write_text(KEY + "\n")
        self.key_file.chmod(0o600)

    def prepare(self) -> int:
        """extract and verify from the dump, then remove the dump. Returns verify's exit code."""
        write_flows(self.run, self.flows)
        assert extract.main([str(self.run)]) == 0
        code = verify.main([str(self.run)])
        (self.run / "flows.mitm").unlink()
        return code

    def change_original(self, blocks, stop_reason="end_turn"):
        """Give record 3 another recorded answer, in the dump and in the CLI output, so that verify
        still passes. The index changes, so this comes after the attempts are stored."""
        self.flows[2].response.raw_content = stream(blocks, stop_reason=stop_reason, message_id="msg_test3")
        path = self.run / "cli_output" / "03" / "stdout.jsonl"
        events = [json.loads(line) for line in path.read_text().splitlines()]
        events[-1]["result"] = "".join(block["text"] for block in blocks if block["type"] == "text")
        path.write_text("".join(json.dumps(event) + "\n" for event in events))
        assert self.prepare() == 0

    def arguments(self, record, extra=(), base=None):
        """Options of tools/replay_verbatim; record is a number, or "all" for a call without --record."""
        what = [] if record == "all" else ["--record", str(record)]
        return [str(self.run), *what, "--key-file", str(self.key_file), "--base-url", base or self.base, *extra]

    def send(self, record, reply=None, *extra, base=None, replies=()):
        """tools/replay_verbatim; record is a number, or "all" for every create record of the main chain."""
        self.server.reply, self.server.replies = reply or text_reply(), list(replies)
        return in_process("replay_verbatim", self.arguments(record, extra, base))

    def store(self, record, reply=None, *extra, base=None):
        """An attempt that only has to be on disk. Returns the exit code."""
        return self.send(record, reply, *extra, base=base).returncode

    def store_damaged(self, record, reply=None, name="halve-system-message", base=None):
        """A damaged verbatim attempt as stored before 2026-12-07: a damaged body, sent and answered.
        Such attempts are no longer made; tools/compare_replay still judges them (K)."""
        code = self.store(record, reply, base=base)
        number = max(int(path.name) for path in (self.run / "replay_verbatim" / f"{record:03d}").iterdir())
        folder, meta = self.attempt(record, number)
        damaged = self.recorded[record - 1] + b" "
        (folder / "request.body").write_bytes(damaged)
        self.edit_attempt(record, number, mutation=name, request=meta["request"] | {
            "body_bytes": len(damaged), "body_sha256": hashlib.sha256(damaged).hexdigest()})
        return code

    def listing(self, tool, *extra):
        """--list of a replay tool, which needs no key."""
        self.server.reply, self.server.replies = text_reply(), []
        return in_process(tool, [str(self.run), "--list", "--base-url", self.base, *extra])

    def session(self, replies, *extra, base=None):
        """tools/replay_autonomous, the fake API answering with `replies` in order."""
        self.server.reply, self.server.replies = None, list(replies)
        return in_process("replay_autonomous", [str(self.run), "--key-file", str(self.key_file), "--base-url",
                                                base or self.base, *extra])

    def sent(self) -> list[dict]:
        """The bodies the fake API received, parsed."""
        return [json.loads(request["body"]) for request in self.server.requests]

    def session_json(self, number=1) -> dict:
        return json.loads((self.run / "replay_autonomous" / f"{number:02d}" / "session.json").read_text())

    def request_json(self, number, request):
        folder = self.run / "replay_autonomous" / f"{number:02d}" / f"{request:02d}"
        return folder, json.loads((folder / "request.json").read_text())

    def check(self):
        """tools/compare_replay as a subprocess: (CompletedProcess, rows as [id, status, reason])."""
        done = subprocess.run([sys.executable, str(TOOLS / "compare_replay"), str(self.run)],
                              capture_output=True, text=True, timeout=60)
        lines = done.stdout.splitlines()
        assert lines[0] in (f"created file {self.run / 'compare_replay.json'}",
                            f"updated file {self.run / 'compare_replay.json'}")
        rows = [line.split(maxsplit=2) for line in lines[2:]]
        for text in NEVER_PRINTED:
            assert text not in done.stdout and text not in done.stderr
        stored = json.loads((self.run / "compare_replay.json").read_text())
        assert [[c["id"], c["status"], c["reason"]] for c in stored["checks"]] == rows
        assert len({row[0] for row in rows}) == len(rows), "row ids must be unique"
        assert lines[1] == "; ".join(f"{name.replace('_', ' ')}: {stored[name]['rows']} row(s), "
                                   f"{stored[name]['failed']} FAIL" for name in COUNTED)
        return done, rows

    def details(self, row_id):
        (row,) = [c for c in json.loads((self.run / "compare_replay.json").read_text())["checks"]
                  if c["id"] == row_id]
        return row["details"]

    def attempt(self, record, attempt):
        folder = self.run / "replay_verbatim" / f"{record:03d}" / f"{attempt:02d}"
        return folder, json.loads((folder / "attempt.json").read_text())

    def edit_attempt(self, number, attempt, /, **fields):
        folder, meta = self.attempt(number, attempt)
        (folder / "attempt.json").write_text(json.dumps(meta | fields))

    def edit_json(self, name, change):
        """Rewrite a JSON file of the run through `change(document)`."""
        path = self.run / name
        document = json.loads(path.read_text())
        change(document)
        path.write_text(json.dumps(document, indent=2) + "\n")


@pytest.fixture
def api():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Api)
    server.requests, server.reply, server.replies = [], None, []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def setup(tmp_path, api):
    return Setup(tmp_path, api)


@pytest.fixture
def oauth_setup(tmp_path, api):
    return Setup(tmp_path, api, auth_kind="oauth")


@pytest.fixture
def plain(tmp_path, api):
    """Three steps without tools, recorded with the key, shaped as Claude Code shapes its bodies."""
    return Setup(tmp_path, api, records=PLAIN, shaped=True)


@pytest.fixture
def loop(tmp_path, api):
    """Three steps with a tool loop of continue requests, recorded with the key."""
    return Setup(tmp_path, api, records=LOOP, threads=True, shaped=True)


# the same loop as a model sends it that gets no system-role message after tool results
BARE_LOOP = [record | {"new": record["new"][:1]} if "tool_result" in json.dumps(record["new"][0]) else record
             for record in LOOP]


@pytest.fixture
def marked_loop(tmp_path, api):
    """A tool loop whose continue requests hold the tool results alone, the cache marker on the last
    tool_result block; the create request of the next step holds that block without the marker (R1)."""
    return Setup(tmp_path, api, records=BARE_LOOP, threads=True, shaped=True, marked_results=True)


@pytest.fixture
def oauth_loop(tmp_path, api):
    return Setup(tmp_path, api, records=LOOP, threads=True, shaped=True, auth_kind="oauth")


@pytest.fixture
def single(tmp_path, api):
    """A run of one record: the first of its chain and the last."""
    return Setup(tmp_path, api, records=RECORDS[:1])


def statuses(rows) -> list[tuple[str, str]]:
    return [(row[0], row[1]) for row in rows]
