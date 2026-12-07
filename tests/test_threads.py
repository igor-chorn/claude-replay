"""Rules R6 and R7 of T2, and T4, on synthetic chains shaped like a tool loop of Claude Code (F-067):
a create request carries the whole conversation, a continue request only the tool results."""

import json

import pytest

from synthetic import THINKING, chain_run, note, read_flows, results, run_tool, tool_use, user, write_flows


def text(words: str) -> dict:
    return {"type": "text", "text": words}


# step 1: two calls in one response, then one more; step 2: one call; step 3: no tool
LOOP = [
    {"step": 1, "new": [user("first prompt"), note()], "blocks": [THINKING, tool_use(1), tool_use(2)]},
    {"step": 1, "new": [results(1, 2), note()], "blocks": [tool_use(3)]},
    {"step": 1, "new": [results(3), note()], "blocks": [text("First answer.")]},
    {"step": 2, "new": [user("second prompt"), note()], "blocks": [THINKING, tool_use(4)]},
    {"step": 2, "new": [results(4), note()], "blocks": [text("Second answer.")]},
    {"step": 3, "new": [user("third prompt"), note()], "blocks": [text("Third answer.")]},
]
KINDS = ["create", "continue", "continue", "create", "continue", "create"]
ALL_PASS = {row: "PASS" for row in ("P1", "P2.1", "P2.2", "P2.3", "T1", "T2.0", "T2.1", "T2.2", "T2.3", "T2.4",
                                    "T2.5", "T3.1", "T3.2", "T3.3", "T4.1", "T4.2")}


def loop_run(tmp_path):
    return chain_run(tmp_path, LOOP, threads=True)


def verify(run):
    """extract + verify: (rows as id -> status, the output of verify)."""
    run_tool("extract", run)
    done = run_tool("verify", run)
    rows = {line.split()[0]: line.split()[1] for line in done.stdout.splitlines()[1:] if not line.startswith(" ")}
    assert done.returncode == (1 if "FAIL" in rows.values() else 0), done.stdout + done.stderr
    for words in ("First answer", "first prompt", "file text", "/tmp/file-", "a note that travels"):
        assert words not in done.stdout
    return rows, done.stdout


def change_request(run, flow_index, change):
    flows = read_flows(run)
    body = json.loads(flows[flow_index].request.raw_content)
    change(body)
    flows[flow_index].request.raw_content = json.dumps(body).encode()
    write_flows(run, flows)


def change_cli(run, step, change):
    path = run / "cli_output" / f"{step:02d}" / "stdout.jsonl"
    events = change([json.loads(line) for line in path.read_text().splitlines()])
    path.write_text("".join(json.dumps(event) + "\n" for event in events))


def row(out, row_id):
    (line,) = [line for line in out.splitlines() if line.startswith(row_id + " ")]
    return line


def failing(rows):
    return {name for name, status in rows.items() if status == "FAIL"}


# ---- built to match: everything passes ------------------------------------------------

def test_a_tool_loop_passes_and_every_row_names_kind_and_rule(tmp_path):
    run = loop_run(tmp_path)
    rows, out = verify(run)
    assert rows == ALL_PASS
    assert "T2.0  PASS chain c1 starts at flow 1 (step 1): a create request, " in out
    for number, kinds, rule in [(1, "create -> continue", "R6"), (2, "continue -> continue", "R6"),
                                (3, "continue -> create", "R7"), (4, "create -> continue", "R6"),
                                (5, "continue -> create", "R7")]:
        assert f"flows {number}->{number + 1} (chain c1, steps " in row(out, f"T2.{number}")
        assert f"), {kinds}, {rule}: " in row(out, f"T2.{number}")
    for number in (1, 2, 4):
        assert row(out, f"T2.{number}").endswith("rules applied: R3 x1, R4 x1, R5 x1, R6 x5")
    assert "the request carries: user[tool_result x2], system[text x1]" in row(out, "T2.1")
    assert "the other keys equal those of the create request of flow 4 or are as the rules predict" in row(out, "T2.4")
    # a create request after a loop: the conversation is rebuilt from the create request and what followed it
    assert ("R7: expected prefix of 9 messages (rebuilt from the create request of flow 1 and 2 continue request(s) "
            "since) matches; system, tools and other keys equal or as the rules predict; new tail: user[text x1], "
            "system[text x1]; rules applied: R3 x1, R4 x1, R5 x1, R7 x1") in row(out, "T2.3")
    assert "expected prefix of 15 messages (rebuilt from the create request of flow 4 and 1 continue" in row(out, "T2.5")
    checks = {check["id"]: check for check in json.loads((run / "verify.json").read_text())["checks"]}
    assert (checks["T2.1"]["kinds"], checks["T2.1"]["checked_by"]) == (["create", "continue"], "R6")
    assert (checks["T2.3"]["kinds"], checks["T2.3"]["checked_by"]) == (["continue", "create"], "R7")
    assert checks["T2.3"]["rules"] == {"R3": 1, "R4": 1, "R5": 1, "R7": 1}


