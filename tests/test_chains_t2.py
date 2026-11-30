"""Steps, chains and T2 on synthetic runs with several inference records."""

import json

import pytest

import rundata
from synthetic import (
    BODY_SENTINEL, T0, THREE_RECORDS, TWO_STEPS, chain_run, read_flows, run_tool, user, write_flows,
)

ALL_PASS_TWO = {"P1": "PASS", "P2.1": "PASS", "P2.2": "PASS", "T1": "PASS", "T2.1": "PASS",
                "T3.1": "PASS", "T3.2": "PASS"}


def check(run, expect_exit):
    """extract + verify; returns (rows, verify output, extract result)."""
    extracted = run_tool("extract", run)
    done = run_tool("verify", run)
    assert done.returncode == expect_exit, done.stdout + done.stderr
    rows = {line.split()[0]: line.split()[1] for line in done.stdout.splitlines() if not line.startswith(" ")}
    for text in ("First answer", "Second answer", "first prompt", BODY_SENTINEL, "Let me think"):
        assert text not in done.stdout and text not in extracted.stdout
    return rows, done.stdout, extracted


def change_request(run, flow_index, change):
    """Edit the JSON body of one request in the dump."""
    flows = read_flows(run)
    body = json.loads(flows[flow_index].request.raw_content)
    change(body)
    flows[flow_index].request.raw_content = json.dumps(body).encode()
    write_flows(run, flows)


def rewrite_cli(run, step, change):
    path = run / "steps" / f"{step:02d}" / "stdout.jsonl"
    events = change([json.loads(line) for line in path.read_text().splitlines()])
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


# ---- passing runs ---------------------------------------------------------

def test_two_steps_built_exactly_pass(tmp_path):
    run = chain_run(tmp_path)
    rows, out, extracted = check(run, expect_exit=0)
    assert rows == ALL_PASS_TWO
    assert "T2.1  PASS flows 1->2 (chain c1, steps 1->2): expected prefix of 2 messages matches" in out
    assert "new tail: user[text x1]; rules applied: R3 x1, R4 x1, R5 x1" in out
    assert "flow 1: step=1 chain=c1 position=1" in extracted.stdout
    assert "flow 2: step=2 chain=c1 position=2" in extracted.stdout

    index = json.loads((run / "extract" / "index.json").read_text())
    assert [(e["flow"], e["step"], e["chain"], e["position"]) for e in index["inference"]] == [
        (1, 1, "c1", 1), (2, 2, "c1", 2)]
    assert index["chains"] == [{"id": "c1", "session_id": "SENTINEL-SESSION", "agent_id": None,
                                "request_class": "main", "flows": [1, 2], "steps": [1, 2]}]
    assert index["chain_errors"] == []


def test_moved_cache_control_marker_is_rule_r1(tmp_path):
    run = chain_run(tmp_path, markers=True)
    rows, out, _ = check(run, expect_exit=0)
    assert rows == ALL_PASS_TWO
    assert "rules applied: R1 x1, R3 x1, R4 x1, R5 x1" in out
    (pair,) = [c for c in json.loads((run / "verify.json").read_text())["checks"] if c["id"] == "T2.1"]
    assert pair["rules"] == {"R1": 1, "R3": 1, "R4": 1, "R5": 1}
    assert [(d["path"], d["kind"]) for d in pair["details"] if d["rule"] == "R1"] == [
        ("messages[0].content[0].cache_control", "removed")]


def test_three_records_two_in_one_step(tmp_path):
    run = chain_run(tmp_path, THREE_RECORDS, markers=True)
    rows, out, _ = check(run, expect_exit=0)
    assert rows == ALL_PASS_TWO | {"T2.2": "PASS"}
    assert "T2.1  PASS flows 1->2 (chain c1, steps 1->1)" in out and "new tail: user[tool_result x1]" in out
    assert "T2.2  PASS flows 2->3 (chain c1, steps 1->2)" in out
    assert "P2.1  PASS 2 message id(s) match both ways" in out
    assert "T3.1  PASS flow 2:" in out and "T3.2  PASS flow 3:" in out


def test_single_record_run_skips_t2(tmp_path):
    rows, out, _ = check(chain_run(tmp_path, TWO_STEPS[:1]), expect_exit=0)
    assert rows == {"P1": "PASS", "P2.1": "PASS", "T1": "PASS", "T2": "SKIP", "T3.1": "PASS"}
    assert "T2    SKIP one record" in out


