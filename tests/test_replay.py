"""tools/replay against a local fake API server: what is sent, what is stored, and the D and K rows."""

import copy
import hashlib
import http.server
import json
import subprocess
import sys
import threading
import time

import pytest

from conftest import TOOLS, free_port, load_tool
from synthetic import (
    BODY_SENTINEL, NAMED, THINKING, USAGE_START, chain_run, events_for, read_flows, sse, user, write_flows,
)

replay = load_tool("replay")

KEY = "sk-test-KEY-FILE-VALUE-0123456789"
RECORDED_KEY = "sk-test-KEY-SEEN-IN-THE-RECORDING"
BETA = "beta-one-2026-01-01,beta-two-2026-02-02"
ORIGINAL_TEXT = "the sieve crosses out every multiple of each prime and keeps what is left"
SYSTEM_TEXT = "SYSTEM-ROLE MESSAGE: twenty words of standing instructions for the session"
RECORDS = [
    {"step": 1, "new": [user("prompt 1"), {"role": "system", "content": SYSTEM_TEXT}],
     "blocks": [{"type": "text", "text": "Hello there."}]},
    {"step": 2, "new": [user("prompt 2")], "blocks": [THINKING, {"type": "text", "text": "Second answer."}]},
    {"step": 3, "new": [user("prompt 3")], "blocks": [{"type": "text", "text": ORIGINAL_TEXT}]},
]
# the recorded responses count 3 + 10 + 20 input tokens (synthetic.USAGE_START)
SAME_TOTAL_OTHER_SPLIT = {"input_tokens": 3, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 30}
OTHER_TOTAL = {"input_tokens": 3, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 19}
ERROR_BODY = json.dumps({"type": "error", "error": {"type": "invalid_request_error",
                                                    "message": "messages.1: unexpected role"}}).encode()


class _Api(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append({"path": self.path, "headers": self.headers.items(), "body": body})
        reply = self.server.reply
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


def stream(blocks, usage=None, stop_reason="end_turn", complete=True, extra=()) -> bytes:
    """An SSE body that assembles to `blocks`, with the given final input usage."""
    events = copy.deepcopy(events_for("msg_replay", blocks))
    events[0][1]["message"]["usage"] = dict(USAGE_START | (usage or {}))
    events[-2][1]["delta"]["stop_reason"] = stop_reason
    if not complete:
        events = events[:-1]
    return sse(*events, *extra)


def text_reply(text=ORIGINAL_TEXT, **kwargs) -> dict:
    return {"status": 200, "content_type": "text/event-stream; charset=utf-8",
            "body": stream([{"type": "text", "text": text}], **kwargs)}


class Setup:
    def __init__(self, tmp_path, server):
        self.server = server
        self.base = f"http://127.0.0.1:{server.server_port}"
        self.run = chain_run(tmp_path, RECORDS, manifest_extra=NAMED | {"auth_kind": "api_key"})
        flows = read_flows(self.run)
        for flow in flows:
            del flow.request.headers["authorization"]
            flow.request.headers["x-api-key"] = RECORDED_KEY
            flow.request.headers["anthropic-beta"] = BETA
            flow.request.headers["user-agent"] = "claude-cli/9.9.9 (external, sdk-cli)"
            flow.request.headers["x-app"] = "cli"
            flow.request.headers["x-stainless-lang"] = "js"
        write_flows(self.run, flows)
        self.recorded = [flow.request.raw_content for flow in flows]
        self.key_file = tmp_path / "keydir" / "key"
        self.key_file.parent.mkdir()
        self.key_file.write_text(KEY + "\n")
        self.key_file.chmod(0o600)

    def send(self, record, reply=None, *extra, base=None):
        """`replay send` as a subprocess; returns the CompletedProcess."""
        self.server.reply = reply or text_reply()
        return subprocess.run(
            [sys.executable, str(TOOLS / "replay"), "send", str(self.run), "--record", str(record),
             "--key-file", str(self.key_file), "--base-url", base or self.base, "--timeout", "10", *extra],
            capture_output=True, text=True, timeout=60)

    def store(self, record, reply=None, *extra):
        """`replay send` in-process (faster), for tests that only need the stored attempt."""
        self.server.reply = reply or text_reply()
        return replay.main(["send", str(self.run), "--record", str(record), "--key-file", str(self.key_file),
                            "--base-url", self.base, "--timeout", "10", *extra])

    def check(self):
        done = subprocess.run([sys.executable, str(TOOLS / "replay"), "check", str(self.run)],
                              capture_output=True, text=True, timeout=60)
        rows = [line.split(maxsplit=2) for line in done.stdout.splitlines()]
        for text in (ORIGINAL_TEXT, SYSTEM_TEXT, BODY_SENTINEL, "prompt 3", KEY, RECORDED_KEY, "unexpected role"):
            assert text not in done.stdout and text not in done.stderr
        stored = json.loads((self.run / "replay.json").read_text())["checks"]
        assert [[c["id"], c["status"], c["reason"]] for c in stored] == rows
        assert len({row[0] for row in rows}) == len(rows), "row ids must be unique"
        return done, rows

    def details(self, row_id):
        (row,) = [c for c in json.loads((self.run / "replay.json").read_text())["checks"] if c["id"] == row_id]
        return row["details"]

    def attempt(self, record, attempt):
        folder = self.run / "replay" / f"{record:03d}" / f"{attempt:02d}"
        return folder, json.loads((folder / "attempt.json").read_text())


@pytest.fixture
def setup(tmp_path):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Api)
    server.requests, server.reply = [], None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Setup(tmp_path, server)
    server.shutdown()
    server.server_close()


