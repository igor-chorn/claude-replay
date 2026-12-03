"""tools/replay against a local fake API server: what it refuses, what it sends, what it stores."""

import copy
import hashlib
import json
import subprocess
import sys
import time

import pytest

from conftest import TOOLS, free_port
from replay_setup import (  # noqa: F401
    BAD_REQUEST, BETA, ERROR_BODY, KEY, OAUTH_BETA, RECORDED_CREDENTIAL, RECORDS, SYSTEM_TEXT, THREAD_RECORDS, Setup,
    api, busy_reply, oauth_setup, replay, setup, single, text_reply,
)

SENDING = "sending 1 request(s) with the API key, strict: record(s) {} x 1 attempt(s)\n"
SENT = "sent 1 of 1 request(s)\n"
NEEDS = "that needs the session replay (--session)"
LATER = "record {} is a later create request of its chain: it carries recorded answers and ids as history; " + NEEDS
CONTINUE = "record {} is a continue request: it names a message of the recorded session; " + NEEDS
LEFT_OUT = "; 2 record(s) of the main chain left out (2 create): they need the session replay"


def one(record, line) -> str:
    return SENDING.format(record) + line + SENT


# ---- only JSON: no dump, no mitmproxy -------------------------------------------------

def test_replay_works_without_the_dump(setup):
    assert not (setup.run / "flows.mitm").exists()
    done = setup.send(1)
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(setup.server.requests) == 1 and setup.server.requests[0]["body"] == setup.recorded[0]


IMPORTS = """
import runpy, sys
sys.argv = {argv!r}
try:
    runpy.run_path({tool!r}, run_name="__main__")
except SystemExit as stop:
    code = stop.code
loaded = sorted(name for name in sys.modules if name.split(".")[0] == "mitmproxy")
print("EXIT", code, "MITMPROXY", loaded)
"""


@pytest.mark.parametrize("tool, record, code", [("replay", None, 0), ("replay", 1, 0), ("compare_replay", None, 0)])
def test_no_mitmproxy_is_imported(setup, tool, record, code):
    if tool == "compare_replay":
        assert setup.store(2) == 0
        argv = [tool, str(setup.run)]
    else:
        setup.server.reply = text_reply()
        argv = [tool, *setup.arguments(record, ())]
    done = subprocess.run([sys.executable, "-c", IMPORTS.format(argv=argv, tool=str(TOOLS / tool))],
                          capture_output=True, text=True, timeout=60)
    assert done.stdout.splitlines()[-1] == f"EXIT {code} MITMPROXY []", done.stdout + done.stderr


@pytest.mark.parametrize("tool", ["replay", "compare_replay"])
def test_sources_name_neither_the_dump_nor_mitmproxy(tool):
    source = (TOOLS / tool).read_text()
    assert "flows.mitm" not in source and "mitmproxy" not in source and "rundata" not in source


# ---- the listing: sends nothing -------------------------------------------------------

def test_without_record_or_all_it_lists_and_sends_nothing(setup):
    setup.store(3)
    setup.store(3, None, "--mutation", "halve-system-message")
    setup.server.requests.clear()
    setup.key_file.unlink()   # the listing needs no key
    done = setup.send(None)
    assert done.returncode == 0, done.stdout + done.stderr
    assert setup.server.requests == []
    lines = done.stdout.splitlines()
    assert lines[0] == ("run synthetic: 3 inference record(s); recording auth kind api_key; model asked not "
                        "recorded; extract format 2")
    assert lines[1].startswith("verify: passed on this extract (index sha256 ")
    sizes = [len(body) for body in setup.recorded]
    assert lines[2] == "record chain position kind class body_bytes model auth_kind complete attempts sendable"
    # the stored attempts of records that are no longer sent stay listed
    assert lines[3:6] == [
        f"     1 c1 1 create main {sizes[0]} claude-test api_key yes [0] strict",
        f"     2 c1 2 create main {sizes[1]} claude-test api_key yes [0] no: {LATER.format(2)}",
        f"     3 c1 3 create main {sizes[2]} claude-test api_key yes [strict 1, mutation 1] no: {LATER.format(3)}"]
    assert lines[6:] == ["--all would make 1 request(s) per attempt: record(s) 1 of the main chain" + LEFT_OUT,
                         "--session would make up to 3 request(s) per session: 3 step(s) of the main chain; "
                         "0 session(s) stored", "nothing sent"]
    for text in (SYSTEM_TEXT, "prompt 3", RECORDED_CREDENTIAL):
        assert text not in done.stdout