def test_without_manifest_steps_come_from_the_cli_output(tmp_path):
    run = chain_run(tmp_path)
    (run / "manifest.json").unlink()
    rows, _, extracted = check(run, expect_exit=0)
    assert rows == ALL_PASS_TWO
    assert "flow 2: step=2 chain=c1 position=2" in extracted.stdout


# ---- T2 must fail after each mutation of request N+1 ------------------------

def drop_earlier_message(body):
    del body["messages"][0]


def change_echoed_text(body):
    block = body["messages"][1]["content"][1]
    block["text"] = block["text"].replace("answer", "answeR")


def drop_echoed_thinking(body):
    del body["messages"][1]["content"][0]


def change_system_block(body):
    body["system"][1]["text"] += "!"


def remove_tool(body):
    del body["tools"][1]


def change_top_level_key(body):
    body["max_tokens"] = 200


def add_top_level_key(body):
    body["temperature"] = 0


@pytest.mark.parametrize("mutation, lines", [
    (drop_earlier_message, ["stops matching at messages[0]", "messages[0].role: changed, in user message"]),
    (change_echoed_text, ["stops matching at messages[1]",
                          "messages[1].content[1].text: changed, in assistant message, text block: string of 13 ",
                          "first difference at offset 11 [no rule]"]),
    (drop_echoed_thinking, ["stops matching at messages[1]", "messages[1].content[0].type: changed",
                            "messages[1].content[0].signature: removed", "messages[1].content[1]: removed"]),
    (change_system_block, ["expected prefix of 2 messages matches",
                           "system[1].text: changed, text block: string of 27 ", "-> string of 28 "]),
    (remove_tool, ["tools[1]: removed: object of 3 "]),
    (change_top_level_key, ["max_tokens: changed: number sha256 "]),
    (add_top_level_key, ["temperature: added: absent -> number sha256 "]),
])
def test_t2_fails_and_names_the_path(tmp_path, mutation, lines):
    run = chain_run(tmp_path)
    change_request(run, 1, mutation)
    rows, out, _ = check(run, expect_exit=1)
    assert rows == ALL_PASS_TWO | {"T2.1": "FAIL"}, out
    assert "difference(s) not covered by a rule" in out
    for line in lines:
        assert line in out, out


def test_r1_does_not_hide_other_changes_of_the_same_block(tmp_path):
    run = chain_run(tmp_path, markers=True)
    change_request(run, 1, lambda body: body["messages"][0]["content"][0].update(text="first prompT"))
    rows, out, _ = check(run, expect_exit=1)
    assert rows["T2.1"] == "FAIL" and "1 difference(s) not covered by a rule" in out
    assert "messages[0].content[0].text: changed" in out and "rules applied: R1 x1, R3 x1, R4 x1, R5 x1" in out


def test_t2_fails_when_the_previous_response_is_incomplete(tmp_path):
    run = chain_run(tmp_path)
    flows = read_flows(run)
    flows[0].response.raw_content = flows[0].response.raw_content.replace(b"event: message_stop", b"event: ping")
    write_flows(run, flows)
    rows, out, _ = check(run, expect_exit=1)
    assert rows["T2.1"] == "FAIL" and rows["T1"] == "FAIL"


# ---- structure errors -------------------------------------------------------

def test_record_outside_every_step_is_an_error(tmp_path):
    run = chain_run(tmp_path)
    flows = read_flows(run)
    flows[1].request.timestamp_start = T0 + 5000
    write_flows(run, flows)
    rows, out, extracted = check(run, expect_exit=1)
    assert extracted.returncode == 1
    assert "! flow 2: belongs to no step: the request started outside every step's time window" in extracted.stdout
    assert rows["T1"] == "FAIL" and "flow 2: belongs to no step" in out
    assert rows["P2.2"] == "FAIL" and rows["P2.1"] == "PASS"


def test_step_from_time_window_must_agree_with_the_cli_output(tmp_path):
    run = chain_run(tmp_path)
    flows = read_flows(run)
    flows[1].request.timestamp_start = T0 + 150  # inside the window of step 1
    write_flows(run, flows)
    extracted = run_tool("extract", run)
    assert extracted.returncode == 1
    assert "! flow 2: time window says step 1, but the CLI output of step 2 lists its message id" in extracted.stdout