def statuses(rows) -> list[tuple[str, str]]:
    return [(row[0], row[1]) for row in rows]


# ---- send: what reaches the API --------------------------------------------------

def test_send_posts_the_recorded_body_with_three_recorded_headers(setup):
    done = setup.send(3)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == "record 3 attempt 1: status 200\n"

    (request,) = setup.server.requests
    assert request["path"] == "/v1/messages?beta=true"
    assert request["body"] == setup.recorded[2]
    headers = {name.lower(): value for name, value in request["headers"]}
    assert len(headers) == len(request["headers"])
    assert set(headers) == {"content-type", "anthropic-version", "anthropic-beta", "user-agent", "x-api-key",
                            "host", "content-length"}
    assert headers["anthropic-version"] == "2023-06-01" and headers["anthropic-beta"] == BETA
    assert headers["content-type"] == "application/json"
    assert headers["user-agent"] == replay.user_agent() and headers["user-agent"].startswith("claude-replay/0.")
    # the key of the key file, never the credential seen in the recording
    assert headers["x-api-key"] == KEY

    folder, meta = setup.attempt(3, 1)
    assert sorted(p.name for p in folder.iterdir()) == ["attempt.json", "response.body"]
    assert (folder / "response.body").read_bytes() == setup.server.reply["body"]
    assert (meta["record"], meta["attempt"], meta["flow"], meta["step"], meta["mutation"]) == (3, 1, 3, 3, None)
    assert meta["request"]["url"] == setup.base + "/v1/messages?beta=true"
    assert meta["request"]["body_sha256"] == meta["request"]["recorded_body_sha256"] \
        == hashlib.sha256(setup.recorded[2]).hexdigest()
    assert meta["request"]["headers"] == [["content-type", "application/json"], ["anthropic-version", "2023-06-01"],
                                          ["anthropic-beta", BETA], ["user-agent", replay.user_agent()],
                                          ["x-api-key", "<redacted>"]]
    assert meta["response"]["status"] == 200 and meta["error"] is None
    assert ["request-id", "req_replay"] in meta["response"]["headers"]
    assert meta["response"]["body_sha256"] == hashlib.sha256(setup.server.reply["body"]).hexdigest()
    assert meta["sent_at"] <= meta["received_at"]
    # how old the recording was: now minus the start of the original request
    started = read_flows(setup.run)[2].request.timestamp_start
    assert abs(meta["recording_age_seconds"] - (time.time() - started)) < 30


def test_send_makes_one_request_and_numbers_attempts(setup):
    assert setup.send(1, {"status": 500, "content_type": "application/json", "body": b"oops"}).returncode == 1
    assert setup.send(1).returncode == 0
    assert len(setup.server.requests) == 2  # one per call: the 500 was not retried
    assert setup.attempt(1, 1)[1]["response"]["status"] == 500
    assert setup.attempt(1, 2)[1]["response"]["status"] == 200


def no_listener(setup):
    return setup.send(2, base=f"http://127.0.0.1:{free_port()}")


@pytest.mark.parametrize("call, line, code", [
    (lambda s: s.send(2), "record 2 attempt 1: status 200\n", 0),
    (lambda s: s.send(2, {"status": 400, "content_type": "application/json", "body": ERROR_BODY}),
     "record 2 attempt 1: status 400, error invalid_request_error: messages.1: unexpected role\n", 1),
    (lambda s: s.send(2, {"status": 502, "content_type": "text/html", "body": b"<html>bad gateway</html>"}),
     "record 2 attempt 1: status 502, body of 24 bytes is not an API error\n", 1),
    (no_listener, "record 2 attempt 1: no response, ConnectionRefusedError: ", 1),
])
def test_key_is_never_stored_or_printed(setup, call, line, code):
    done = call(setup)
    assert done.returncode == code and done.stdout.startswith(line), done.stdout + done.stderr
    assert KEY not in done.stdout and KEY not in done.stderr
    for path in setup.run.rglob("*"):
        if path.is_file():
            assert KEY.encode() not in path.read_bytes(), path
    folder, meta = setup.attempt(2, 1)
    assert ["x-api-key", "<redacted>"] in meta["request"]["headers"]
    if "no response" in line:
        assert meta["response"] is None and meta["error"]["type"] == "ConnectionRefusedError"
        assert not (folder / "response.body").exists()
    else:
        assert (folder / "response.body").read_bytes() == setup.server.reply["body"]