def test_listing_of_a_subscription_recording_names_the_adaptation(oauth_setup):
    done = oauth_setup.send(None)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert "recording auth kind oauth" in lines[0]
    assert lines[3].endswith("oauth yes [0] adapted (--adapt oauth-to-key)")
    assert all(line.endswith(f"oauth yes [0] no: {LATER.format(n)}") for n, line in zip((2, 3), lines[4:6]))
    assert oauth_setup.server.requests == []


def test_listing_says_when_nothing_can_be_sent(setup):
    (setup.run / "verify.json").unlink()
    done = setup.send(None)
    assert done.returncode == 2 and setup.server.requests == []
    assert "verify: " in done.stdout and "verify.json not found: run tools/verify first" in done.stdout
    assert done.stdout.splitlines()[-1] == "nothing sent; as it stands, nothing can be sent"


# ---- refusals: nothing leaves, nothing is stored ---------------------------------------

def refused(setup, done, complaint):
    assert done.returncode == 2 and complaint in done.stderr, done.stdout + done.stderr
    assert done.stderr.startswith("replay: refused: ")
    assert setup.server.requests == [] and not (setup.run / "replay").exists()
    assert KEY not in done.stdout + done.stderr


def test_refuses_without_a_verify_result(setup):
    (setup.run / "verify.json").unlink()
    for record in (1, "all"):
        refused(setup, setup.send(record), "verify.json not found: run tools/verify first")
    (setup.run / "verify.json").write_text("{not json")
    refused(setup, setup.send(1), "verify.json is not readable: run tools/verify again")


def test_refuses_when_verify_has_a_fail(setup):
    def fail_t3(result):
        (row,) = [check for check in result["checks"] if check["id"] == "T3.2"]
        row["status"] = "FAIL"

    setup.edit_json("verify.json", fail_t3)
    for record in (1, 2, "all"):
        refused(setup, setup.send(record), "verify did not pass on this recording: FAIL in T3.2")


def test_refuses_when_verify_judged_another_index(setup):
    # the index was rewritten after verify ran: same content, other bytes
    path = setup.run / "extract" / "index.json"
    path.write_text(json.dumps(json.loads(path.read_text())))
    refused(setup, setup.send(1), "verify judged another extract/index.json than the one present")


def test_refuses_a_verify_result_that_names_no_index(setup):
    """A verify.json written before task 010."""
    setup.edit_json("verify.json", lambda result: result.pop("index_sha256"))
    refused(setup, setup.send(1), "verify judged another extract/index.json than the one present")


def test_refuses_a_body_file_that_is_not_the_one_in_the_index(setup):
    index = json.loads((setup.run / "extract" / "index.json").read_text())
    body = setup.run / "extract" / index["inference"][0]["files"]["request"]
    body.write_bytes(body.read_bytes().replace(b"prompt 1", b"prompt X"))
    complaint = f"record 1: extract/{body.name} does not match the sha256 in index.json"
    for record in (1, "all"):
        refused(setup, setup.send(record), complaint)
    body.unlink()
    refused(setup, setup.send(1), f"record 1: extract/{body.name} is missing")


@pytest.mark.parametrize("version, complaint", [
    (3, "has format_version 3, this tool reads 2\n"),
    ("2", "has format_version '2', this tool reads 2\n"),
    (1, "has format_version 1, this tool reads 2: run tools/extract again"),
    (None, "has format_version None, this tool reads 2: run tools/extract again"),
])
def test_refuses_an_index_of_another_format(setup, version, complaint):
    def change(index):
        if version is None:
            del index["format_version"]
        else:
            index["format_version"] = version

    setup.edit_json("extract/index.json", change)
    for record in (1, None):
        refused(setup, setup.send(record), complaint)


def test_refuses_without_manifest_or_extract(setup):
    manifest = (setup.run / "manifest.json").read_text()
    (setup.run / "manifest.json").unlink()
    refused(setup, setup.send(1), "manifest.json not found")
    (setup.run / "manifest.json").write_text(manifest)
    (setup.run / "extract" / "index.json").unlink()
    refused(setup, setup.send(1), "index.json not found: run tools/extract first")


