import gzip
import hashlib
import json
import subprocess
import sys

import pytest
from mitmproxy import flow as mitm_flow

from conftest import TOOLS
from synthetic import (
    BODY_SENTINEL, NAMED, SECRET, good_events, good_stream, make_flow, make_run, read_flows, run_tool, sse,
    write_flows,
)

CLEAN = NAMED | {"profile": "clean"}


def good_run(tmp_path, **kwargs):
    kwargs.setdefault("manifest_extra", CLEAN)
    kwargs.setdefault("content_encoding", "gzip")
    stream = kwargs.pop("stream", good_stream())
    return make_run(tmp_path, gzip.compress(stream) if kwargs["content_encoding"] == "gzip" else stream, **kwargs)


def statuses(run, expect_exit):
    done = run_tool("verify", run)
    assert done.returncode == expect_exit, done.stdout + done.stderr
    rows = {line.split()[0]: line.split()[1] for line in done.stdout.splitlines()[1:] if not line.startswith(" ")}
    stored = json.loads((run / "verify.json").read_text())
    assert {c["id"]: c["status"] for c in stored["checks"]} == rows
    return rows, done.stdout


def rewrite_cli(run, change):
    path = run / "cli_output" / "01" / "stdout.jsonl"
    events = change([json.loads(line) for line in path.read_text().splitlines()])
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


# ---- the first line says where the output goes ----------------------------

def test_extract_and_verify_say_first_where_they_write(tmp_path):
    run = good_run(tmp_path)
    for made in ("created", "updated"):
        assert run_tool("extract", run).stdout.splitlines()[0] == f"{made} dir {run / 'extract'}"
    for made in ("created", "updated"):
        assert run_tool("verify", run).stdout.splitlines()[0] == f"{made} file {run / 'verify.json'}"
    # the path is spelled as the run directory was given: a relative one stays relative
    for tool, line in (("extract", "updated dir run/extract"), ("verify", "updated file run/verify.json")):
        done = subprocess.run([sys.executable, str(TOOLS / tool), run.name], capture_output=True, text=True,
                              cwd=run.parent)
        assert done.returncode == 0 and done.stdout.splitlines()[0] == line
    # a tool that stops before it writes prints no such line
    (run / "flows.mitm").unlink()
    for tool in ("extract", "verify"):
        done = run_tool(tool, run)
        assert done.returncode == 2 and done.stdout == ""


# ---- cli_output/, and steps/ in recordings made before 2026-12-07 ---------

def test_the_cli_output_is_read_from_steps_in_an_older_recording(tmp_path):
    run = good_run(tmp_path)
    assert run_tool("extract", run).returncode == 0
    new, _ = statuses(run, expect_exit=0)
    (run / "cli_output").rename(run / "steps")
    assert run_tool("extract", run).returncode == 0
    old, _ = statuses(run, expect_exit=0)
    assert old == new and {"P2.1", "T3.1"} <= set(old)
    # without either, the steps have no CLI output to agree with
    (run / "steps").rename(run / "elsewhere")
    assert statuses(run, expect_exit=1)[0]["P2.1"] == "FAIL"


def test_a_run_that_holds_both_cli_output_and_steps_is_an_error(tmp_path):
    run = good_run(tmp_path)
    assert run_tool("extract", run).returncode == 0 and run_tool("verify", run).returncode == 0
    kept = {path: path.read_bytes() for path in (run / "extract" / "index.json", run / "verify.json")}
    (run / "steps").mkdir()
    for tool in ("extract", "verify", "inventory"):
        done = run_tool(tool, run)
        assert done.returncode == 2 and done.stdout == ""
        assert done.stderr == (f"{tool}: {run} holds both cli_output/ and steps/: the CLI output of a run is in one "
                               f"of them\n")
    assert all(path.read_bytes() == content for path, content in kept.items())


# ---- extract -------------------------------------------------------------