def test_send_keeps_what_arrived_before_the_connection_broke(setup):
    reply = text_reply() | {"cut": True}
    done = setup.send(3, reply)
    assert done.returncode == 1 and "record 3 attempt 1: status 200, then IncompleteRead" in done.stdout
    folder, meta = setup.attempt(3, 1)
    assert (folder / "response.body").read_bytes() == reply["body"][:len(reply["body"]) // 2]
    assert meta["error"]["type"] == "IncompleteRead" and meta["response"]["status"] == 200


# ---- send: refusals -----------------------------------------------------------------

def refused(setup, done, complaint):
    assert done.returncode == 2 and complaint in done.stderr, done.stdout + done.stderr
    assert setup.server.requests == [] and not (setup.run / "replay").exists()
    assert KEY not in done.stdout + done.stderr


def test_send_refuses_a_recording_not_made_with_the_key(setup):
    manifest = json.loads((setup.run / "manifest.json").read_text())
    for kind in ("oauth", "unknown"):
        (setup.run / "manifest.json").write_text(json.dumps(manifest | {"auth_kind": kind}))
        refused(setup, setup.send(1), f"refused: the recording was made with auth kind '{kind}'")
    (setup.run / "manifest.json").unlink()
    refused(setup, setup.send(1), "manifest.json not found")


def test_send_refuses_a_bad_key_file(setup):
    setup.key_file.chmod(0o640)
    refused(setup, setup.send(1), "is accessible to users other than its owner (mode 640)")
    setup.key_file.chmod(0o600)
    setup.key_file.write_text("\n")
    refused(setup, setup.send(1), "is empty")
    setup.key_file.unlink()
    refused(setup, setup.send(1), "is missing or cannot be read")


def test_send_refuses_an_unknown_record_and_an_inapplicable_mutation(setup):
    refused(setup, setup.send(4), "no record 4; the run has 3 inference record(s)")
    for record in (1, 2):
        refused(setup, setup.send(record, None, "--mutation", "drop-last-exchange"),
                f"--mutation applies to the last record of the main chain only (record 3), not to record {record}")


def test_send_refuses_a_mutation_that_does_not_apply(setup):
    flows = read_flows(setup.run)
    body = json.loads(flows[2].request.raw_content)
    body["messages"] = [m for m in body["messages"] if m["role"] != "system"]
    flows[2].request.raw_content = json.dumps(body).encode()
    write_flows(setup.run, flows)
    refused(setup, setup.send(3, None, "--mutation", "halve-system-message"),
            "--mutation halve-system-message does not apply to record 3: the request has no system-role message")


# ---- mutations -----------------------------------------------------------------------

def test_drop_last_exchange_removes_one_answer_and_its_prompt(setup):
    original = json.loads(setup.recorded[2])
    mutated = json.loads(replay.mutate(setup.recorded[2], "drop-last-exchange"))
    roles = [m["role"] for m in original["messages"]]
    assert roles == ["user", "system", "assistant", "user", "assistant", "user"]
    assert mutated["messages"] == original["messages"][:3] + original["messages"][5:]
    assert mutated["messages"][-1] == original["messages"][-1]
    assert {k: v for k, v in mutated.items() if k != "messages"} == \
        {k: v for k, v in original.items() if k != "messages"}


def test_drop_last_exchange_refuses_when_the_two_messages_are_not_adjacent(setup):
    """In record 2 a system-role message sits between the first prompt and its answer."""
    original = json.loads(setup.recorded[1])
    assert [m["role"] for m in original["messages"]] == ["user", "system", "assistant", "user"]
    with pytest.raises(replay.MutationError, match="immediately before the last assistant message is not a user"):
        replay.mutate(setup.recorded[1], "drop-last-exchange")


def test_halve_system_message_takes_the_first_of_several(setup):
    original = json.loads(setup.recorded[2])
    original["messages"].insert(4, {"role": "system", "content": "a second system-role message"})
    mutated = json.loads(replay.mutate(json.dumps(original).encode(), "halve-system-message"))
    expected = copy.deepcopy(original)
    expected["messages"][1]["content"] = SYSTEM_TEXT[:len(SYSTEM_TEXT) // 2]
    assert mutated == expected


@pytest.mark.parametrize("as_block", [False, True])
def test_halve_system_message_cuts_only_that_text(setup, as_block):
    original = json.loads(setup.recorded[2])
    if as_block:
        original["messages"][1]["content"] = [{"type": "text", "text": SYSTEM_TEXT,
                                               "cache_control": {"type": "ephemeral"}}]
    mutated = json.loads(replay.mutate(json.dumps(original).encode(), "halve-system-message"))
    expected = copy.deepcopy(original)
    half = SYSTEM_TEXT[:len(SYSTEM_TEXT) // 2]
    if as_block:
        expected["messages"][1]["content"][0]["text"] = half
    else:
        expected["messages"][1]["content"] = half
    assert mutated == expected and mutated != original


def test_mutations_that_do_not_apply_raise(setup):
    body = json.loads(setup.recorded[2])
    with pytest.raises(replay.MutationError, match="no assistant message followed by a final prompt"):
        replay.mutate(setup.recorded[0], "drop-last-exchange")
    no_system = json.dumps(body | {"messages": [m for m in body["messages"] if m["role"] != "system"]}).encode()
    with pytest.raises(replay.MutationError, match="no system-role message"):
        replay.mutate(no_system, "halve-system-message")
    with pytest.raises(replay.MutationError, match="not valid JSON"):
        replay.mutate(b"{", "halve-system-message")


def test_mutation_keeps_non_ascii_text_and_stays_valid_json(setup):
    body = json.loads(setup.recorded[2])
    body["messages"][0]["content"][0]["text"] = "Привет — 你好"
    mutated = replay.mutate(json.dumps(body, ensure_ascii=False).encode(), "halve-system-message")
    assert "Привет — 你好".encode() in mutated
    assert json.loads(mutated)["messages"][0] == body["messages"][0]


def test_send_with_a_mutation_sends_and_stores_the_damaged_body(setup):
    done = setup.send(3, None, "--mutation", "halve-system-message")
    assert done.returncode == 0 and done.stdout == "record 3 attempt 1 (mutation halve-system-message): status 200\n"
    (request,) = setup.server.requests
    assert request["body"] == replay.mutate(setup.recorded[2], "halve-system-message") != setup.recorded[2]
    folder, meta = setup.attempt(3, 1)
    assert meta["mutation"] == "halve-system-message"
    assert (folder / "request.body").read_bytes() == request["body"]
    assert meta["request"]["body_sha256"] == hashlib.sha256(request["body"]).hexdigest()
    assert meta["request"]["recorded_body_sha256"] == hashlib.sha256(setup.recorded[2]).hexdigest()


# ---- check: D1 -----------------------------------------------------------------------

MISMATCH = {"anthropic-thinking-prefix-mismatch": "position=3; detail=SENTINEL-HEADER-VALUE"}


def tool_reply(tool, text=None):
    blocks = ([{"type": "text", "text": text}] if text else []) + [tool]
    return {"status": 200, "content_type": "text/event-stream", "body": stream(blocks, stop_reason="tool_use")}


def test_check_passes_on_an_accepted_replay(setup):
    assert setup.store(3) == 0
    done, rows = setup.check()
    assert done.returncode == 0, done.stdout
    assert statuses(rows) == [("D1.3.1", "PASS"), ("D2.3.1", "PASS"), ("D3.3", "SKIP"), ("D4.3", "SKIP")]
    assert rows[0][2].startswith("HTTP 200, stream of 7 events runs to message_stop, no error event, only known "
                                 "types, no anthropic-thinking-prefix-mismatch header; body sent is the recorded")
    assert rows[2][2] == "1 complete attempt(s), 2 needed"
    assert rows[3][2] == "1 attempt(s) with a text answer, 2 needed; 0 complete attempt(s) without text left out"


OVERLOADED = ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})


@pytest.mark.parametrize("reply, complaint", [
    ({"status": 400, "content_type": "application/json", "body": ERROR_BODY},
     "HTTP 400, error type invalid_request_error"),
    (text_reply(complete=False, extra=[OVERLOADED]), "stream carries an error event of type 'overloaded_error'"),
    (text_reply(complete=False), "stream is incomplete: no message_stop"),
    (text_reply() | {"cut": True}, "the connection ended with IncompleteRead"),
    (text_reply(extra=[("surprise", {"type": "surprise"})]), "unknown SSE event type 'surprise'"),
    ({"status": 200, "content_type": "application/json", "body": b"{}"}, "response is not an event stream"),
    (text_reply() | {"headers": MISMATCH},
     "the response has the header anthropic-thinking-prefix-mismatch: the API found the text before a thinking "
     "block changed"),
])
def test_d1_fails(setup, reply, complaint):
    setup.store(3, reply)
    done, rows = setup.check()
    assert done.returncode == 1
    assert statuses(rows) == [("D1.3.1", "FAIL"), ("D2.3.1", "SKIP"), ("D3.3", "SKIP"), ("D4.3", "SKIP")]
    assert complaint in rows[0][2] and rows[2][2] == "0 complete attempt(s), 2 needed"
    assert "SENTINEL-HEADER-VALUE" not in done.stdout


def test_d1_fails_without_a_response_and_for_a_tampered_store(setup):
    no_listener(setup)
    setup.store(3)
    folder, _ = setup.attempt(3, 1)
    (folder / "response.body").write_bytes(text_reply("another answer")["body"])
    done, rows = setup.check()
    assert done.returncode == 1
    assert statuses(rows)[:2] == [("D1.2.1", "FAIL"), ("D2.2.1", "SKIP")]
    assert rows[0][2].startswith("no response (ConnectionRefusedError)")
    assert rows[4][:2] == ["D1.3.1", "FAIL"] and "does not match the sha256 in attempt.json" in rows[4][2]


def test_d1_fails_when_the_body_sent_was_not_the_recorded_one(setup):
    setup.store(3)
    folder, meta = setup.attempt(3, 1)
    meta["request"]["body_sha256"] = "0" * 64
    (folder / "attempt.json").write_text(json.dumps(meta))
    done, rows = setup.check()
    assert rows[0][:2] == ["D1.3.1", "FAIL"] and "the body sent is not the recorded request body" in rows[0][2]


def test_check_without_attempts_checks_nothing(setup):
    done = subprocess.run([sys.executable, str(TOOLS / "replay"), "check", str(setup.run)],
                          capture_output=True, text=True)
    assert done.returncode == 2 and "no stored attempt" in done.stderr
    assert not (setup.run / "replay.json").exists()


def test_check_prints_the_age_of_the_recording(setup):
    setup.store(3)
    folder, meta = setup.attempt(3, 1)
    (folder / "attempt.json").write_text(json.dumps(meta | {"recording_age_seconds": 4000}))
    setup.store(3, None, "--mutation", "halve-system-message")
    folder, meta = setup.attempt(3, 2)
    (folder / "attempt.json").write_text(json.dumps(meta | {"recording_age_seconds": 86461}))
    done, rows = setup.check()
    assert rows[0][2].endswith("; recording 4000 s old (1 h 06 min)")
    assert rows[-1][0] == "K.halve-system-message.3.2"
    assert rows[-1][2].endswith("; recording 86461 s old (24 h 01 min)")
    stored = json.loads((setup.run / "replay.json").read_text())["checks"]
    assert stored[0]["recording_age_seconds"] == 4000


@pytest.mark.parametrize("status, kind", [(429, "rate_limit_error"), (529, "overloaded_error")])
def test_rate_limit_and_overload_say_nothing(setup, status, kind):
    body = json.dumps({"type": "error", "error": {"type": kind, "message": "try again later"}}).encode()
    busy = {"status": status, "content_type": "application/json", "body": body}
    assert setup.store(3, busy) == 1
    setup.store(3, busy, "--mutation", "halve-system-message")
    done, rows = setup.check()
    assert done.returncode == 0
    assert statuses(rows) == [("D1.3.1", "SKIP"), ("D2.3.1", "SKIP"), ("D3.3", "SKIP"), ("D4.3", "SKIP"),
                              ("K.halve-system-message.3.2", "SKIP")]
    for row in (rows[0], rows[4]):
        assert f"HTTP {status}, error type {kind}: the API did not process the request" in row[2]
    # the repeat that the plan allows counts as the attempt
    setup.store(3)
    done, rows = setup.check()
    assert [row for row in statuses(rows) if row[0].startswith("D1")] == [("D1.3.1", "SKIP"), ("D1.3.3", "PASS")]


# ---- check: D2 -----------------------------------------------------------------------

def test_d2_compares_totals_not_the_cache_split(setup):
    setup.store(3, text_reply(usage=SAME_TOTAL_OTHER_SPLIT))
    setup.store(3, text_reply(usage=OTHER_TOTAL))
    done, rows = setup.check()
    assert done.returncode == 1
    d2 = {row[0]: row for row in rows if row[0].startswith("D2")}
    assert d2["D2.3.1"][1:] == ["PASS", "total input tokens 33 in both; input/cache_creation/cache_read: "
                                        "original 3/10/20, replay 3/0/30"]
    assert d2["D2.3.2"][1] == "FAIL"
    assert d2["D2.3.2"][2].startswith("total input tokens differ: original 33, replay 32")


# ---- check: D3 — one row per record, more than half must decide as recorded -----------

READ = {"type": "tool_use", "id": "toolu_9", "name": "Read", "input": {"file_path": "/tmp/x"}}
RECORDED = "(stop_reason end_turn, block types ['text'], no tool call)"


def d3_row(setup, record=3):
    done, rows = setup.check()
    (row,) = [row for row in rows if row[0] == f"D3.{record}"]
    return done, row


def test_d3_three_of_three(setup):
    for _ in range(3):
        setup.store(3)
    done, row = d3_row(setup)
    assert done.returncode == 0
    assert row[1:] == ["PASS", f"3 of 3 complete attempts reproduce the recorded decision {RECORDED}; "
                               f"thinking block: original no, replays 1: no, 2: no, 3: no"]
    assert [d["same_decision"] for d in setup.details("D3.3")] == [True, True, True]


def test_d3_two_of_three_passes_and_lists_the_deviation(setup):
    setup.store(3)
    setup.store(3, tool_reply(READ, "Let me look."))
    setup.store(3)
    done, row = d3_row(setup)
    assert done.returncode == 0 and row[1] == "PASS"
    assert row[2].startswith(f"2 of 3 complete attempts reproduce the recorded decision {RECORDED}; attempt 2 "
                             f"deviates: stop_reason tool_use, block types ['text', 'tool_use'], tool Read; ")
    assert setup.details("D3.3")[1] == {
        "attempt": 2, "same_decision": False, "stop_reason": "tool_use", "block_types": ["text", "tool_use"],
        "tool_names": ["Read"], "thinking_block": False, "text_characters": 12}


def test_d3_one_of_three_fails(setup):
    setup.store(3, text_reply(stop_reason="max_tokens"))
    setup.store(3)
    setup.store(3, tool_reply(READ))
    done, row = d3_row(setup)
    assert done.returncode == 1 and row[1] == "FAIL"
    assert row[2].startswith("1 of 3 complete attempts reproduce the recorded decision")
    assert "attempt 1 deviates: stop_reason max_tokens, block types ['text'], no tool call; " in row[2]
    assert "attempt 3 deviates: stop_reason tool_use, block types ['tool_use'], tool Read; " in row[2]


def test_d3_one_of_two_fails_and_one_attempt_is_skipped(setup):
    setup.store(3)
    done, row = d3_row(setup)
    assert done.returncode == 0 and row[1:] == ["SKIP", "1 complete attempt(s), 2 needed"]
    setup.store(3, tool_reply(READ))
    done, row = d3_row(setup)
    assert done.returncode == 1 and row[1] == "FAIL"
    assert row[2].startswith("1 of 2 complete attempts reproduce the recorded decision")


def test_d3_does_not_count_an_attempt_that_failed_d1(setup):
    setup.store(3)
    setup.store(3, {"status": 400, "content_type": "application/json", "body": ERROR_BODY})
    # a deviating answer that also failed D1 (prefix mismatch) is no vote either
    setup.store(3, tool_reply(READ) | {"headers": MISMATCH})
    done, row = d3_row(setup)
    assert row[1:] == ["SKIP", "1 complete attempt(s), 2 needed"]
    setup.store(3)
    done, row = d3_row(setup)
    assert row[1] == "PASS" and row[2].startswith("2 of 2 complete attempts reproduce the recorded decision")
    assert "replays 1: no, 4: no" in row[2]


def test_d3_ignores_thinking(setup):
    # record 2 answered with a thinking block and text; the replays have none
    setup.store(2, text_reply("Another second answer."))
    setup.store(2, text_reply("Yet another second answer."))
    # record 3 answered with text only; one replay thinks first
    setup.store(3)
    setup.store(3, {"status": 200, "content_type": "text/event-stream",
                    "body": stream([THINKING, {"type": "text", "text": ORIGINAL_TEXT}])})
    done, row2 = d3_row(setup, 2)
    _, row3 = d3_row(setup, 3)
    assert done.returncode == 0 and row2[1] == row3[1] == "PASS"
    assert row2[2].endswith("thinking block: original yes, replays 1: no, 2: no")
    assert row3[2].endswith("thinking block: original no, replays 1: no, 2: yes")


def test_d3_compares_tool_name_and_input(setup):
    """The original itself is a tool call: the same call counts, other input or another tool deviates."""
    tool = {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "/tmp/x"}}
    flows = read_flows(setup.run)
    flows[2].response.raw_content = stream([tool], stop_reason="tool_use")
    write_flows(setup.run, flows)
    for block in (tool | {"id": "toolu_other"}, tool | {"input": {"file_path": "/tmp/y"}}, tool | {"name": "Write"}):
        setup.store(3, tool_reply(block))
    done, row = d3_row(setup)
    assert row[1] == "FAIL"
    assert row[2].startswith("1 of 3 complete attempts reproduce the recorded decision (stop_reason tool_use, "
                             "block types ['tool_use'], tool Read); ")
    assert "attempt 2 deviates: stop_reason tool_use, block types ['tool_use'], tool Read with other input; " in row[2]
    assert "attempt 3 deviates: stop_reason tool_use, block types ['tool_use'], tool Write; " in row[2]