def test_refuses_a_run_whose_manifest_records_an_error(setup):
    setup.edit_json("manifest.json", lambda m: m.update(error="run is invalid: --auth key, but the recorded "
                                                              "requests show auth kind oauth"))
    refused(setup, setup.send(1), "the manifest records an error, the run is not valid: run is invalid")


def test_refuses_when_manifest_and_record_disagree_about_the_auth_kind(setup):
    setup.edit_json("manifest.json", lambda m: m.update(auth_kind="oauth"))
    refused(setup, setup.send(1), "record 1 was recorded with auth kind 'api_key', the manifest says 'oauth'")


def test_refuses_an_unknown_auth_kind(tmp_path, api):
    setup = Setup(tmp_path, api, auth_kind="unknown")   # requests carry an authorization header ...
    for flow in setup.flows:
        flow.request.headers["x-api-key"] = RECORDED_CREDENTIAL   # ... and an API key as well
    assert setup.prepare() == 0
    for extra in ((), ("--adapt", "oauth-to-key")):
        refused(setup, setup.send(1, None, *extra),
                "record 1 was recorded with auth kind 'unknown': neither the API key nor the subscription")


def test_refuses_a_bad_key_file(setup):
    setup.key_file.chmod(0o640)
    refused(setup, setup.send(1), "is accessible to users other than its owner (mode 640)")
    setup.key_file.chmod(0o600)
    setup.key_file.write_text("\n")
    refused(setup, setup.send(1), "is empty")
    setup.key_file.unlink()
    refused(setup, setup.send(1), "is missing or cannot be read")


def test_refuses_an_unknown_record_and_an_inapplicable_mutation(setup):
    refused(setup, setup.send(4), "no record 4; the run has 3 inference record(s)")
    refused(setup, setup.send(1, None, "--mutation", "halve-system-message"),
            "--mutation applies to the last record of the main chain only (record 3), not to record 1")
    refused(setup, setup.send("all", None, "--mutation", "drop-last-exchange"),
            "--mutation goes with --record, not with --all")


def test_refuses_a_mutation_that_does_not_apply(tmp_path, api):
    plain = [record | {"new": [m for m in record["new"] if m["role"] != "system"]} for record in RECORDS[:1]]
    setup = Setup(tmp_path, api, records=plain)
    refused(setup, setup.send(1, None, "--mutation", "halve-system-message"),
            "--mutation halve-system-message does not apply to record 1: the request has no system-role message")
    refused(setup, setup.send(1, None, "--mutation", "drop-last-exchange"),
            "--mutation drop-last-exchange does not apply to record 1: the request has no assistant message")


# ---- only the first record of a chain is sent ---------------------------------------------

@pytest.mark.parametrize("extra", [(), ("--attempts", "2"), ("--mutation", "halve-system-message"),
                                   ("--max-requests", "1")])
def test_refuses_a_later_create_record_whatever_the_options(setup, extra):
    for record in (2, 3):
        refused(setup, setup.send(record, None, *extra), LATER.format(record))


def test_refuses_a_later_record_of_a_subscription_recording_too(oauth_setup):
    refused(oauth_setup, oauth_setup.send(2, None, "--adapt", "oauth-to-key"), LATER.format(2))


def test_refuses_a_continue_record_and_lists_the_kinds(tmp_path, api):
    setup = Setup(tmp_path, api, records=THREAD_RECORDS, threads=True)
    refused(setup, setup.send(2), CONTINUE.format(2))
    refused(setup, setup.send(3), LATER.format(3))
    done = setup.send(None)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert [line.split()[3] for line in lines[3:6]] == ["create", "continue", "create"]
    assert lines[3].endswith("api_key yes [0] strict")
    assert lines[4].endswith(f"api_key yes [0] no: {CONTINUE.format(2)}")
    assert lines[5].endswith(f"api_key yes [0] no: {LATER.format(3)}")
    left_out = "; 2 record(s) of the main chain left out (1 continue, 1 create): they need the session replay"
    assert lines[6] == "--all would make 1 request(s) per attempt: record(s) 1 of the main chain" + left_out
    done = setup.send("all")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[0] == ("sending 1 request(s) with the API key, strict: record(s) 1 x 1 "
                                           "attempt(s)" + left_out)
    (request,) = setup.server.requests
    assert request["body"] == setup.recorded[0] and sorted(p.name for p in (setup.run / "replay").iterdir()) == ["001"]


