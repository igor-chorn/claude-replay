import gzip
import json

import pytest

from mitmproxy import flow as mitm_flow

from conftest import load_tool
from synthetic import (
    BODY_SENTINEL, NAMED, ROUTINE_LOG, SECRET, USER_ID, good_events, good_stream, make_flow, make_run, read_flows,
    run_tool, sse, write_flows,
)


def inventory(run):
    return run_tool("inventory", run)


def test_classifies_synthetic_run(tmp_path):
    done = inventory(make_run(tmp_path, good_stream()))
    out = done.stdout
    assert done.returncode == 0, out + done.stderr
    assert "inference       POST api.anthropic.com /v1/messages?beta=true 200" in out
    assert "TLS handshake failures: 0" in out and "other lines that are not routine: 0" in out
    assert "UNKNOWN flows: 0" in out
    assert "request: model=claude-test stream=True system=2 blocks messages=1 tools=0" in out
    assert "cache_control markers: messages x0, system x1, tools x0" in out
    assert 'thinking: {"type": "adaptive"}' in out
    assert "message roles: user x1; message content block types: text x1" in out
    assert "message_start x1" in out and "stop_reason=end_turn" in out
    assert "usage final:            input_tokens=3 cache_creation_input_tokens=10 " \
           "cache_read_input_tokens=20 output_tokens=5" in out
    assert "in_sse=yes usage_equals_sse_final=no usage_equals_sse_message_start=yes" in out
    assert "result usage equals that sum: yes" in out


def test_manifest_fields_old_and_new(tmp_path):
    named = inventory(make_run(tmp_path / "a", good_stream())).stdout
    assert "category: A   scenario: None   cases: A1   adhoc: False   prompts: 1" in named
    assert "cases file: cases/A.toml   sha256: " + "0" * 64 in named

    scenario = NAMED | {"scenario": "A1-A2", "cases": ["A1", "A2"], "prompts": ["Say hello.", "x"]}
    assert "scenario: A1-A2   cases: A1 A2   adhoc: False   prompts: 2" in \
        inventory(make_run(tmp_path / "b", good_stream(), manifest_extra=scenario)).stdout

    adhoc = {"category": None, "scenario": None, "cases": None, "prompts": ["x"], "cases_files": None, "adhoc": True}
    out = inventory(make_run(tmp_path / "c", good_stream(), manifest_extra=adhoc)).stdout
    assert "category: None   scenario: None   cases: None   adhoc: True   prompts: 1" in out
    assert "cases file:" not in out

    # manifest of tasks 003 and 004: a single cases file
    single = {k: v for k, v in NAMED.items() if k != "cases_files"} | {
        "cases_file": "cases/A.toml", "cases_file_sha256": "1" * 64}
    assert "cases file: cases/A.toml   sha256: " + "1" * 64 in \
        inventory(make_run(tmp_path / "e", good_stream(), manifest_extra=single)).stdout

    # manifests written by tasks 001 and 002
    old = inventory(make_run(tmp_path / "d", good_stream(), manifest_extra={"case": "A1"}))
    assert old.returncode == 0 and "label (manifest without cases file): A1" in old.stdout


def test_output_is_sanitized(tmp_path):
    out = inventory(make_run(tmp_path, good_stream())).stdout
    for forbidden in (SECRET, BODY_SENTINEL, USER_ID, "SENTINEL-SESSION", "Say hello"):
        assert forbidden not in out
    assert "authorization" in out and "x-claude-code-session-id" in out
    assert "anthropic-version: 2023-06-01" in out
    assert "x-claude-code-request-class: main" in out


def test_fails_on_unknown_host(tmp_path):
    stray = make_flow("evil.example.com", "GET", "/collect/0123456789abcdef0123?token=abcdef")
    done = inventory(make_run(tmp_path, good_stream(), extra_flows=[stray]))
    assert done.returncode == 1
    assert "! flow 2: UNKNOWN endpoint GET evil.example.com/collect/<id>" in done.stdout
    assert "UNKNOWN flows: 1" in done.stdout
    assert "token=<v>" in done.stdout and "abcdef" not in done.stdout