# ---- check: D4 — replays with a text answer only, coarse threshold -------------------

def d4_row(setup, record=3):
    done, rows = setup.check()
    (row,) = [row for row in rows if row[0] == f"D4.{record}"]
    return done, row


def original_text(setup, text):
    """Make `text` the recorded answer of record 3."""
    flows = read_flows(setup.run)
    flows[2].response.raw_content = stream([{"type": "text", "text": text}])
    write_flows(setup.run, flows)


def test_d4_needs_two_text_answers(setup):
    setup.store(3)
    setup.store(3, tool_reply(READ))
    done, row = d4_row(setup)
    assert row[1:] == ["SKIP", "1 attempt(s) with a text answer, 2 needed; 1 complete attempt(s) without text "
                               "left out (2)"]
    setup.store(3)
    done, row = d4_row(setup)
    assert row[1] == "PASS"
    assert row[2].startswith("2 replays with text, 1 complete attempt(s) without text left out (2); (a) median "
                             "word-set similarity original-replay 1.000 >= 0.500, half the lowest replay-replay "
                             "1.000; tight (a): yes (original-replay 1.000, 1.000; replay-replay 1.000); ")
    assert setup.details("D4.3")["attempts_with_text"] == [1, 3]
    assert setup.details("D4.3")["attempts_left_out"] == [2]