def test_a_record_whose_kind_the_extract_does_not_say_is_refused(setup):
    def forget(index):
        index["inference"][0]["kind"] = None

    setup.edit_json("extract/index.json", forget)
    setup.edit_json("verify.json", lambda result: result.update(
        index_sha256=hashlib.sha256((setup.run / "extract" / "index.json").read_bytes()).hexdigest()))
    refused(setup, setup.send(1), "record 1: the extract does not say whether it is a create or a continue request")
    refused(setup, setup.send("all"), "--all finds nothing to send: 3 record(s) of the main chain left out")


def test_record_and_all_exclude_each_other(setup):
    done = setup.send("all", None, "--record", "1")
    assert done.returncode == 2 and "give one of --session, --record K and --all" in done.stderr
    assert setup.server.requests == []


# ---- one request: what reaches the API --------------------------------------------------

def test_posts_the_recorded_body_with_three_recorded_headers(setup):
    done = setup.send(1)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == one(1, "record 1 attempt 1: status 200\n")

    (request,) = setup.server.requests
    assert request["path"] == "/v1/messages?beta=true"
    assert request["body"] == setup.recorded[0]
    headers = {name.lower(): value for name, value in request["headers"]}
    assert len(headers) == len(request["headers"])
    assert set(headers) == {"content-type", "anthropic-version", "anthropic-beta", "user-agent", "x-api-key",
                            "host", "content-length"}
    assert headers["anthropic-version"] == "2023-06-01" and headers["anthropic-beta"] == BETA
    assert headers["content-type"] == "application/json"
    assert headers["user-agent"] == replay.user_agent() and headers["user-agent"].startswith("claude-replay/0.")
    # the key of the key file, never the credential seen in the recording
    assert headers["x-api-key"] == KEY

    folder, meta = setup.attempt(1, 1)
    assert sorted(p.name for p in folder.iterdir()) == ["attempt.json", "response.body"]
    assert (folder / "response.body").read_bytes() == setup.server.reply["body"]
    assert (meta["record"], meta["attempt"], meta["flow"], meta["step"], meta["mutation"]) == (1, 1, 1, 1, None)
    assert (meta["adaptation"], meta["adaptation_changes"], meta["recording_auth_kind"]) == (None, None, "api_key")
    assert meta["index_sha256"] == hashlib.sha256((setup.run / "extract" / "index.json").read_bytes()).hexdigest()
    assert meta["request"]["url"] == setup.base + "/v1/messages?beta=true"
    assert meta["request"]["body_sha256"] == meta["request"]["recorded_body_sha256"] \
        == hashlib.sha256(setup.recorded[0]).hexdigest()
    assert meta["request"]["headers"] == [["content-type", "application/json"], ["anthropic-version", "2023-06-01"],
                                          ["anthropic-beta", BETA], ["user-agent", replay.user_agent()],
                                          ["x-api-key", "<redacted>"]]
    assert meta["response"]["status"] == 200 and meta["error"] is None
    assert ["request-id", "req_replay"] in meta["response"]["headers"]
    assert meta["response"]["body_sha256"] == hashlib.sha256(setup.server.reply["body"]).hexdigest()
    assert meta["sent_at"] <= meta["received_at"]
    # how old the recording was: now minus the start of the original request
    started = setup.flows[0].request.timestamp_start
    assert abs(meta["recording_age_seconds"] - (time.time() - started)) < 30


def test_makes_one_request_per_call_and_numbers_attempts(setup):
    assert setup.send(1, {"status": 500, "content_type": "application/json", "body": b"oops"}).returncode == 1
    assert setup.send(1).returncode == 0
    assert len(setup.server.requests) == 2  # one per call: the 500 was not retried
    assert setup.attempt(1, 1)[1]["response"]["status"] == 500
    assert setup.attempt(1, 2)[1]["response"]["status"] == 200


def no_listener(setup, record=1, *extra):
    return setup.send(record, None, *extra, base=f"http://127.0.0.1:{free_port()}")


