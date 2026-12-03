"""A verified synthetic run without its dump, and a local fake API: the stage of tools/replay
and tools/compare_replay."""

import copy
import http.server
import json
import subprocess
import sys
import threading

import pytest

from conftest import TOOLS, load_tool
from synthetic import (
    BODY_SENTINEL, NAMED, THINKING, USAGE_START, chain_run, events_for, read_flows, results, sse, tool_use, user,
    write_flows,
)

replay = load_tool("replay")
compare_replay = load_tool("compare_replay")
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
READ = {"type": "tool_use", "id": "toolu_9", "name": "Read", "input": {"file_path": "/tmp/x"}}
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
        self.send_header("request-id", "req_replay")
        for name, value in reply.get("headers", {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(reply["body"][:len(reply["body"]) // 2] if reply.get("cut") else reply["body"])
        self.wfile.flush()
        self.close_connection = True


def stream(blocks, usage=None, stop_reason="end_turn", complete=True, extra=(), message_id="msg_replay") -> bytes:
    """An SSE body that assembles to `blocks`, with the given final input usage."""
    events = copy.deepcopy(events_for(message_id, blocks))
    events[0][1]["message"]["usage"] = dict(USAGE_START | (usage or {}))
    events[-2][1]["delta"]["stop_reason"] = stop_reason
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


class Setup:
    """A run that was extracted and verified and then lost its dump: all that replay may rely on."""

    def __init__(self, tmp_path, server, records=RECORDS, auth_kind="api_key", threads=False):
        self.server = server
        self.base = f"http://127.0.0.1:{server.server_port}"
        self.run = chain_run(tmp_path, records, manifest_extra=NAMED | {"auth_kind": auth_kind}, threads=threads)
        self.flows = read_flows(self.run)
        for flow in self.flows:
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
        path = self.run / "steps" / "03" / "stdout.jsonl"
        events = [json.loads(line) for line in path.read_text().splitlines()]
        events[-1]["result"] = "".join(block["text"] for block in blocks if block["type"] == "text")
        path.write_text("".join(json.dumps(event) + "\n" for event in events))
        assert self.prepare() == 0

    def arguments(self, record, extra, base=None):
        what = [] if record is None else ["--all"] if record == "all" else ["--record", str(record)]
        return [str(self.run), *what, "--key-file", str(self.key_file), "--base-url", base or self.base,
                "--timeout", "10", *extra]

    def send(self, record, reply=None, *extra, base=None, replies=()):
        """tools/replay as a subprocess; record is a number, "all", or None for the listing."""
        self.server.reply, self.server.replies = reply or text_reply(), list(replies)
        return subprocess.run([sys.executable, str(TOOLS / "replay"), *self.arguments(record, extra, base)],
                              capture_output=True, text=True, timeout=60)

    def store(self, record, reply=None, *extra, base=None):
        """An attempt on disk for any record, as tools/replay stored them before it sent first records
        only; such attempts stay on disk and tools/compare_replay still reads them. In-process."""
        self.server.reply, self.server.replies = reply or text_reply(), []
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(replay, "later_record_problem", lambda entry: None)
            return replay.main(self.arguments(record, extra, base))

    def check(self):
        """tools/compare_replay as a subprocess: (CompletedProcess, rows as [id, status, reason])."""
        done = subprocess.run([sys.executable, str(TOOLS / "compare_replay"), str(self.run)],
                              capture_output=True, text=True, timeout=60)
        rows = [line.split(maxsplit=2) for line in done.stdout.splitlines()[1:]]
        for text in NEVER_PRINTED:
            assert text not in done.stdout and text not in done.stderr
        stored = json.loads((self.run / "compare_replay.json").read_text())
        assert [[c["id"], c["status"], c["reason"]] for c in stored["checks"]] == rows
        assert len({row[0] for row in rows}) == len(rows), "row ids must be unique"
        header = done.stdout.splitlines()[0]
        assert header == (f"strict: {stored['strict']['rows']} row(s), {stored['strict']['failed']} FAIL; "
                          f"adapted: {stored['adapted']['rows']} row(s), {stored['adapted']['failed']} FAIL")
        return done, rows

    def details(self, row_id):
        (row,) = [c for c in json.loads((self.run / "compare_replay.json").read_text())["checks"]
                  if c["id"] == row_id]
        return row["details"]

    def attempt(self, record, attempt):
        folder = self.run / "replay" / f"{record:03d}" / f"{attempt:02d}"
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
def single(tmp_path, api):
    """A run of one record: the first of its chain and the last, so a mutation applies to it."""
    return Setup(tmp_path, api, records=RECORDS[:1])


def statuses(rows) -> list[tuple[str, str]]:
    return [(row[0], row[1]) for row in rows]