def test_d4_does_not_use_an_attempt_that_failed_d1(setup):
    setup.store(3)
    setup.store(3, text_reply("something else entirely") | {"headers": MISMATCH})
    done, row = d4_row(setup)
    assert row[1:] == ["SKIP", "1 attempt(s) with a text answer, 2 needed; 0 complete attempt(s) without text "
                               "left out"]


REPLAY_WORDS = "alpha beta gamma delta"   # both replays say this: lowest replay pair 1.0, half of it 0.5


@pytest.mark.parametrize("original, median, status, sign", [
    ("alpha beta gamma delta", "1.000", "PASS", ">="),
    ("alpha beta gamma one", "0.600", "PASS", ">="),           # 3 common words of 5
    ("alpha beta gamma one two", "0.500", "PASS", ">="),       # 3 of 6: exactly at the threshold
    ("alpha beta gamma one two three", "0.429", "FAIL", "<"),  # 3 of 7: just below
])
def test_d4_threshold_is_half_the_lowest_replay_pair(setup, original, median, status, sign):
    original_text(setup, original)
    setup.store(3, text_reply(REPLAY_WORDS))
    setup.store(3, text_reply(REPLAY_WORDS))
    done, row = d4_row(setup)
    assert row[1] == status
    tight = "yes" if median == "1.000" else "no"
    assert (f"(a) median word-set similarity original-replay {median} {sign} 0.500, half the lowest replay-replay "
            f"1.000; tight (a): {tight} (") in row[2]
    assert "(b) original length" in row[2] and "inside" in row[2]
    details = setup.details("D4.3")
    assert (details["a"], details["a_tight"], details["b"]) == (status == "PASS", tight == "yes", True)