def test_flow_without_response(tmp_path):
    def cut_off(host, path):
        flow = make_flow(host, "POST", path)
        flow.response = None
        flow.error = mitm_flow.Error("Client disconnected.")
        return flow

    telemetry = inventory(make_run(tmp_path / "a", good_stream(),
                                   extra_flows=[cut_off("api.anthropic.com", "/api/event_logging/v2/batch")]))
    assert telemetry.returncode == 0, telemetry.stdout
    assert "- flow 2: telemetry flow has no response (Client disconnected.)" in telemetry.stdout

    inference = inventory(make_run(tmp_path / "b", good_stream(),
                                   extra_flows=[cut_off("api.anthropic.com", "/v1/messages")]))
    assert inference.returncode == 1
    assert "! flow 2: inference flow has no response" in inference.stdout


def test_fails_on_unknown_sse_event_and_block(tmp_path):
    stream = good_stream() + sse(
        ("surprise", {"type": "surprise"}),
        ("content_block_start", {"type": "content_block_start", "index": 1, "content_block": {"type": "hologram"}}),
    )
    done = inventory(make_run(tmp_path, stream))
    assert done.returncode == 1
    assert "unknown SSE event type 'surprise'" in done.stdout
    assert "unknown content block type 'hologram'" in done.stdout


def test_gzip_stream_is_read_from_the_dump(tmp_path):
    done = inventory(make_run(tmp_path, gzip.compress(good_stream()), content_encoding="gzip"))
    assert done.returncode == 0, done.stdout
    assert "stop_reason=end_turn content-encoding=gzip" in done.stdout
    assert "in_sse=yes" in done.stdout


def test_fails_on_truncated_or_missing_response_body(tmp_path):
    packed = gzip.compress(good_stream())
    cut_gzip = inventory(make_run(tmp_path / "a", packed[:-20], content_encoding="gzip"))
    assert cut_gzip.returncode == 1
    assert "! flow 1: inference response body does not decompress (gzip)" in cut_gzip.stdout

    cut_plain = inventory(make_run(tmp_path / "b", good_stream()[:-40]))
    assert cut_plain.returncode == 1
    assert "! flow 1: SSE stream does not reach message_stop" in cut_plain.stdout

    missing = inventory(make_run(tmp_path / "c", b""))
    assert missing.returncode == 1
    assert "! flow 1: inference response body is missing" in missing.stdout


def test_tls_failures_and_other_log_lines_are_listed(tmp_path):
    tls_line = ("[14:48:59.500][127.0.0.1:43700] Client TLS handshake failed. The client does not trust "
                "the proxy's certificate for hidden.example.com (tlsv1 alert unknown ca)\n")
    failed = inventory(make_run(tmp_path / "a", good_stream(), log=ROUTINE_LOG + tls_line * 2))
    assert failed.returncode == 1
    assert "TLS handshake failures: 2\n  hidden.example.com x2" in failed.stdout
    assert "! TLS handshake failure for hidden.example.com x2" in failed.stdout

    odd_line = "[14:48:59.500][127.0.0.1:43700] error establishing server connection: [Errno -2] Name or service not known\n"
    listed = inventory(make_run(tmp_path / "b", good_stream(), log=ROUTINE_LOG + odd_line))
    assert listed.returncode == 0, listed.stdout
    assert "other lines that are not routine: 1\n  x1 error establishing server connection" in listed.stdout

    no_log = make_run(tmp_path / "c", good_stream())
    (no_log / "mitmdump.log").unlink()
    assert "! mitmdump.log is missing" in inventory(no_log).stdout