def test_index_names_the_kind_and_the_records_of_the_conversation(tmp_path):
    run = loop_run(tmp_path)
    extracted = run_tool("extract", run)
    index = json.loads((run / "extract" / "index.json").read_text())
    assert [entry["kind"] for entry in index["inference"]] == KINDS
    assert [entry["conversation"] for entry in index["inference"]] == [[1], [1, 2], [1, 2, 3], [4], [4, 5], [6]]
    assert "record=2 kind=continue class=main" in extracted.stdout
    assert "record=4 kind=create class=main" in extracted.stdout


def test_a_loop_without_data_flow_passes(tmp_path):
    """A recording made with the API key has no data_flow (F-042): the edges part of R6 and R7 does not apply."""
    run = loop_run(tmp_path)
    for index in range(len(LOOP)):
        change_request(run, index, lambda body: body.pop("data_flow"))
    rows, out = verify(run)
    assert rows == ALL_PASS
    assert row(out, "T2.1").endswith("rules applied: R3 x1, R4 x1, R6 x4; R5 not applicable (no data_flow in the chain)")
    assert row(out, "T2.3").endswith("rules applied: R3 x1, R4 x1; R5 not applicable (no data_flow in the chain)")


def test_a_loop_of_create_requests_is_checked_by_r7_alone(tmp_path):
    """No thread key at all: every request carries the whole conversation, tool results included."""
    rows, out = verify(chain_run(tmp_path, LOOP))
    assert rows == ALL_PASS
    assert all(f"), create -> create, R7: " in row(out, f"T2.{number}") for number in range(1, 6))
    assert "R6" not in out and "new tail: user[tool_result x2], system[text x1]" in row(out, "T2.1")


# ---- R6: a continue request ---------------------------------------------------------------

def tool_results(body):
    return body["messages"][0]["content"]


def duplicate_first_result(body):
    tool_results(body).append(dict(tool_results(body)[0]))


def another_role_after_results(body):
    body["messages"].append({"role": "assistant", "content": [{"type": "text", "text": "x"}]})


@pytest.mark.parametrize("change, complaint", [
    (lambda body: body["thread"].update(previous_message_id="msg_other"),
     "thread: R6 violated: previous_message_id is not the message id of the previous response"),
    (lambda body: body["thread"].pop("previous_message_id"), "thread: R6 violated: previous_message_id is missing"),
    (lambda body: body["thread"].update(scope="x"),
     "thread: R6 violated: it has a key besides type and previous_message_id: scope"),
    (lambda body: tool_results(body)[1].update(tool_use_id="toolu_9"),
     "messages: R6 violated: 1 tool_result block(s) name a tool_use id that the previous response does not have"),
    (lambda body: tool_results(body).pop(),
     "messages: R6 violated: 1 tool_result block(s) for the 2 tool_use block(s) of the previous response"),
    (duplicate_first_result,
     "messages: R6 violated: 3 tool_result block(s) for the 2 tool_use block(s) of the previous response"),
    (lambda body: tool_results(body).reverse(),
     "messages: R6 violated: the tool_result blocks are not in the order of the tool_use blocks"),
    (lambda body: tool_results(body).insert(0, {"type": "text", "text": "x"}),
     "messages: R6 violated: the first message is not a user message of tool_result blocks only"),
    (another_role_after_results,
     "messages: R6 violated: messages[2] is a assistant message: only system-role messages may follow"),
    (lambda body: body.update(tools=[]), "tools: R6 violated: it is present"),
    (lambda body: body["system"].append({"type": "text", "text": "more"}),
     "system: R6 violated: it has 2 blocks, not the billing line alone"),
    (lambda body: body["data_flow"]["edges"].pop(),
     "data_flow.edges: R6 violated: it does not have one entry per tool result"),
    (lambda body: body["data_flow"]["edges"].reverse(),
     "data_flow.edges: R6 violated: it does not have one entry per tool result"),
])
def test_r6_violations(tmp_path, change, complaint):
    run = loop_run(tmp_path)
    change_request(run, 1, change)
    rows, out = verify(run)
    assert rows["T2.1"] == "FAIL" and "(R6 violated)" in row(out, "T2.1"), out
    assert complaint in out and "[R6 violated]" in out
    # the requests around it were not touched
    assert rows["T2.0"] == "PASS" and rows["T2.4"] == "PASS"