def test_d4_tight_line_differs_from_the_result_between_the_two_thresholds(setup):
    """The category A case: the median is under the lowest replay pair, but above half of it."""
    original_text(setup, "one two three four five six alpha beta gamma")
    for last in ("eight", "nine", "ten"):
        setup.store(3, text_reply(f"one two three four five six seven {last}"))
    done, row = d4_row(setup)
    assert done.returncode == 0 and row[1] == "PASS"
    assert ("3 replays with text, 0 complete attempt(s) without text left out; (a) median word-set similarity "
            "original-replay 0.545 >= 0.389, half the lowest replay-replay 0.778; tight (a): no (original-replay "
            "0.545, 0.545, 0.545; replay-replay 0.778, 0.778, 0.778); (b) original length 44 inside [18.5, 78] "
            "(replays 39, 38, 37 characters)") == row[2]
    details = setup.details("D4.3")
    assert (details["a"], details["a_tight"], details["b"]) == (True, False, True)
    assert details["replay_characters"] == [39, 38, 37] and details["original_characters"] == 44


@pytest.mark.parametrize("texts, note", [
    ([ORIGINAL_TEXT * 3] * 3, "(b) original length 73 outside [109.5, 438]"),
    ([ORIGINAL_TEXT[:30], ORIGINAL_TEXT[:32], ORIGINAL_TEXT[:36]], "(b) original length 73 outside [15, 72]"),
])
def test_d4_fails_when_the_original_length_is_outside_the_thresholds(setup, texts, note):
    for text in texts:
        setup.store(3, text_reply(text))
    done, row = d4_row(setup)
    assert done.returncode == 1 and row[1] == "FAIL" and note in row[2]