def test_chain_with_a_gap_is_an_error(tmp_path):
    three_steps = [*TWO_STEPS, {"step": 3, "new": [user("third prompt")],
                                "blocks": [{"type": "text", "text": "Third answer."}]}]
    run = chain_run(tmp_path, three_steps)
    flows = read_flows(run)
    write_flows(run, [flows[0], flows[2]])
    rows, out, extracted = check(run, expect_exit=1)
    assert extracted.returncode == 1 and "! chain c1 has a gap: no record in step 2" in extracted.stdout
    assert rows["T2"] == "FAIL" and "T2    FAIL chain c1 has a gap: no record in step 2" in out
    assert rows["P2.2"] == "FAIL" and rows["T3.2"] == "FAIL"
    assert rows["P2.1"] == "PASS" and rows["P2.3"] == "PASS" and rows["T2.1"] == "FAIL"
    # the request of step 3 carries an assistant message that no logged response produced
    assert "messages[3]: added, in assistant message: absent -> object of 2 " in out
    assert "no logged response produced it [no rule]" in out


def test_missing_session_header_is_an_error(tmp_path):
    run = chain_run(tmp_path)
    flows = read_flows(run)
    del flows[1].request.headers["x-claude-code-session-id"]
    write_flows(run, flows)
    extracted = run_tool("extract", run)
    assert extracted.returncode == 1
    assert "! flow 2: no x-claude-code-session-id header: cannot be placed in a chain" in extracted.stdout


# ---- P2 and T3 are reported for the step they concern -------------------------

def test_errors_in_step_two_are_reported_for_step_two(tmp_path):
    run = chain_run(tmp_path / "a")
    rewrite_cli(run, 2, lambda events: events[:-1] + [events[-1] | {"result": "Second answer!"}])
    rows, out, _ = check(run, expect_exit=1)
    assert rows == ALL_PASS_TWO | {"T3.2": "FAIL"}
    assert "T3.2  FAIL flow 2: assembled text has 14 characters, CLI result 14, first difference at offset 13" in out

    run = chain_run(tmp_path / "b")
    rewrite_cli(run, 2, lambda events: [e for e in events if e["type"] != "assistant"])
    assert check(run, expect_exit=1)[0] == ALL_PASS_TWO | {"P2.2": "FAIL"}

    run = chain_run(tmp_path / "c")
    rewrite_cli(run, 2, lambda events: events[:-1] + [events[-1] | {"usage": events[-1]["usage"] | {"input_tokens": 9}}])
    rows, out, _ = check(run, expect_exit=1)
    assert rows == ALL_PASS_TWO | {"P2.2": "FAIL"} and "input_tokens: cli=9 log=3" in out

    run = chain_run(tmp_path / "d")
    rewrite_cli(run, 1, lambda events: events[:-1] + [events[-1] | {"result": "x"}])
    assert check(run, expect_exit=1)[0] == ALL_PASS_TWO | {"T3.1": "FAIL"}


# ---- units ------------------------------------------------------------------

def test_diff_json_describes_structure_only():
    before = {"a": [1, {"type": "text", "text": "secret words"}], "b": None, "gone": True}
    after = {"a": [1, {"type": "text", "text": "secret w0rds", "cache_control": {"type": "ephemeral"}}, 3],
             "b": "now a string", "new": {}}
    found = {d["path"]: d for d in rundata.diff_json(before, after, "root")}
    assert set(found) == {"root.a[1].text", "root.a[1].cache_control", "root.a[2]", "root.b", "root.gone", "root.new"}
    text = found["root.a[1].text"]
    assert (text["kind"], text["block_type"], text["first_difference"]) == ("changed", "text", 8)
    assert text["before"]["length"] == text["after"]["length"] == 12
    assert text["before"]["sha256"] != text["after"]["sha256"]
    assert (found["root.a[2]"]["kind"], found["root.gone"]["kind"]) == ("added", "removed")
    assert found["root.b"]["before"]["json_type"] == "null" and found["root.b"]["after"]["json_type"] == "string"
    assert "secret" not in json.dumps(list(found.values()))
    assert rundata.diff_json({"x": 1}, {"x": 1}, "root") == []
    assert rundata.diff_json(1, True, "root")[0]["kind"] == "changed"  # 1 == True in Python, not in JSON


@pytest.mark.parametrize("path, covered", [
    ("messages[3].content[0].cache_control", True),
    ("messages[3].content[0].cache_control.ttl", True),
    ("system[2].cache_control", True),
    ("tools[11].cache_control.scope", True),
    ("cache_control", False),
    ("messages[3].cache_control", False),
    ("messages[3].content[0].cache_controls", False),
    ("messages[3].content[0].text", False),
    ("metadata.cache_control", False),
])
def test_rule_r1_paths(path, covered):
    assert bool(rundata.R1_PATH.fullmatch(path)) is covered