@pytest.mark.parametrize("change, line", [
    (lambda body: body.update(max_tokens=200), "max_tokens: changed: number sha256 "),
    (lambda body: body.pop("thinking"), "thinking: removed, adaptive block: object of 1 "),
    (lambda body: body["system"][0].update(cache_control={"type": "ephemeral"}),
     "system[0].cache_control: added, ephemeral block: absent -> object of 1 "),
    (lambda body: body["data_flow"].update(complete=False), "data_flow.complete: changed: boolean sha256 "),
])
def test_a_continue_request_keeps_the_other_keys_of_its_create_request(tmp_path, change, line):
    run = loop_run(tmp_path)
    change_request(run, 2, change)
    rows, out = verify(run)
    assert failing(rows) == {"T2.2"} and line in out and "[no rule]" in out
    assert "1 difference(s) not covered by a rule; the request carries: user[tool_result x1]" in row(out, "T2.2")


def test_r3_r4_r5_hold_in_a_continue_request(tmp_path):
    run = loop_run(tmp_path)

    def stale(body):
        body["diagnostics"]["previous_message_id"] = "msg_test1"
        body["data_flow"]["previous_message_ids"] = ["msg_test1"]

    change_request(run, 2, stale)
    rows, out = verify(run)
    assert failing(rows) == {"T2.2"} and "(R4, R5 violated)" in row(out, "T2.2")


# ---- R7: a create request after a loop --------------------------------------------------------

def drop_tool_exchange(body):
    # the second call of step 1: the assistant message with tool_use 3, its results and the note after them
    assert [m["role"] for m in body["messages"][5:8]] == ["assistant", "user", "system"]
    del body["messages"][5:8]


def change_echoed_input(body):
    block = body["messages"][5]["content"][0]
    assert block["type"] == "tool_use"
    block["input"]["file_path"] = block["input"]["file_path"].replace("file-3", "file-4")


def change_tool_result(body):
    block = body["messages"][6]["content"][0]
    assert block["type"] == "tool_result"
    block["content"] = block["content"].replace("file text", "file test")


@pytest.mark.parametrize("change, lines, also", [
    (drop_tool_exchange, ["R7: 11 difference(s) not covered by a rule; expected prefix of 9 messages (rebuilt from "
                          "the create request of flow 1 and 2 continue request(s) since) stops matching at "
                          "messages[5]"], set()),
    (change_echoed_input, ["stops matching at messages[5]",
                           "messages[5].content[0].input.file_path: changed, in assistant message, tool_use block: "
                           "string of 11 ", "first difference at offset 10 [no rule]"], set()),
    # T4 sees it too: the same tool result now has two contents
    (change_tool_result, ["stops matching at messages[6]",
                          "messages[6].content[0].content: changed, in user message, tool_result block: string of 11 ",
                          "first difference at offset 7 [no rule]"], {"T4.1"}),
    (lambda body: body["data_flow"]["edges"].pop(0),
     ["(R7 violated)", "data_flow.edges: R7 violated: it is not the edges of the previous create request followed "
                       "by those of the continue requests since"], set()),
    (lambda body: body["tools"].pop(), ["tools[1]: removed: object of 3 "], set()),
    (lambda body: body["system"][1].update(text="another prompt"), ["system[1].text: changed, text block: "], set()),
])
def test_r7_violations(tmp_path, change, lines, also):
    run = loop_run(tmp_path)
    change_request(run, 3, change)
    rows, out = verify(run)
    # the next create request is rebuilt from this one, so it no longer fits either
    assert failing(rows) == {"T2.3", "T2.5"} | also, out
    assert "continue -> create, R7: " in row(out, "T2.3")
    for line in lines:
        assert line in out, out


def test_r7_applies_r2_to_messages_that_came_from_a_request_only(tmp_path):
    run = loop_run(tmp_path)

    def notes_as_strings(body):
        for index in (1, 4, 7):   # the notes of the create request and of both continue requests
            assert body["messages"][index]["role"] == "system"
            body["messages"][index]["content"] = body["messages"][index]["content"][0]["text"]

    change_request(run, 3, notes_as_strings)
    rows, out = verify(run)
    assert rows == ALL_PASS and row(out, "T2.3").endswith("rules applied: R2 x3, R3 x1, R4 x1, R5 x1, R7 x1")


# ---- the kind of a request ---------------------------------------------------------------