def test_word_set_similarity():
    assert replay.words("The sieve, the SIEVE: решето!") == {"the", "sieve", "решето"}
    assert replay.jaccard({"a", "b", "c"}, {"b", "c", "d"}) == 0.5
    assert replay.jaccard(set(), set()) == 1.0 and replay.jaccard({"a"}, set()) == 0.0


# ---- check: K ------------------------------------------------------------------------

ABSENT = "anthropic-thinking-prefix-mismatch header absent; recording "
PRESENT = "anthropic-thinking-prefix-mismatch header present; recording "


def test_k_rows_for_mutation_attempts(setup):
    mutation = ("--mutation", "halve-system-message")
    setup.store(3, {"status": 400, "content_type": "application/json", "body": ERROR_BODY}, *mutation)
    setup.store(3, text_reply(usage=OTHER_TOTAL), *mutation)
    setup.store(3, text_reply(usage=SAME_TOTAL_OTHER_SPLIT), *mutation)
    setup.store(3, text_reply(complete=False, extra=[OVERLOADED]), "--mutation", "drop-last-exchange")
    setup.store(3, text_reply(complete=False), "--mutation", "drop-last-exchange")
    done, rows = setup.check()
    assert done.returncode == 1
    assert statuses(rows) == [("K.halve-system-message.3.1", "PASS"), ("K.halve-system-message.3.2", "PASS"),
                              ("K.halve-system-message.3.3", "FAIL"), ("K.drop-last-exchange.3.4", "PASS"),
                              ("K.drop-last-exchange.3.5", "FAIL")]
    assert rows[0][2].startswith("rejected: HTTP 400, error type invalid_request_error; " + ABSENT)
    assert rows[1][2].startswith("accepted, total input tokens differ: original 33, damaged 32; " + ABSENT)
    assert rows[2][2].startswith("accepted with the same total input tokens (33) as the undamaged request; " + ABSENT)
    assert rows[3][2].startswith("rejected: error event of type 'overloaded_error' in the stream; " + ABSENT)
    assert "neither a rejection nor a complete stream: stream is incomplete" in rows[4][2]
    # mutation attempts are no evidence for D1-D4
    assert not [row for row in rows if row[0].startswith("D")]