def test_the_line_per_flow_is_pinned(tmp_path):
    run = good_run(tmp_path)
    done = run_tool("extract", run)
    (entry,) = json.loads((run / "extract" / "index.json").read_text())["inference"]
    request, response = len(read_flows(run)[0].request.raw_content), len(gzip.compress(good_stream()))
    assert done.stdout.splitlines()[1:] == [
        f"1 inference flow(s) -> {run / 'extract'}",
        f"flow 1: step=1 chain=c1 position=1 record=1 kind=create class=main auth=oauth model=claude-test status=200 "
        f"request={request} B response={response} B (gzip) complete=True stop_reason=end_turn"]
    assert (entry["request_bytes"], entry["response_raw_bytes"]) == (request, response)
    # a response that came uncompressed
    plain = good_run(tmp_path / "plain", content_encoding=None)
    line = run_tool("extract", plain).stdout.splitlines()[2]
    assert f" response={len(good_stream())} B (identity) complete=True " in line

def test_extract_writes_derived_files(tmp_path):
    run = good_run(tmp_path)
    done = run_tool("extract", run)
    assert done.returncode == 0, done.stdout + done.stderr
    out = run / "extract"
    (flow,) = read_flows(run)
    assert (out / "001.request.json").read_bytes() == flow.request.raw_content
    assert (out / "001.response.sse").read_bytes() == good_stream()
    events = [json.loads(line) for line in (out / "001.response.sse.jsonl").read_text().splitlines()]
    assert [e["event"] for e in events] == [name for name, _ in good_events()]
    # the three files of a response belong together by name
    assert sorted(p.name for p in out.iterdir()) == [
        "001.request.json", "001.request.meta.json", "001.response.message.json", "001.response.sse",
        "001.response.sse.jsonl", "index.json"]

    message = json.loads((out / "001.response.message.json").read_text())
    assert message["content"] == [{"type": "text", "text": "Hello"}] and message["complete"] is True
    assert message["usage"]["output_tokens"] == 5 and message["usage_message_start"]["output_tokens"] == 1

    (entry,) = json.loads((out / "index.json").read_text())["inference"]
    assert entry["chain_key"] == {"session_id": "SENTINEL-SESSION", "agent_id": None, "request_class": "main"}
    assert (entry["step"], entry["chain"], entry["position"]) == (1, "c1", 1)
    assert entry["request_sha256"] == hashlib.sha256(flow.request.raw_content).hexdigest()
    assert entry["response_raw_sha256"] == hashlib.sha256(flow.response.raw_content).hexdigest()
    assert entry["response_sse_sha256"] == hashlib.sha256(good_stream()).hexdigest()
    assert message["derived_from"]["response_raw_sha256"] == entry["response_raw_sha256"]
    assert entry["message_id"] == "msg_test1" and entry["complete"] is True and entry["errors"] == []

    meta = json.loads((out / "001.request.meta.json").read_text())
    assert meta["method"] == "POST" and meta["path"] == "/v1/messages?beta=true"
    assert "authorization" in meta["header_names"] and meta["headers"]["authorization"] == "<redacted>"
    assert meta["headers"]["anthropic-version"] == "2023-06-01"
    assert meta["headers"]["x-claude-code-request-class"] == "main"
    for path in out.iterdir():
        assert SECRET.encode() not in path.read_bytes(), path.name
    # the recorded text exists in the files, never in what the tool prints
    assert BODY_SENTINEL not in done.stdout and "Hello" not in done.stdout


def test_api_key_header_is_redacted_like_the_other_credentials(tmp_path):
    run = good_run(tmp_path)
    (flow,) = read_flows(run)
    del flow.request.headers["authorization"]
    flow.request.headers["x-api-key"] = SECRET
    write_flows(run, [flow])
    outputs = [run_tool(name, run) for name in ("extract", "verify", "inventory")]
    assert [done.returncode for done in outputs] == [0, 0, 0], [done.stdout + done.stderr for done in outputs]
    meta = json.loads((run / "extract" / "001.request.meta.json").read_text())
    assert "x-api-key" in meta["header_names"] and meta["headers"]["x-api-key"] == "<redacted>"
    for path in [*(run / "extract").iterdir(), run / "verify.json"]:
        assert SECRET.encode() not in path.read_bytes(), path.name
    for done in outputs:
        assert SECRET not in done.stdout + done.stderr


def test_extract_is_deterministic_and_rebuilds(tmp_path):
    run = good_run(tmp_path)
    run_tool("extract", run)
    before = {p.name: p.read_bytes() for p in (run / "extract").iterdir()}
    (run / "extract" / "stale.txt").write_text("left over")
    run_tool("extract", run)
    assert {p.name: p.read_bytes() for p in (run / "extract").iterdir()} == before


