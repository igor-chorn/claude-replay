"""Rules R2-R5 of the T2 allow-list (docs/PLAN.md) on synthetic chains."""

import json

import pytest

from synthetic import THINKING, TWO_STEPS, billing_fields, billing_line, chain_run, read_flows, run_tool, user, write_flows

FIVE = [{"step": n, "new": [user(f"prompt {n}")],
         "blocks": ([THINKING] if n % 2 == 0 else []) + [{"type": "text", "text": f"Answer {n}."}]}
        for n in range(1, 6)]


def t2_rows(run):
    """extract + verify; the T2 rows (id -> status) and the whole verify output."""
    run_tool("extract", run)
    done = run_tool("verify", run)
    rows = {line.split()[0]: line.split()[1] for line in done.stdout.splitlines()
            if not line.startswith(" ") and line.startswith("T2")}
    return rows, done.stdout


def change_request(run, flow_index, change):
    flows = read_flows(run)
    body = json.loads(flows[flow_index].request.raw_content)
    change(body)
    flows[flow_index].request.raw_content = json.dumps(body).encode()
    write_flows(run, flows)


def billing(change):
    """A request mutation that edits the fields of the billing line in system[0]."""
    def mutate(body):
        fields = billing_fields(body["system"][0]["text"])
        change(fields)
        body["system"][0]["text"] = billing_line(fields)
    return mutate


def as_string(body):
    body["messages"][0]["content"] = body["messages"][0]["content"][0]["text"]


# ---- every rule passes on a pair built to match it -------------------------------

def test_r3_r4_r5_pass_on_predicted_values(tmp_path):
    rows, out = t2_rows(chain_run(tmp_path, FIVE))
    assert rows == {"T2.1": "PASS", "T2.2": "PASS", "T2.3": "PASS", "T2.4": "PASS"}
    assert out.count("rules applied: R3 x1, R4 x1, R5 x1") == 4


def test_r5_may_list_only_the_last_ids(tmp_path):
    run = chain_run(tmp_path, FIVE)
    change_request(run, 4, lambda body: body["data_flow"].update(
        previous_message_ids=body["data_flow"]["previous_message_ids"][-2:]))
    assert t2_rows(run)[0]["T2.4"] == "PASS"


def test_r2_one_text_block_and_a_string_are_the_same_content(tmp_path):
    # array in request N, string in request N+1 ...
    run = chain_run(tmp_path / "a", markers=True)
    change_request(run, 1, as_string)
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "PASS"} and "rules applied: R2 x1, R3 x1, R4 x1, R5 x1" in out
    # ... and the reverse
    run = chain_run(tmp_path / "b")
    change_request(run, 0, as_string)
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "PASS"} and "R2 x1" in out


# ---- R2 ------------------------------------------------------------------------

def one_character_off(body):
    body["messages"][0]["content"] = body["messages"][0]["content"][0]["text"].replace("first", "First")


@pytest.mark.parametrize("first_request, second_request, note", [
    (None, one_character_off, "the string differs from the text of the block"),
    (lambda body: body["messages"][0]["content"][0].update(citations=[]), as_string,
     "the block has a key besides type, text, cache_control: citations"),
    (lambda body: body["messages"][0]["content"].append({"type": "text", "text": "more"}), as_string,
     "the array does not hold exactly one text block"),
])
def test_r2_violations(tmp_path, first_request, second_request, note):
    run = chain_run(tmp_path)
    if first_request:
        change_request(run, 0, first_request)
    change_request(run, 1, second_request)
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"} and "(R2 violated)" in out
    assert f"messages[0].content: R2 violated: {note}, in user message: array of " in out
    assert "[R2 violated]" in out


def test_r2_does_not_apply_to_the_echoed_assistant_message(tmp_path):
    run = chain_run(tmp_path, [{**TWO_STEPS[0], "blocks": [{"type": "text", "text": "First answer."}]}, TWO_STEPS[1]])
    change_request(run, 1, lambda body: body["messages"][1].update(content="First answer."))
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"} and "messages[1].content: changed, in assistant message" in out
    assert "R2" not in out.split("T2.1")[1].split("rules applied")[1].splitlines()[0]


# ---- R3 ------------------------------------------------------------------------

@pytest.mark.parametrize("flow_index, change, note", [
    (1, lambda f: f.update(cc_prompt_id="another-prompt"),
     "cc_prompt_id is not the x-claude-code-prompt-id header of its request"),
    (1, lambda f: f.update(cc_prev_req="req_other"), "cc_prev_req is not the request-id header of the previous response"),
    (1, lambda f: f.pop("cc_prev_req"), "cc_prev_req is missing"),
    (0, lambda f: f.update(cc_prev_req="req_test0"), "first record of the chain (flow 1): cc_prev_req is present"),
    (0, lambda f: f.update(cc_turn_index="7"), "cc_turn_index decreased"),
    (1, lambda f: f.update(cch="ABCDE"), "cch is missing or not 5 hex characters"),
    (1, lambda f: f.update(cch="abcdef"), "cch is missing or not 5 hex characters"),
    (1, lambda f: f.update(cc_version="9.9.10.abc"), "field cc_version changed"),
    (1, lambda f: f.update(cc_extra="1"), "field cc_extra added"),
    (1, lambda f: f.pop("cc_turn_origin"), "field cc_turn_origin removed"),
])
def test_r3_violations(tmp_path, flow_index, change, note):
    run = chain_run(tmp_path)
    change_request(run, flow_index, billing(change))
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"} and "(R3 violated)" in out
    assert f"system[0].text: R3 violated: {note}: string of " in out