def test_classify_and_sanitize_units():
    inv = load_tool("inventory")
    assert inv.classify("POST", "api.anthropic.com", "/v1/messages?beta=true") == "inference"
    assert inv.classify("POST", "api.anthropic.com", "/v1/messages/count_tokens?beta=true") == "count_tokens"
    assert inv.classify("GET", "api.anthropic.com", "/v1/messages") == "UNKNOWN"
    assert inv.classify("POST", "api.anthropic.com.evil.test", "/v1/messages") == "UNKNOWN"
    assert inv.classify("POST", "http-intake.logs.us5.datadoghq.com", "/api/v2/logs") == "telemetry"
    assert inv.classify("GET", "api.githubcopilot.com", "/mcp/") == "mcp"
    assert inv.classify("DELETE", "api.githubcopilot.com", "/mcp/") == "UNKNOWN"
    assert inv.classify("GET", "api.anthropic.com", "/api/oauth/organizations/abc/skills/list-skills") == "skill_registry"
    assert inv.classify("GET", "api.anthropic.com", "/api/oauth/profile") == "account"
    # seen only in a recording made with the API key (F-043)
    assert inv.classify("GET", "api.anthropic.com", "/api/claude_code/settings") == "client_config"
    assert inv.classify("GET", "api.anthropic.com", "/api/claude_code/policy_limits") == "client_config"
    assert inv.classify("GET", "api.anthropic.com", "/api/claude_code/organizations/metrics_enabled") == "client_config"
    assert inv.classify("POST", "api.anthropic.com", "/api/claude_code/metrics") == "telemetry"
    assert inv.classify("GET", "api.anthropic.com", "/api/claude_code/metrics") == "UNKNOWN"
    assert inv.classify("GET", "downloads.claude.ai", "/model-catalog/v1/catalog.json") == "client_config"
    assert inv.classify("GET", "downloads.claude.ai", "/model-catalog/v1/catalog.json.raw-sig.json") == "client_config"
    assert inv.classify("GET", "downloads.claude.ai", "/model-catalog/v1/catalogXjson") == "UNKNOWN"
    assert inv.classify("GET", "downloads.claude.ai", "/model-catalog/v2/catalog.json") == "UNKNOWN"
    assert inv.classify("GET", "api.anthropic.com", "/api/oauth/profile/extra") == "UNKNOWN"
    assert inv.classify("GET", "api.anthropic.com", "/api/directory/plugins?limit=500&page=2") == "plugin_directory"
    assert inv.classify("GET", "downloads.claude.ai",
                        "/claude-code-releases/plugins/claude-plugins-official/latest") == "plugin_directory"
    assert inv.classify("GET", "downloads.claude.ai", "/claude-code-releases/other") == "UNKNOWN"
    assert inv.sanitize_path("/api/eval/sdk-AbCdEfGhIjKlMnOp") == "/api/eval/<id>"
    assert inv.sanitize_path("/api/claude_code_penguin_mode") == "/api/claude_code_penguin_mode"
    assert inv.sanitize_path("/a/123e4567-e89b-12d3-a456-426614174000/b?beta=true&limit=1000&q=me@x.y") \
        == "/a/<uuid>/b?beta=true&limit=1000&q=<v>"
    assert inv.parse_sse(b"event: a\r\ndata: 1\r\ndata: 2\r\n\r\n: c\n\ndata: x\n\n") == [("a", "1\n2"), ("message", "x")]


# ---- the first lines: auth kind and model -------------------------------------

def first_lines(done):
    return done.stdout.splitlines()[:3]


def test_first_lines_state_auth_and_model(tmp_path):
    asked = NAMED | {"auth_requested": "subscription", "model": "claude-test", "model_role": "dev-model"}
    done = inventory(make_run(tmp_path / "a", good_stream(), manifest_extra=asked))
    assert done.returncode == 0, done.stdout
    assert first_lines(done) == [
        "auth: subscription (from the traffic: oauth x1); asked: subscription",
        "model asked: claude-test (dev-model)",
        "model seen: requests claude-test x1; responses claude-test x1",
    ]

    # a recording made with the key, asked for by full id
    run = make_run(tmp_path / "b", good_stream(),
                   manifest_extra=NAMED | {"auth_requested": "key", "model": "claude-test", "model_role": None})
    (flow,) = read_flows(run)
    del flow.request.headers["authorization"]
    flow.request.headers["x-api-key"] = SECRET
    write_flows(run, [flow])
    done = inventory(run)
    assert done.returncode == 0, done.stdout
    assert first_lines(done)[:2] == ["auth: key (from the traffic: api_key x1); asked: key",
                                     "model asked: claude-test"]


def test_old_manifests_still_load(tmp_path):
    # tasks 001-006: neither the auth asked for nor a model
    old = inventory(make_run(tmp_path / "a", good_stream()))
    assert old.returncode == 0, old.stdout
    assert first_lines(old)[:2] == ["auth: subscription (from the traffic: oauth x1); asked: not recorded",
                                    "model asked: not recorded"]
    # tasks 007-009: "auth", and "model": null
    older = inventory(make_run(tmp_path / "b", good_stream(), manifest_extra=NAMED | {"auth": "subscription",
                                                                                      "model": None}))
    assert older.returncode == 0, older.stdout
    assert first_lines(older)[:2] == ["auth: subscription (from the traffic: oauth x1); asked: subscription",
                                      "model asked: not recorded"]
    # a recording made by hand
    manual = make_run(tmp_path / "c", good_stream())
    (manual / "manifest.json").unlink()
    done = inventory(manual)
    assert first_lines(done)[:2] == ["auth: subscription (from the traffic: oauth x1); asked: no manifest",
                                     "model asked: no manifest"]


