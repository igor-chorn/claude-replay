import gzip
import hashlib
import json

import pytest
from mitmproxy import flow as mitm_flow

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
    rows = {line.split()[0]: line.split()[1] for line in done.stdout.splitlines() if not line.startswith(" ")}
    stored = json.loads((run / "verify.json").read_text())
    assert {c["id"]: c["status"] for c in stored["checks"]} == rows
    return rows, done.stdout


def rewrite_cli(run, change):
    path = run / "steps" / "01" / "stdout.jsonl"
    events = change([json.loads(line) for line in path.read_text().splitlines()])
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


# ---- extract -------------------------------------------------------------

def test_extract_writes_derived_files(tmp_path):
    run = good_run(tmp_path)
    done = run_tool("extract", run)
    assert done.returncode == 0, done.stdout + done.stderr
    out = run / "extract"
    (flow,) = read_flows(run)
    assert (out / "001.request.json").read_bytes() == flow.request.raw_content
    assert (out / "001.response.sse").read_bytes() == good_stream()
    events = [json.loads(line) for line in (out / "001.response.events.jsonl").read_text().splitlines()]
    assert [e["event"] for e in events] == [name for name, _ in good_events()]

    message = json.loads((out / "001.message.json").read_text())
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
    assert rows["T1"] == "FAIL" and "extract no longer matches the dump (response" in out
    assert rows["T3.1"] == "FAIL"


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