def test_r3_needs_a_billing_line(tmp_path):
    run = chain_run(tmp_path)
    change_request(run, 1, lambda body: body["system"][0].update(text="attribution"))
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"}
    assert "system[0].text: R3 violated: system[0].text of flow 2 is not a billing-header line" in out


def test_r3_unchanged_line_is_a_violation_too(tmp_path):
    """The line of request N copied into request N+1: nothing differs, but nothing is as predicted."""
    run = chain_run(tmp_path)
    first = json.loads(read_flows(run)[0].request.raw_content)["system"][0]["text"]
    change_request(run, 1, lambda body: body["system"][0].update(text=first))
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"}
    assert "R3 violated: cc_prompt_id is not the x-claude-code-prompt-id header of its request" in out
    assert "R3 violated: cc_prev_req is missing" in out


# ---- R4 ------------------------------------------------------------------------

@pytest.mark.parametrize("flow_index, change, note", [
    (1, lambda body: body["diagnostics"].update(previous_message_id="msg_other"),
     "it is not the message id of the previous response"),
    (1, lambda body: body["diagnostics"].update(previous_message_id=None),
     "it is not the message id of the previous response"),
    (1, lambda body: body["diagnostics"].pop("previous_message_id"), "it is missing"),
    (1, lambda body: body.pop("diagnostics"), "it is missing"),
    (0, lambda body: body["diagnostics"].update(previous_message_id="msg_test0"),
     "first record of the chain (flow 1): it is not null"),
])
def test_r4_violations(tmp_path, flow_index, change, note):
    run = chain_run(tmp_path)
    change_request(run, flow_index, change)
    rows, out = t2_rows(run)
    assert rows == {"T2.1": "FAIL"} and "(R4 violated)" in out
    assert f"diagnostics.previous_message_id: R4 violated: {note}: " in out


# ---- R5 ------------------------------------------------------------------------

def ids(change):
    def mutate(body):
        body["data_flow"]["previous_message_ids"] = change(body["data_flow"]["previous_message_ids"])
    return mutate


@pytest.mark.parametrize("flow_index, change, note", [
    (2, ids(lambda v: ["msg_unknown", v[1]]), "1 of its 2 entries is not the message id of an earlier response"),
    (2, ids(lambda v: [v[1], v[0]]), "its entries are not in chain order"),
    (2, ids(lambda v: [v[1], v[0]]), "its last entry is not the message id of the previous response"),
    (2, ids(lambda v: v[:1]), "its last entry is not the message id of the previous response"),
    (2, ids(lambda v: []), "it is empty or not a list"),
    (2, lambda body: body["data_flow"].pop("previous_message_ids"), "it is missing"),
    (0, ids(lambda v: ["msg_test0"]), "first record of the chain (flow 1): it is not empty"),
])
def test_r5_violations(tmp_path, flow_index, change, note):
    run = chain_run(tmp_path, FIVE[:3])
    change_request(run, flow_index, change)
    rows, out = t2_rows(run)
    failing = "T2.1" if flow_index == 0 else "T2.2"
    assert rows[failing] == "FAIL" and "(R5 violated)" in out
    assert f"data_flow.previous_message_ids: R5 violated: {note}" in out


# ---- a record missing from the middle of a chain --------------------------------

def test_missing_middle_record_is_caught_by_the_rules(tmp_path):
    run = chain_run(tmp_path, FIVE)
    flows = read_flows(run)
    write_flows(run, flows[:2] + flows[3:])
    rows, out = t2_rows(run)
    # pairs are now 1->2, 2->3 (was 2->4), 3->4
    assert rows["T2.1"] == "PASS" and rows["T2.2"] == "FAIL"
    broken = [line for line in out.splitlines() if line.startswith("T2.2")][0]
    assert "(R3, R4, R5 violated)" in broken
    # the pair after it is intact but still lists the id of the lost response
    assert rows["T2.3"] == "FAIL"
    assert "(R5 violated)" in [line for line in out.splitlines() if line.startswith("T2.3")][0]
    assert rows["T2"] == "FAIL" and "chain c1 has a gap: no record in step 3" in out
    assert "system[0].text: R3 violated: cc_prev_req is not the request-id header of the previous response" in out
    assert "diagnostics.previous_message_id: R4 violated: it is not the message id of the previous response" in out
    assert "data_flow.previous_message_ids: R5 violated: 1 of its 3 entries is not the message id of an earlier" in out
    # the prefix comparison sees it as well, as an assistant message nobody produced
    assert "no logged response produced it [no rule]" in out