# the role as a manifest written before 2026-12-07 spells it
ASKED = NAMED | {"auth_requested": "subscription", "model": "claude-test", "model_role": "dev"}


def test_main_request_with_another_model_is_a_problem(tmp_path):
    asked = ASKED | {"model": "claude-other-1-0", "model_role": "confirm"}
    done = inventory(make_run(tmp_path, good_stream(), manifest_extra=asked))
    assert done.returncode == 1
    assert first_lines(done)[1:] == ["model asked: claude-other-1-0 (confirm-model)",
                                     "model seen: requests claude-test x1; responses claude-test x1"]
    assert "! flow 1: main request names model claude-test, asked claude-other-1-0" in done.stdout
    assert "! flow 1: response to a main request names model claude-test, neither claude-other-1-0 nor that id " \
           "with a date suffix" in done.stdout


def with_response_model(tmp_path, model):
    events = good_events()
    events[0][1]["message"]["model"] = model
    return inventory(make_run(tmp_path, sse(*events), manifest_extra=ASKED))


def test_response_may_name_the_asked_id_with_a_date_suffix(tmp_path):
    done = with_response_model(tmp_path, "claude-test-20990101")
    assert done.returncode == 0, done.stdout
    assert first_lines(done)[2] == "model seen: requests claude-test x1; responses claude-test-20990101 x1"


@pytest.mark.parametrize("model", ["claude-test-2099", "claude-test-20990101-v2", "claude-testy", "claude-other",
                                   "claude-test-latest"])
def test_response_with_another_model_is_a_problem(tmp_path, model):
    done = with_response_model(tmp_path, model)
    assert done.returncode == 1
    assert f"! flow 1: response to a main request names model {model}, neither claude-test nor that id with a " \
           f"date suffix" in done.stdout


def test_other_request_classes_are_listed_not_flagged(tmp_path):
    def aside(cls, model, n):
        events = good_events()
        events[0][1]["message"] |= {"id": f"msg_aside{n}", "model": model + "-20990101"}
        flow = make_flow("api.anthropic.com", "POST", "/v1/messages?beta=true",
                         json.dumps({"model": model, "messages": []}).encode(), "text/event-stream")
        if cls is None:
            del flow.request.headers["x-claude-code-request-class"]
        else:
            flow.request.headers["x-claude-code-request-class"] = cls
        flow.response.raw_content = sse(*events)
        return flow

    extra = [aside("title", "claude-small-1-0", 1), aside("title", "claude-small-1-0", 2), aside(None, "claude-x-2-0", 3)]
    done = inventory(make_run(tmp_path, good_stream(), extra_flows=extra, manifest_extra=ASKED))
    assert done.stdout.splitlines()[:5] == [
        "auth: subscription (from the traffic: oauth x4); asked: subscription",
        "model asked: claude-test (dev-model)",
        "model seen: requests claude-test x1; responses claude-test x1",
        "model seen, class - (listed, not checked): requests claude-x-2-0 x1; responses claude-x-2-0-20990101 x1",
        "model seen, class title (listed, not checked): requests claude-small-1-0 x2; responses "
        "claude-small-1-0-20990101 x2",
    ]
    assert "names model" not in done.stdout


def test_asked_and_seen_auth_differ(tmp_path):
    done = inventory(make_run(tmp_path / "a", good_stream(), manifest_extra=NAMED | {"auth_requested": "key"}))
    assert done.returncode == 1
    assert first_lines(done)[0] == "auth: subscription (from the traffic: oauth x1); asked: key"
    assert "! auth asked key, the traffic shows subscription" in done.stdout

    run = make_run(tmp_path / "b", good_stream())
    (flow,) = read_flows(run)
    flow.request.headers["x-api-key"] = SECRET
    write_flows(run, [flow])
    done = inventory(run)
    assert done.returncode == 1
    assert first_lines(done)[0] == "auth: unknown (from the traffic: unknown x1); asked: not recorded"
    assert "! the inference requests do not show one known auth kind: unknown x1" in done.stdout
    assert SECRET not in done.stdout