def test_a_thread_type_that_is_neither_create_nor_continue_fails(tmp_path):
    run = loop_run(tmp_path)
    change_request(run, 1, lambda body: body["thread"].update(type="resume"))
    rows, out = verify(run)
    # the request itself, and the two that build on it
    assert failing(rows) == {"T2.1", "T2.2", "T2.3"}
    assert all(f"T2.{n}  FAIL" in out and "thread.type of flow 2 is neither create nor continue" in row(out, f"T2.{n}")
               for n in (1, 2, 3))
    index = json.loads((run / "extract" / "index.json").read_text())
    assert [(e["kind"], e["conversation"]) for e in index["inference"]][:3] == [
        ("create", [1]), (None, None), ("continue", None)]


@pytest.mark.parametrize("without, complaint", [
    ([5], "thread is in 5 of the 6 requests of the chain, not in all or in none"),
    ([0, 3, 5], "thread is in 3 of the 6 requests of the chain, not in all or in none"),
])
def test_a_chain_that_mixes_requests_with_and_without_thread_fails(tmp_path, without, complaint):
    run = loop_run(tmp_path)
    for index in without:
        change_request(run, index, lambda body: body.pop("thread"))
    rows, out = verify(run)
    assert rows["T2.0"] == "FAIL" and f"R0 violated: {complaint}" in row(out, "T2.0")


def test_a_chain_cannot_start_with_a_continue_request(tmp_path):
    run = loop_run(tmp_path)
    write_flows(run, read_flows(run)[1:])
    rows, out = verify(run)
    assert rows["T2.0"] == "FAIL"
    assert "the first request is not a create request: thread.type is continue" in row(out, "T2.0")
    assert "T2.1  FAIL flows 1->2 (chain c1, steps 1->1): no create request before it in the chain" in out


# ---- T4: tool results in requests against the CLI's user events -----------------------------

def test_t4_one_row_per_step_with_tool_results(tmp_path):
    rows, out = verify(loop_run(tmp_path))
    assert rows["T4.1"] == rows["T4.2"] == "PASS" and "T4.3" not in rows
    # the three results of step 1 come back in the create requests of steps 2 and 3
    assert row(out, "T4.1") == ("T4.1  PASS 3 tool result(s) first sent in this step, 9 time(s) in all requests of the "
                                "run: content equals the CLI user event of the same tool_use_id (sha256) in 3 of 3; "
                                "all 3 tool-result user event(s) of the CLI output are in a request")
    assert "T4.2  PASS 1 tool result(s) first sent in this step, 2 time(s)" in out


def cli_results(events):
    return [event for event in events if event["type"] == "user"]


def other_content(events):
    cli_results(events)[1]["message"]["content"][0]["content"] += "!"
    return events


def event_without_request(events):
    extra = json.loads(json.dumps(cli_results(events)[0]))
    extra["message"]["content"][0]["tool_use_id"] = "toolu_77"
    return [*events[:-1], extra, events[-1]]