@pytest.mark.parametrize("stream, complaint", [
    (good_stream() + sse(("surprise", {"type": "surprise"})), "unknown SSE event type 'surprise'"),
    (sse(*good_events()[:1], ("content_block_start", {"type": "content_block_start", "index": 0,
                                                     "content_block": {"type": "hologram"}})),
     "unknown content block type 'hologram'"),
    (sse(*good_events()[:-1]), "stream is incomplete: no message_stop"),
])
def test_extract_fails_on_unknown_types_and_incomplete_streams(tmp_path, stream, complaint):
    run = good_run(tmp_path, stream=stream)
    done = run_tool("extract", run)
    assert done.returncode == 1 and f"! flow 1: {complaint}" in done.stdout
    (entry,) = json.loads((run / "extract" / "index.json").read_text())["inference"]
    assert entry["complete"] is False and complaint in entry["errors"]


def test_extract_fails_on_unknown_request_role(tmp_path):
    run = good_run(tmp_path)
    (flow,) = read_flows(run)
    body = json.loads(flow.request.raw_content)
    body["messages"].append({"role": "developer", "content": "x"})
    flow.request.raw_content = json.dumps(body).encode()
    write_flows(run, [flow])
    done = run_tool("extract", run)
    assert done.returncode == 1 and "! flow 1: unknown request role 'developer'" in done.stdout


# ---- verify --------------------------------------------------------------

def test_verify_passes_on_a_good_run(tmp_path):
    run = good_run(tmp_path)
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=0)
    assert rows == {"P1": "PASS", "P2.1": "PASS", "T1": "PASS", "T2.0": "PASS", "T3.1": "PASS"}
    assert "clean: none of" in out and "T2.0  PASS chain c1 starts at flow 1 (step 1)" in out
    assert "Hello" not in out and BODY_SENTINEL not in out and SECRET not in out


def test_verify_needs_extract_and_notices_a_stale_one(tmp_path):
    run = good_run(tmp_path)
    rows, out = statuses(run, expect_exit=1)
    assert rows["T1"] == "FAIL" and "run tools/extract first" in out

    run_tool("extract", run)
    (flow,) = read_flows(run)
    flow.response.raw_content = gzip.compress(good_stream().replace(b"Hel", b"HEL"))
    write_flows(run, [flow])
    rows, out = statuses(run, expect_exit=1)
    assert rows["T1"] == "FAIL" and "extract index no longer matches the dump (dump_sha256)" in out
    assert "flow 1: extract no longer matches the dump (message_sha256, response_raw_bytes, response_raw_sha256, " \
           "response_sse_sha256, file 001.response.sse, file 001.response.message.json)" in out
    assert rows["T3.1"] == "FAIL"


def index_of(run):
    path = run / "extract" / "index.json"
    return path, json.loads(path.read_text())


def test_index_is_the_interface_for_the_later_stages(tmp_path):
    """format_version, and per record everything the replay tools and compare_replay need without the dump."""
    run = good_run(tmp_path)
    (flow,) = read_flows(run)
    flow.request.headers["anthropic-beta"] = "beta-one-2026-01-01,beta-two-2026-02-02"
    write_flows(run, [flow])
    assert run_tool("extract", run).returncode == 0
    path, index = index_of(run)
    assert index["format_version"] == 4
    assert index["dump_sha256"] == hashlib.sha256((run / "flows.mitm").read_bytes()).hexdigest()
    (entry,) = index["inference"]
    assert (entry["method"], entry["path"]) == ("POST", "/v1/messages?beta=true")
    assert entry["replay_headers"] == [["content-type", "application/json"], ["anthropic-version", "2023-06-01"],
                                       ["anthropic-beta", "beta-one-2026-01-01,beta-two-2026-02-02"]]
    assert entry["auth_kind"] == "oauth" and entry["request_model"] == "claude-test" and entry["model"] == "claude-test"
    assert (entry["record"], entry["chain"], entry["position"], entry["complete"]) == (1, "c1", 1, True)
    assert entry["request_timestamp"] == flow.request.timestamp_start
    out = run / "extract"
    for name, key in (("request", "request_sha256"), ("response_sse", "response_sse_sha256"),
                      ("message", "message_sha256")):
        assert hashlib.sha256((out / entry["files"][name]).read_bytes()).hexdigest() == entry[key]
    assert index["chains"] == [{"id": "c1", "session_id": "SENTINEL-SESSION", "agent_id": None,
                                "request_class": "main", "flows": [1], "records": [1], "steps": [1]}]
    # no credential in the interface, only its kind
    assert SECRET.encode() not in path.read_bytes()