def test_k_row_says_whether_the_prefix_mismatch_header_came(setup):
    """The header is reported on a K row and changes nothing about its result."""
    mutation = ("--mutation", "halve-system-message")
    setup.store(3, text_reply(usage=OTHER_TOTAL) | {"headers": MISMATCH}, *mutation)
    setup.store(3, text_reply(usage=SAME_TOTAL_OTHER_SPLIT) | {"headers": MISMATCH}, *mutation)
    done, rows = setup.check()
    assert statuses(rows) == [("K.halve-system-message.3.1", "PASS"), ("K.halve-system-message.3.2", "FAIL")]
    assert rows[0][2].startswith("accepted, total input tokens differ: original 33, damaged 32; " + PRESENT)
    assert "; " + PRESENT in rows[1][2]
    assert "SENTINEL-HEADER-VALUE" not in done.stdout


def test_k_needs_a_damaged_body_and_a_response(setup):
    setup.store(3, None, "--mutation", "halve-system-message")
    folder, meta = setup.attempt(3, 1)
    meta["request"]["body_sha256"] = meta["request"]["recorded_body_sha256"]
    (folder / "attempt.json").write_text(json.dumps(meta))
    setup.server.reply = text_reply()
    replay.main(["send", str(setup.run), "--record", "3", "--key-file", str(setup.key_file), "--base-url",
                 f"http://127.0.0.1:{free_port()}", "--mutation", "halve-system-message"])
    _, rows = setup.check()
    assert statuses(rows) == [("K.halve-system-message.3.1", "FAIL"), ("K.halve-system-message.3.2", "SKIP")]
    assert "the body sent equals the recorded request body" in rows[0][2]
    assert rows[1][2].startswith("no response (ConnectionRefusedError); recording ")


def test_plain_and_mutation_attempts_of_one_record(setup):
    setup.store(3)
    setup.store(3, text_reply(usage=OTHER_TOTAL), "--mutation", "drop-last-exchange")
    setup.store(3)
    done, rows = setup.check()
    assert done.returncode == 0
    assert statuses(rows) == [("D1.3.1", "PASS"), ("D2.3.1", "PASS"), ("D1.3.3", "PASS"), ("D2.3.3", "PASS"),
                              ("D3.3", "PASS"), ("D4.3", "PASS"), ("K.drop-last-exchange.3.2", "PASS")]