RESULT_EVENT = {"type": "user", "message": {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_88", "content": "nobody asked", "is_error": False}]}}


def event_twice(events):
    return [*events[:-1], cli_results(events)[0], events[-1]]


@pytest.mark.parametrize("step, change, complaint", [
    (1, other_content, "1 tool result(s) differ in content from the CLI user event of the same tool_use_id"),
    (2, event_without_request, "1 tool-result user event(s) of the CLI output are in no request"),
    (2, lambda events: [event for event in events if event["type"] != "user"],
     "1 tool result(s) in requests have no user event in the CLI output"),
    (1, event_twice, "1 tool_use id(s) have more than one user event in the CLI output"),
    # a step without tool calls of its own gets a row once the CLI reports a tool result there
    (3, lambda events: [*events[:-1], RESULT_EVENT, events[-1]],
     "1 tool-result user event(s) of the CLI output are in no request"),
])
def test_t4_failures(tmp_path, step, change, complaint):
    run = loop_run(tmp_path)
    change_cli(run, step, change)
    rows, out = verify(run)
    assert failing(rows) == {f"T4.{step}"} and complaint in row(out, f"T4.{step}"), out


def test_t4_a_result_reported_in_another_step(tmp_path):
    run = loop_run(tmp_path)
    moved = []

    def take(events):
        moved.extend(cli_results(events))
        return [event for event in events if event["type"] != "user"]

    change_cli(run, 2, take)
    change_cli(run, 3, lambda events: [*events[:-1], *moved, events[-1]])
    rows, out = verify(run)
    assert failing(rows) == {"T4.2", "T4.3"}
    assert "1 tool result(s) have their CLI user event in another step" in row(out, "T4.2")
    assert "are for a tool result that a request of another step sent first" in row(out, "T4.3")


def test_t4_sees_a_tool_result_changed_in_a_continue_request(tmp_path):
    """Nothing else can when no create request follows: the content of a tool result is new content to T2."""
    run = chain_run(tmp_path, LOOP[:5], threads=True)
    change_request(run, 4, lambda body: tool_results(body)[0].update(content="file tex 4"))
    rows, out = verify(run)
    assert failing(rows) == {"T4.2"}
    assert "1 tool result(s) differ in content from the CLI user event" in row(out, "T4.2")


# ---- R1: a tool_result block loses its cache marker when it comes back as history ----------

MARKER = {"type": "ephemeral"}


def marked_results(run, flow_index, block=-1, key="cache_control", value=MARKER):
    """Give a tool_result block of a continue request a key, as Claude Code sends the cache marker
    on the last block of a request that ends with tool results (F-092)."""
    change_request(run, flow_index, lambda body: body["messages"][0]["content"][block].update({key: value}))


def row_and_differences(out, row_id):
    """The line of a row and the lines of its uncovered differences, which follow it."""
    lines = out.splitlines()
    at = lines.index(row(out, row_id))
    rest = [line for line in lines[at + 1:]]
    return "\n".join([lines[at], *rest[:next((i for i, line in enumerate(rest) if not line.startswith(" ")), len(rest))]])


def test_r1_covers_a_cache_marker_that_a_tool_result_block_had_when_it_was_sent(tmp_path):
    run = loop_run(tmp_path)
    marked_results(run, 1)   # results(1, 2): the marker on the second block
    marked_results(run, 2)   # results(3)
    marked_results(run, 4)   # results(4), step 2
    rows, out = verify(run)
    assert rows == ALL_PASS
    # the create request of step 2 holds both blocks of step 1 without the marker, that of step 3 all three
    assert "rules applied: R1 x2, R3 x1, R4 x1, R5 x1, R7 x1" in row(out, "T2.3")
    assert "rules applied: R1 x1, R3 x1, R4 x1, R5 x1, R7 x1" in row(out, "T2.5")
    assert "R1" not in row(out, "T2.1") and "R1" not in row(out, "T2.2") and "R1" not in row(out, "T2.4")


def test_without_a_marker_r1_is_not_counted(tmp_path):
    rows, out = verify(loop_run(tmp_path))
    assert rows == ALL_PASS and "R1" not in out


@pytest.mark.parametrize("change, path", [
    # a marker that appears where none was sent
    (lambda body: body["messages"][3]["content"][0].update(cache_control=MARKER),
     "messages[3].content[0].cache_control: added"),
    # the marker stays, with another value
    (lambda body: body["messages"][6]["content"][0].update(cache_control={"type": "ephemeral", "ttl": "1h"}),
     "messages[6].content[0].cache_control.ttl: added"),
])
def test_r1_goes_one_way_only(tmp_path, change, path):
    run = loop_run(tmp_path)
    marked_results(run, 2)
    change_request(run, 3, change)
    rows, out = verify(run)
    found = row_and_differences(out, "T2.3")
    assert "T2.3" in failing(rows) and "1 difference(s) not covered by a rule" in found
    assert f"{path}, " in found and found.endswith("[no rule]")


def test_r1_covers_no_other_key(tmp_path):
    run = loop_run(tmp_path)
    marked_results(run, 2, key="citations", value={"enabled": True})
    rows, out = verify(run)
    assert failing(rows) == {"T2.3"}
    assert "messages[6].content[0].citations: removed" in out and "R1" not in row(out, "T2.3")


def test_r1_covers_no_other_kind_of_block(tmp_path):
    """A marker on one of two text blocks of a prompt is not R2 (one block only) and not R1."""
    records = [dict(record) for record in LOOP]
    records[0] = records[0] | {"new": [{"role": "user", "content": [text("first prompt"), text("more of it")]}, note()]}
    run = chain_run(tmp_path, records, threads=True)
    change_request(run, 0, lambda body: body["messages"][0]["content"][1].update(cache_control=MARKER))
    rows, out = verify(run)
    assert failing(rows) == {"T2.3"}
    assert "messages[0].content[1].cache_control: removed" in out and "R1" not in row(out, "T2.3")


def test_r1_needs_the_block_to_be_equal_otherwise(tmp_path):
    run = loop_run(tmp_path)
    marked_results(run, 2)
    change_request(run, 3, lambda body: body["messages"][6]["content"][0].update(content="another result"))
    rows, out = verify(run)
    assert "T2.3" in failing(rows) and "R1" not in row(out, "T2.3")
    assert "messages[6].content[0].cache_control: removed" in out and "messages[6].content[0].content: changed" in out