@pytest.mark.parametrize("headers, kind", [
    ({"x-api-key": SECRET}, "api_key"),
    ({"authorization": SECRET}, "oauth"),
    ({"x-api-key": SECRET, "authorization": SECRET}, "unknown"),
    ({}, "unknown"),
])
def test_index_names_the_auth_kind_of_each_record(tmp_path, headers, kind):
    run = good_run(tmp_path)
    (flow,) = read_flows(run)
    del flow.request.headers["authorization"]
    for name, value in headers.items():
        flow.request.headers[name] = value
    write_flows(run, [flow])
    run_tool("extract", run)
    assert index_of(run)[1]["inference"][0]["auth_kind"] == kind


def test_verify_names_the_index_it_judged(tmp_path):
    run = good_run(tmp_path)
    run_tool("extract", run)
    statuses(run, expect_exit=0)
    path, _ = index_of(run)
    stored = json.loads((run / "verify.json").read_text())
    assert stored["index_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert sorted({c["id"].split(".")[0] for c in stored["checks"]}) == ["P1", "P2", "T1", "T2", "T3"]

    path.unlink()
    statuses(run, expect_exit=1)
    assert json.loads((run / "verify.json").read_text())["index_sha256"] is None


@pytest.mark.parametrize("field, value", [
    ("path", "/v1/messages"),
    ("method", "PUT"),
    ("replay_headers", [["content-type", "application/json"], ["anthropic-version", "2099-01-01"]]),
    ("auth_kind", "api_key"),
    ("request_model", "claude-other"),
    ("record", 2),
    ("complete", False),
    ("request_timestamp", 1.0),
])
def test_t1_fails_when_an_index_field_is_not_what_the_dump_gives(tmp_path, field, value):
    run = good_run(tmp_path)
    run_tool("extract", run)
    path, index = index_of(run)
    index["inference"][0][field] = value
    path.write_text(json.dumps(index))
    rows, out = statuses(run, expect_exit=1)
    assert rows["T1"] == "FAIL" and f"flow 1: extract no longer matches the dump ({field})" in out
    # the result still names the index it judged, so nothing downstream takes it for a passed one
    assert json.loads((run / "verify.json").read_text())["index_sha256"] == \
        hashlib.sha256(path.read_bytes()).hexdigest()


def test_t1_fails_on_changed_extract_files_and_chains(tmp_path):
    run = good_run(tmp_path)
    run_tool("extract", run)
    message = run / "extract" / "001.response.message.json"
    message.write_text(message.read_text().replace("Hello", "Hullo"))
    rows, out = statuses(run, expect_exit=1)
    assert rows["T1"] == "FAIL" and "flow 1: extract no longer matches the dump (file 001.response.message.json)" in out

    run_tool("extract", run)
    (run / "extract" / "001.request.json").write_bytes(b"{}")
    _, out = statuses(run, expect_exit=1)
    assert "flow 1: extract no longer matches the dump (file 001.request.json)" in out

    run_tool("extract", run)
    path, index = index_of(run)
    index["chains"][0]["records"] = [1, 2]
    path.write_text(json.dumps(index))
    _, out = statuses(run, expect_exit=1)
    assert "extract index no longer matches the dump (chains)" in out


@pytest.mark.parametrize("version, complaint", [
    (None, "has format_version None, this tool reads 4: run tools/extract again"),
    (1, "has format_version 1, this tool reads 4: run tools/extract again"),
    (5, "has format_version 5, this tool reads 4\n"),
    (3, "has format_version 3, this tool reads 4: run tools/extract again"),
])
def test_t1_fails_on_an_index_of_another_format(tmp_path, version, complaint):
    run = good_run(tmp_path)
    run_tool("extract", run)
    path, index = index_of(run)
    if version is None:
        del index["format_version"]
    else:
        index["format_version"] = version
    path.write_text(json.dumps(index))
    rows, out = statuses(run, expect_exit=1)
    assert rows["T1"] == "FAIL" and complaint in out


# Offline part of check K: each mutation of a good run must turn at least one check to FAIL,
# also when extract is run again on the mutated run.

def drop_inference_flow(run):
    telemetry = make_flow("api.anthropic.com", "POST", "/api/event_logging/v2/batch")
    write_flows(run, [telemetry])


def truncate_response_body(run):
    (flow,) = read_flows(run)
    flow.response.raw_content = flow.response.raw_content[:-20]
    write_flows(run, [flow])


def drop_one_sse_event(run):
    (flow,) = read_flows(run)
    events = good_events()
    del events[4]  # the second text delta
    flow.response.raw_content = gzip.compress(sse(*events))
    write_flows(run, [flow])


def edit_cli_result_text(run):
    def change(events):
        events[-1]["result"] = "Hellо"  # last letter is Cyrillic
        return events
    rewrite_cli(run, change)


def remove_cli_assistant_event(run):
    rewrite_cli(run, lambda events: [e for e in events if e["type"] != "assistant"])


def add_unknown_host(run):
    write_flows(run, [*read_flows(run), make_flow("collector.example.net", "POST", "/ingest")])


@pytest.mark.parametrize("mutation, failing", [
    (drop_inference_flow, {"P2.1", "T1", "T3.1"}),
    (truncate_response_body, {"P2.1", "T1", "T3.1"}),
    (drop_one_sse_event, {"T3.1"}),
    (edit_cli_result_text, {"T3.1"}),
    (remove_cli_assistant_event, {"P2.1"}),
    (add_unknown_host, {"P1"}),
])
def test_verify_fails_after_each_mutation(tmp_path, mutation, failing):
    run = good_run(tmp_path)
    mutation(run)
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=1)
    assert {check for check, status in rows.items() if status == "FAIL"} == failing, out
    assert "Hell" not in out