@pytest.mark.parametrize("call, line, code", [
    (lambda s: s.send(1), "record 1 attempt 1: status 200\n", 0),
    (lambda s: s.send(1, BAD_REQUEST),
     "record 1 attempt 1: status 400, error invalid_request_error: messages.1: unexpected role\n", 1),
    (lambda s: s.send(1, {"status": 502, "content_type": "text/html", "body": b"<html>bad gateway</html>"}),
     "record 1 attempt 1: status 502, body of 24 bytes is not an API error\n", 1),
    (no_listener, "record 1 attempt 1: no response, ConnectionRefusedError: ", 1),
])
def test_key_is_never_stored_or_printed(setup, call, line, code):
    done = call(setup)
    assert done.returncode == code and done.stdout.startswith(SENDING.format(1) + line), done.stdout + done.stderr
    assert done.stdout.endswith(SENT)
    assert KEY not in done.stdout and KEY not in done.stderr
    for path in setup.run.rglob("*"):
        if path.is_file():
            assert KEY.encode() not in path.read_bytes(), path
    folder, meta = setup.attempt(1, 1)
    assert ["x-api-key", "<redacted>"] in meta["request"]["headers"]
    if "no response" in line:
        assert meta["response"] is None and meta["error"]["type"] == "ConnectionRefusedError"
        assert not (folder / "response.body").exists()
    else:
        assert (folder / "response.body").read_bytes() == setup.server.reply["body"]