def test_t3_mismatch_reports_lengths_and_offset_only(tmp_path):
    run = good_run(tmp_path)
    rewrite_cli(run, lambda events: events[:-1] + [events[-1] | {"result": "Help me"}])
    run_tool("extract", run)
    _, out = statuses(run, expect_exit=1)
    assert "T3.1  FAIL flow 1: assembled text has 5 characters, CLI result 7, first difference at offset 3" in out


def test_p1_details(tmp_path):
    # clean profile must not contain traffic of the user's configuration
    mcp = make_flow("mcp-proxy.anthropic.com", "POST", "/v1/mcp/server1")
    run = good_run(tmp_path / "a", extra_flows=[mcp])
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=1)
    assert rows["P1"] == "FAIL" and "profile clean but flows of removed classes are present: mcp x1" in out
    # the same traffic is accepted under as-is
    run = good_run(tmp_path / "b", extra_flows=[mcp], manifest_extra=NAMED | {"profile": "as-is"})
    run_tool("extract", run)
    assert statuses(run, expect_exit=0)[0]["P1"] == "PASS"

    def cut_off(path, method="POST"):
        flow = make_flow("api.anthropic.com", method, path)
        flow.response, flow.error = None, mitm_flow.Error("Client disconnected.")
        return flow

    run = good_run(tmp_path / "c", extra_flows=[cut_off("/api/event_logging/v2/batch")])
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=0)
    assert rows["P1"] == "PASS" and "1 response-less (telemetry)" in out

    run = good_run(tmp_path / "d", extra_flows=[cut_off("/api/claude_cli/bootstrap", "GET")])
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=1)
    assert rows["P1"] == "FAIL" and "flows without a response outside telemetry: client_config x1" in out

    tls = ("[14:48:59.500][127.0.0.1:43700] Client TLS handshake failed. The client disconnected during the "
           "handshake. If this happens consistently for hidden.example.com:443, this may indicate that the "
           "client does not trust the proxy's certificate.\n")
    run = good_run(tmp_path / "e")
    (run / "mitmdump.log").write_text((run / "mitmdump.log").read_text() + tls)
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=1)
    assert rows["P1"] == "FAIL" and "TLS handshake failure(s): hidden.example.com x1" in out


def test_p2_usage_mismatch(tmp_path):
    run = good_run(tmp_path)
    rewrite_cli(run, lambda events: events[:-1] + [events[-1] | {"usage": events[-1]["usage"] | {"output_tokens": 6}}])
    run_tool("extract", run)
    rows, out = statuses(run, expect_exit=1)
    assert rows["P2.1"] == "FAIL" and "output_tokens: cli=6 log=5" in out