def test_keeps_what_arrived_before_the_connection_broke(setup):
    reply = text_reply() | {"cut": True}
    done = setup.send(1, reply)
    assert done.returncode == 1 and "record 1 attempt 1: status 200, then IncompleteRead" in done.stdout
    folder, meta = setup.attempt(1, 1)
    assert (folder / "response.body").read_bytes() == reply["body"][:len(reply["body"]) // 2]
    assert meta["error"]["type"] == "IncompleteRead" and meta["response"]["status"] == 200


# ---- --all, --attempts, --max-requests ------------------------------------------------

def sent_bodies(setup):
    return [setup.recorded.index(request["body"]) + 1 for request in setup.server.requests]


def test_all_sends_the_first_record_and_says_how_many_it_left_out(setup):
    done = setup.send("all")
    assert done.returncode == 0, done.stdout + done.stderr
    assert sent_bodies(setup) == [1]
    assert done.stdout == ("sending 1 request(s) with the API key, strict: record(s) 1 x 1 attempt(s)" + LEFT_OUT
                           + "\nrecord 1 attempt 1: status 200\nsent 1 of 1 request(s)\n")
    assert sorted(str(p.relative_to(setup.run / "replay")) for p in (setup.run / "replay").glob("*/*")) == ["001/01"]


def test_all_of_a_run_of_one_record_leaves_nothing_out(single):
    done = single.send("all")
    assert done.returncode == 0 and done.stdout == one(1, "record 1 attempt 1: status 200\n")
    assert single.send(None).stdout.splitlines()[-3:] == [
        "--all would make 1 request(s) per attempt: record(s) 1 of the main chain",
        "--session would make up to 1 request(s) per session: 1 step(s) of the main chain; 0 session(s) stored",
        "nothing sent"]


def test_all_leaves_out_records_of_other_chains(setup):
    # a request of another class in step 2: a chain of its own, not part of the conversation
    aside = setup.flows[1].copy()
    aside.request.headers["x-claude-code-request-class"] = "aux"
    aside.request.raw_content = aside.request.raw_content.replace(b'"max_tokens": 100', b'"max_tokens": 7')
    aside.request.timestamp_start = setup.flows[1].request.timestamp_start + 1
    setup.flows.insert(2, aside)
    setup.prepare()
    # this synthetic aside is no valid chain start, so verify fails; replay only reads its result
    setup.edit_json("verify.json", lambda result: [check.update(status="PASS") for check in result["checks"]])

    done = setup.send(None)
    assert "--all would make 1 request(s) per attempt: record(s) 1 of the main chain" + LEFT_OUT in done.stdout
    # the first record of the other chain can be sent, by its number
    assert done.stdout.splitlines()[5].startswith("     3 c2 1 create aux ")
    assert done.stdout.splitlines()[5].endswith(" strict") and done.stdout.splitlines()[6].endswith(LATER.format(4))
    done = setup.send("all")
    assert done.returncode == 0, done.stdout + done.stderr
    assert sent_bodies(setup) == [1]   # of the main chain; the aside was not sent
    assert setup.send(3).returncode == 0 and setup.server.requests[-1]["body"] == aside.request.raw_content
    assert sorted(p.name for p in (setup.run / "replay").iterdir()) == ["001", "003"]


def test_attempts_repeats_the_selection(setup):
    done = setup.send("all", None, "--attempts", "2")
    assert done.returncode == 0, done.stdout + done.stderr
    assert sent_bodies(setup) == [1, 1]
    assert done.stdout.splitlines()[0] == ("sending 2 request(s) with the API key, strict: record(s) 1 x 2 "
                                           "attempt(s)" + LEFT_OUT)
    assert done.stdout.splitlines()[-1] == "sent 2 of 2 request(s)"
    assert [setup.attempt(1, n)[1]["attempt"] for n in (1, 2)] == [1, 2]

    setup.server.requests.clear()
    done = setup.send(1, None, "--attempts", "3")
    assert done.returncode == 0 and sent_bodies(setup) == [1, 1, 1]
    assert setup.attempt(1, 5)[1]["attempt"] == 5


def test_max_requests_refuses_a_larger_selection(setup):
    # the default is 20
    refused(setup, setup.send("all", None, "--attempts", "21"),
            "21 request(s) needed (1 record(s) x 21 attempt(s)), --max-requests allows 20")
    refused(setup, setup.send(1, None, "--attempts", "2", "--max-requests", "1"),
            "2 request(s) needed (1 record(s) x 2 attempt(s)), --max-requests allows 1")
    done = setup.send("all", None, "--attempts", "2", "--max-requests", "2")
    assert done.returncode == 0 and len(setup.server.requests) == 2


def test_a_batch_stops_at_the_first_rejection(setup):
    done = setup.send("all", None, "--attempts", "4", replies=[text_reply(), BAD_REQUEST])
    assert done.returncode == 1
    assert sent_bodies(setup) == [1, 1]   # nothing after the 400
    assert done.stdout.splitlines()[1:] == [
        "record 1 attempt 1: status 200",
        "record 1 attempt 2: status 400, error invalid_request_error: messages.1: unexpected role",
        "sent 2 of 4 request(s); stopped, 2 not sent"]
    assert not (setup.run / "replay" / "001" / "03").exists()
    assert setup.attempt(1, 2)[1]["response"]["status"] == 400


@pytest.mark.parametrize("status, kind", [(429, "rate_limit_error"), (529, "overloaded_error")])
def test_a_batch_goes_on_after_rate_limit_or_overload(setup, status, kind):
    done = setup.send("all", None, "--attempts", "3", replies=[busy_reply(status, kind)])
    assert done.returncode == 1   # not every request was answered with 200
    assert sent_bodies(setup) == [1, 1, 1]   # the busy one is not repeated by the tool: three were asked for
    assert done.stdout.splitlines()[-1] == "sent 3 of 3 request(s)"
    assert [setup.attempt(1, n)[1]["response"]["status"] for n in (1, 2, 3)] == [status, 200, 200]


def test_a_batch_stops_when_nothing_answers_or_the_stream_breaks(setup):
    done = no_listener(setup, "all", "--attempts", "3")
    assert done.returncode == 1 and done.stdout.splitlines()[-1] == "sent 1 of 3 request(s); stopped, 2 not sent"
    assert not (setup.run / "replay" / "001" / "02").exists()

    done = setup.send("all", None, "--attempts", "3", replies=[text_reply() | {"cut": True}])
    assert done.returncode == 1 and sent_bodies(setup) == [1]
    assert done.stdout.splitlines()[-1] == "sent 1 of 3 request(s); stopped, 2 not sent"


# ---- adapted replay of a recording made under the subscription -------------------------------

ADAPTED_STEP = {"step": "drop-oauth-beta", "header": "anthropic-beta", "removed_value": "oauth-2025-04-20",
                "removed": 1}


def test_a_subscription_recording_is_refused_without_adapt(oauth_setup):
    for record in (1, "all"):
        refused(oauth_setup, oauth_setup.send(record),
                "record 1 was recorded under the subscription login (auth kind oauth): it is replayed only in "
                "adapted form, with --adapt oauth-to-key")


def test_adapt_is_refused_for_a_key_recording(setup):
    for record in (1, "all"):
        refused(setup, setup.send(record, None, "--adapt", "oauth-to-key"),
                "--adapt oauth-to-key is for a recording made under the subscription login")


def test_adapted_replay_drops_the_oauth_beta_and_nothing_else(oauth_setup):
    setup = oauth_setup
    done = setup.send(1, None, "--adapt", "oauth-to-key")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == ("sending 1 request(s) with the API key, adapted (oauth-to-key): record(s) 1 x 1 "
                           "attempt(s)\nrecord 1 attempt 1 (adapted oauth-to-key): status 200\n" + SENT)

    (request,) = setup.server.requests
    headers = {name.lower(): value for name, value in request["headers"]}
    assert set(headers) == {"content-type", "anthropic-version", "anthropic-beta", "user-agent", "x-api-key",
                            "host", "content-length"}
    # every recorded beta value but the oauth one, in the recorded order
    recorded = OAUTH_BETA.split(",")
    assert headers["anthropic-beta"].split(",") == [value for value in recorded if value != "oauth-2025-04-20"]
    assert headers["anthropic-beta"] == BETA and "oauth-2025-04-20" in recorded
    # the body is the recorded one, byte for byte
    assert hashlib.sha256(request["body"]).hexdigest() == hashlib.sha256(setup.recorded[0]).hexdigest()
    # our key, not the subscription token of the recording
    assert headers["x-api-key"] == KEY and RECORDED_CREDENTIAL not in str(request["headers"])
    assert request["path"] == "/v1/messages?beta=true"

    folder, meta = setup.attempt(1, 1)
    assert meta["adaptation"] == "oauth-to-key" and meta["adaptation_changes"] == [ADAPTED_STEP]
    assert meta["recording_auth_kind"] == "oauth" and meta["mutation"] is None
    assert ["anthropic-beta", BETA] in meta["request"]["headers"]
    assert meta["request"]["body_sha256"] == meta["request"]["recorded_body_sha256"]
    assert not (folder / "request.body").exists()
    for path in setup.run.rglob("*"):
        if path.is_file():
            assert KEY.encode() not in path.read_bytes(), path


def test_adapted_batch_and_adapted_mutation(tmp_path, api):
    setup = Setup(tmp_path, api, records=RECORDS[:1], auth_kind="oauth")
    done = setup.send("all", None, "--adapt", "oauth-to-key", "--attempts", "2")
    assert done.returncode == 0 and sent_bodies(setup) == [1, 1]
    assert all(dict(request["headers"])["anthropic-beta"] == BETA for request in setup.server.requests)
    done = setup.send(1, None, "--adapt", "oauth-to-key", "--mutation", "halve-system-message")
    assert done.returncode == 0
    assert "record 1 attempt 3 (mutation halve-system-message, adapted oauth-to-key): status 200" in done.stdout
    _, meta = setup.attempt(1, 3)
    assert (meta["mutation"], meta["adaptation"]) == ("halve-system-message", "oauth-to-key")
    assert setup.server.requests[-1]["body"] == replay.mutate(setup.recorded[0], "halve-system-message")


def test_adaptation_is_an_ordered_list_of_named_steps():
    assert list(replay.ADAPTATIONS) == ["oauth-to-key"]
    assert replay.ADAPTATIONS["oauth-to-key"]["for"] == "oauth"
    assert [name for name, _ in replay.ADAPTATIONS["oauth-to-key"]["steps"]] == ["drop-oauth-beta"]

    def adapted(*values):
        headers = [("content-type", "application/json"), *(("anthropic-beta", value) for value in values)]
        return replay.adapt(headers, "oauth-to-key")

    headers, changes = adapted("a-1, oauth-2025-04-20 ,b-2")
    assert headers == [("content-type", "application/json"), ("anthropic-beta", "a-1,b-2")]
    assert changes == [ADAPTED_STEP]
    # a header line that held nothing else is not sent empty
    headers, changes = adapted("oauth-2025-04-20", "c-3")
    assert headers == [("content-type", "application/json"), ("anthropic-beta", "c-3")] and changes == [ADAPTED_STEP]
    # nothing to remove: sent as recorded, and the attempt says so
    headers, changes = adapted("a-1,oauth-2025-04-200")
    assert headers[1] == ("anthropic-beta", "a-1,oauth-2025-04-200") and changes == [ADAPTED_STEP | {"removed": 0}]


# ---- mutations -----------------------------------------------------------------------

def rest(body: dict) -> dict:
    return {key: value for key, value in body.items() if key != "messages"}


def test_drop_last_exchange_removes_an_adjacent_prompt_and_answer(setup):
    """A fable-shaped end: the last answer follows its prompt directly. Two messages go, as before."""
    original = json.loads(setup.recorded[2])
    mutated = json.loads(replay.mutate(setup.recorded[2], "drop-last-exchange"))
    roles = [m["role"] for m in original["messages"]]
    assert roles == ["user", "system", "assistant", "user", "assistant", "user"]
    assert mutated["messages"] == original["messages"][:3] + original["messages"][5:]
    assert mutated["messages"][-1] == original["messages"][-1]
    assert rest(mutated) == rest(original)


def test_drop_last_exchange_removes_what_stands_between_prompt_and_answer(setup):
    """A haiku-shaped conversation: a system-role message after every prompt (F-058). Three messages go."""
    original = json.loads(setup.recorded[2])
    turn = [{"role": "user", "content": "prompt {n}"}, {"role": "system", "content": [{"type": "text", "text": "note"}]},
            {"role": "assistant", "content": [{"type": "text", "text": "answer {n}"}]}]
    messages = []
    for n in (1, 2, 3):
        messages += json.loads(json.dumps(turn).replace("{n}", str(n)))
    original["messages"] = messages + [{"role": "user", "content": "prompt 4"}, {"role": "system", "content": "note"}]
    assert [m["role"][0] for m in original["messages"]] == list("usausausaus")
    raw = replay.mutate(json.dumps(original).encode(), "drop-last-exchange")
    mutated = json.loads(raw)
    # the third prompt, its system-role message and its answer are gone; the final prompt and what follows stay
    assert mutated["messages"] == original["messages"][:6] + original["messages"][9:]
    assert [m["role"][0] for m in mutated["messages"]] == list("usausaus")
    assert rest(mutated) == rest(original)


def test_drop_last_exchange_on_the_first_exchange_and_on_a_trailing_answer(setup):
    # record 2: user, system, assistant, user — the nearest user message is the very first one
    original = json.loads(setup.recorded[1])
    assert [m["role"] for m in original["messages"]] == ["user", "system", "assistant", "user"]
    mutated = json.loads(replay.mutate(setup.recorded[1], "drop-last-exchange"))
    assert mutated["messages"] == original["messages"][3:] and rest(mutated) == rest(original)
    # nothing after the answer: it is removed all the same
    original["messages"] = original["messages"][:3]
    mutated = json.loads(replay.mutate(json.dumps(original).encode(), "drop-last-exchange"))
    assert mutated["messages"] == [] and rest(mutated) == rest(original)


def test_drop_last_exchange_refuses_only_without_an_answer_or_a_prompt_before_it(setup):
    body = json.loads(setup.recorded[2])

    def mutate(messages):
        return replay.mutate(json.dumps(body | {"messages": messages}).encode(), "drop-last-exchange")

    answer = {"role": "assistant", "content": "a"}
    with pytest.raises(replay.MutationError, match="the request has no assistant message$"):
        mutate([{"role": "user", "content": "p"}, {"role": "system", "content": "s"}])
    with pytest.raises(replay.MutationError, match="no user message before the last assistant message"):
        mutate([{"role": "system", "content": "s"}, answer, {"role": "user", "content": "p"}])
    with pytest.raises(replay.MutationError, match="the request has no messages list"):
        replay.mutate(json.dumps({k: v for k, v in body.items() if k != "messages"}).encode(), "drop-last-exchange")
    # the last answer decides, not an earlier one
    earlier = [{"role": "user", "content": "p"}, answer, {"role": "system", "content": "s"}, answer]
    assert json.loads(mutate(earlier))["messages"] == []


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
    with pytest.raises(replay.MutationError, match="the request has no assistant message"):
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


def test_a_mutation_attempt_sends_and_stores_the_damaged_body(single):
    """On a run of one record: the first record of the chain, which is all that is sent, and its last."""
    setup = single
    done = setup.send(1, None, "--mutation", "halve-system-message")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout == ("sending 1 request(s) with the API key, strict, mutation halve-system-message: "
                           "record(s) 1 x 1 attempt(s)\n"
                           "record 1 attempt 1 (mutation halve-system-message): status 200\n" + SENT)
    (request,) = setup.server.requests
    assert request["body"] == replay.mutate(setup.recorded[0], "halve-system-message") != setup.recorded[0]
    folder, meta = setup.attempt(1, 1)
    assert meta["mutation"] == "halve-system-message"
    assert (folder / "request.body").read_bytes() == request["body"]
    assert meta["request"]["body_sha256"] == hashlib.sha256(request["body"]).hexdigest()
    assert meta["request"]["recorded_body_sha256"] == hashlib.sha256(setup.recorded[0]).hexdigest()
