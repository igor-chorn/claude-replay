"""tools/show: one packet of a run, of the recording or of a stored replay, on invented texts."""

import contextlib
import io
import json
import subprocess
import sys
import types

import pytest

from conftest import TOOLS, load_tool
from replay_setup import (  # noqa: F401
    BAD_REQUEST, OWN_THINKING, Setup, answer, api, busy_reply, call, marked, say, text_reply,
)
from synthetic import BODY_SENTINEL, user

show = load_tool("show")

LISTING = "\n".join(f"listing line {n} of the invented directory" for n in range(1, 501))
THOUGHT = {"type": "thinking", "thinking": "First the directory,\nthen the file.", "signature": "c2lnbmF0dXJlLW9uZQ=="}
SILENT = {"type": "thinking", "thinking": "", "signature": "c2lnbmF0dXJlLXR3bw=="}
BASH = {"type": "tool_use", "id": "toolu_1", "name": "Bash",
        "input": {"command": "ls -la /invented\nwc -l notes.txt", "description": "look around"}}
READ = {"type": "tool_use", "id": "toolu_2", "name": "Read", "input": {"file_path": "/invented/notes.txt", "limit": 5}}
RESULTS = {"role": "user", "content": [
    {"type": "tool_result", "tool_use_id": "toolu_1", "content": LISTING, "is_error": False},
    {"type": "tool_result", "tool_use_id": "toolu_2", "is_error": True,
     "content": [{"type": "text", "text": "No such file: notes.txt"}]}]}
# a tool loop of one step and a second step: create, continue, create (the synthetic recorded streams
# all say end_turn; the answers of the fake API say tool_use where they call a tool)
SHOWN = [
    {"step": 1, "new": [user("INVENTED PROMPT ONE"), marked("INVENTED NOTE ONE")], "blocks": [THOUGHT, BASH, READ]},
    {"step": 1, "new": [RESULTS, marked("INVENTED NOTE TWO")],
     "blocks": [SILENT, say("INVENTED ANSWER ONE\nwith a second line")]},
    {"step": 2, "new": [user("INVENTED PROMPT TWO"), marked("INVENTED NOTE THREE")],
     "blocks": [say("INVENTED ANSWER TWO")]},
]
# a third step after a plain one: its history is one request and its answer
FOUR = SHOWN + [{"step": 3, "new": [user("INVENTED PROMPT THREE"), marked("INVENTED NOTE FOUR")],
                 "blocks": [say("INVENTED ANSWER THREE")]}]
SIGNATURES = (THOUGHT["signature"], SILENT["signature"], OWN_THINKING["signature"])
NO_HISTORY = " · no history: a continue request carries only what is new"
USAGE = "in 3 / 10 / 20 · out 5"
I = " " * 19
CALLS = f"""\
    [0] thinking   35 chars · signature 20 chars
{I}First the directory,
{I}then the file.
    [1] tool_use   Bash
{I}ls -la /invented
{I}wc -l notes.txt
{I}also: {{"description": "look around"}}
    [2] tool_use   Read
{I}{{
{I}  "file_path": "/invented/notes.txt",
{I}  "limit": 5
{I}}}
"""
LISTED = "".join(f"{I}listing line {n} of the invented directory\n" for n in range(1, 501))
# the first 500 chars of the listing, and the line that says how much is left out
LISTED_CUT = "".join(f"{I}{line}\n" for line in LISTING[:500].split("\n")) + \
    f"{I}… {len(LISTING) - 500:,} more chars (--cut 0 prints them)\n"
ANSWERED = """\
    [0] user       tool_result · answers Bash call of flow 1 · 500 lines, %s B
%s        +          tool_result · answers Read call of flow 1 · 1 line, 23 B · error
%sNo such file: notes.txt
"""
ANSWERED, ANSWERED_CUT = (ANSWERED % (f"{len(LISTING):,}", listed, I) for listed in (LISTED, LISTED_CUT))
COLUMNS = ["flow", "record", "step", "case", "chain", "class", "kind", "size", "status", "stop", "in", "out"]


def run_show(*arguments):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = show.main([str(argument) for argument in arguments])
        except SystemExit as stop:
            code = stop.code
    return types.SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())


def shown_ok(*arguments) -> str:
    done = run_show(*arguments)
    assert done.returncode == 0 and done.stderr == "", done.stderr
    assert not done.stdout.startswith(("created", "updated"))
    for signature in SIGNATURES:
        assert signature not in done.stdout
    return done.stdout


def refused(*arguments) -> str:
    done = run_show(*arguments)
    assert done.returncode == 2 and done.stdout == ""
    return done.stderr


def size(setup, flow) -> str:
    return f"{len(setup.recorded[flow - 1]):,} B"


def head(setup, flow, since=None) -> str:
    """The lines before the messages of a recorded request, written out from its body; with `since`,
    as the increment prints them when system and tools are those of that packet."""
    body = json.loads(setup.recorded[flow - 1])
    lines = [f"  system  {len(body['system'])}"]
    for n, block in enumerate(body["system"]):
        lines += [f"    [{n}] text       {len(block['text'])} chars" + (" · cache marker" if "cache_control" in block
                                                                       else ""), I + block["text"]]
    lines += ["  tools  2", "    Read, Write"] if "tools" in body else ["  tools  absent"]
    if since:
        lines = lines[:3] + [f"    [1] unchanged since {since}", f"  tools  2 · unchanged since {since}"]
    return "\n".join(lines + ["  thread  " + json.dumps(body["thread"])]) + "\n"


def rerecord(setup, flow, change) -> int:
    """Change the recorded request body of a flow and extract again. Returns the new size."""
    body = json.loads(setup.flows[flow - 1].request.raw_content)
    change(body)
    setup.flows[flow - 1].request.content = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    setup.prepare()
    return len(setup.flows[flow - 1].request.raw_content)


@pytest.fixture
def shown(tmp_path, api):
    return Setup(tmp_path, api, records=SHOWN, threads=True, shaped=True)


@pytest.fixture
def four(tmp_path, api):
    return Setup(tmp_path, api, records=FOUR, threads=True, shaped=True)


def own_session(setup, *extra):
    """A session that follows the script, with answers and ids of its own."""
    return setup.session([answer(1, OWN_THINKING, call(1), call(2, "Read")), answer(2, say("OWN ANSWER ONE")),
                          answer(3, say("OWN ANSWER TWO"))], *extra)


# ---- the list -------------------------------------------------------------------------

def test_the_list_has_every_inference_flow_once(shown):
    lines = [line.split() for line in shown_ok(shown.run).splitlines()]
    assert lines[0] == COLUMNS
    assert lines[1:] == [
        ["1", "1", "1", "A1", "c1", "main", "create", *size(shown, 1).split(), "200", "end_turn", "33", "5"],
        ["2", "2", "1", "A1", "c1", "main", "continue", *size(shown, 2).split(), "200", "end_turn", "33", "5"],
        ["3", "3", "2", "-", "c1", "main", "create", *size(shown, 3).split(), "200", "end_turn", "33", "5"]]


def test_chains_of_other_classes_are_listed_and_a_recording_that_fails_verify_is_shown(shown):
    aside = shown.flows[2].copy()
    aside.request.headers["x-claude-code-request-class"] = "aux"
    aside.request.raw_content = aside.request.raw_content.replace(b'"max_tokens":100', b'"max_tokens":7')
    aside.request.timestamp_start = shown.flows[2].request.timestamp_start + 1
    shown.flows.append(aside)
    assert shown.prepare() == 1   # the aside is no valid chain start: verify has a FAIL
    lines = [line.split() for line in shown_ok(shown.run).splitlines()]
    assert [(line[0], line[4], line[5], line[6]) for line in lines[1:]] == [
        ("1", "c1", "main", "create"), ("2", "c1", "main", "continue"), ("3", "c1", "main", "create"),
        ("4", "c2", "aux", "create")]
    assert shown_ok(shown.run, 4).splitlines()[-1] == "    [0] text       INVENTED ANSWER TWO"
    (shown.run / "verify.json").unlink()
    assert "INVENTED PROMPT ONE" in shown_ok(shown.run, 1)


# ---- one packet of the recording ----------------------------------------------------------

def test_a_first_create_packet_and_a_response_with_two_tool_calls(shown):
    assert shown_ok(shown.run, 1) == f"""\
REQUEST  {size(shown, 1)}
{head(shown, 1)}  messages  2
    [0] user       text, 19 chars
{I}INVENTED PROMPT ONE
    [1] system     text, 17 chars · cache marker
{I}INVENTED NOTE ONE

RESPONSE  200 · stop: end_turn · {USAGE}
{CALLS}"""


def test_a_continue_packet_says_it_has_no_history_and_names_the_flow_each_tool_result_answers(shown):
    expected = f"""\
REQUEST  {size(shown, 2)}
{head(shown, 2)}  messages  2{NO_HISTORY}
%s    [1] system     text, 17 chars · cache marker
{I}INVENTED NOTE TWO

RESPONSE  200 · stop: end_turn · {USAGE}
    [0] thinking   0 chars · signature 20 chars
    [1] text       INVENTED ANSWER ONE
{I}with a second line
"""
    assert shown_ok(shown.run, 2) == expected % ANSWERED_CUT
    out = shown_ok(shown.run, 2, "--cut", 0)
    assert out == expected % ANSWERED
    assert shown_ok(shown.run, 2, "--history") == shown_ok(shown.run, 2)
    assert sum(line.startswith(f"{I}listing line ") for line in out.splitlines()) == 500


def test_history_prints_every_message_of_a_later_create_packet_in_order(shown):
    assert shown_ok(shown.run, 3, "--history", "--cut", 0) == f"""\
REQUEST  {size(shown, 3)}
{head(shown, 3)}  messages  8
    [0] user       text, 19 chars
{I}INVENTED PROMPT ONE
    [1] system     text, 17 chars
{I}INVENTED NOTE ONE
    [2] assistant  thinking, 35 chars · signature 20 chars
{I}First the directory,
{I}then the file.
        +          tool_use Bash
{I}ls -la /invented
{I}wc -l notes.txt
{I}also: {{"description": "look around"}}
        +          tool_use Read
{I}{{
{I}  "file_path": "/invented/notes.txt",
{I}  "limit": 5
{I}}}
{ANSWERED.replace("[0] user", "[3] user")}    [4] system     text, 17 chars
{I}INVENTED NOTE TWO
    [5] assistant  thinking, 0 chars · signature 20 chars
        +          text, 38 chars
{I}INVENTED ANSWER ONE
{I}with a second line
    [6] user       text, 19 chars
{I}INVENTED PROMPT TWO
    [7] system     text, 19 chars · cache marker
{I}INVENTED NOTE THREE

RESPONSE  200 · stop: end_turn · {USAGE}
    [0] text       INVENTED ANSWER TWO
"""


TAIL_3 = f"""\
    [6] user       text, 19 chars
{I}INVENTED PROMPT TWO
    [7] system     text, 19 chars · cache marker
{I}INVENTED NOTE THREE

RESPONSE  200 · stop: end_turn · {USAGE}
    [0] text       INVENTED ANSWER TWO
"""


def test_the_increment_of_a_later_create_packet_is_one_line_of_history_and_what_is_new(four):
    # after a tool loop: the requests and answers of both flows of the loop add up to the history
    assert shown_ok(four.run, 3) == f"""\
REQUEST  {size(four, 3)}
{head(four, 3, "flow 1")}  messages  8
    history: 6 messages = requests of flows 1, 2 + their answers
{TAIL_3}"""
    # after a plain step: one request and its answer
    assert shown_ok(four.run, 4) == f"""\
REQUEST  {size(four, 4)}
{head(four, 4, "flow 3")}  messages  11
    history: 9 messages = request of flow 3 + its answer
    [9] user       text, 21 chars
{I}INVENTED PROMPT THREE
    [10] system    text, 18 chars · cache marker
{I}INVENTED NOTE FOUR

RESPONSE  200 · stop: end_turn · {USAGE}
    [0] text       INVENTED ANSWER THREE
"""
    # the first request of the chain has nothing before it: all of it is printed, and nothing says history
    first = shown_ok(four.run, 1)
    assert first == shown_ok(four.run, 1, "--history") and "history" not in first and "unchanged" not in first


def test_the_four_views_differ_only_as_their_two_options_say(four):
    views = {(history, cut): shown_ok(four.run, 3, *history, *cut).splitlines()
             for history in ((), ("--history",)) for cut in ((), ("--cut", 0))}
    # the increment against the whole packet: the history is one line instead of its messages, and
    # system and tools are one line each instead of their content; every other line is the same
    for cut in ((), ("--cut", 0)):
        short, whole = views[(), cut], views[("--history",), cut]
        at = whole.index("  messages  8")
        new = whole.index("    [6] user       text, 19 chars")
        assert short[short.index("  messages  8") + 1] == "    history: 6 messages = requests of flows 1, 2 + their answers"
        assert short[short.index("  messages  8") + 2:] == whole[new:]
        assert short[:short.index("  messages  8")] == (
            f"REQUEST  {size(four, 3)}\n" + head(four, 3, "flow 1")).splitlines()
        assert whole[:at] == (f"REQUEST  {size(four, 3)}\n" + head(four, 3)).splitlines()
    # cut against not cut: the one block of more than 500 chars, which is in the history, and nowhere else
    assert views[(), ()] == views[(), ("--cut", 0)]
    plain, full = views[("--history",), ()], views[("--history",), ("--cut", 0)]
    cut, whole = LISTED_CUT.splitlines(), LISTED.splitlines()
    at = plain.index(cut[0])
    assert plain[at:at + len(cut)] == cut and full[at:at + len(whole)] == whole
    assert plain[:at] == full[:at] and plain[at + len(cut):] == full[at + len(whole):]
    assert sum("more chars (--cut 0 prints them)" in line for line in plain) == 1
    assert not [line for line in full if "--cut" in line]


def test_system_and_tools_that_changed_are_printed_and_the_billing_line_always_is(four):
    def change(body):
        body["system"][1]["text"] = "INVENTED SYSTEM PROMPT TWO"
        body["tools"].append({"name": "Glob", "description": "glob", "input_schema": {}})

    sized = rerecord(four, 3, change)
    lines = shown_ok(four.run, 3).splitlines()
    assert lines[0] == f"REQUEST  {sized:,} B" and lines[1] == "  system  2 · changed since flow 1"
    assert lines[2].startswith("    [0] text       ") and lines[3].startswith(f"{I}x-anthropic-billing-header: ")
    assert lines[4:10] == ["    [1] text       26 chars", I + "INVENTED SYSTEM PROMPT TWO",
                           "  tools  3 · changed since flow 1", "    Read, Write, Glob", '  thread  {"type": "create"}',
                           "  messages  8"]
    # the messages are still what the log predicts: the history stays one line
    assert lines[10] == "    history: 6 messages = requests of flows 1, 2 + their answers"
    # the packet after it is compared with this one, the previous create request, and differs from it again
    after = shown_ok(four.run, 4).splitlines()
    assert after[1] == "  system  2 · changed since flow 3" and "  tools  2 · changed since flow 3" in after
    assert not [line for line in shown_ok(four.run, 3, "--history").splitlines() if "since flow" in line]


def test_unchanged_system_and_tools_are_one_line_each_and_the_billing_line_is_printed(four):
    lines = shown_ok(four.run, 4).splitlines()
    assert lines[1] == "  system  2" and lines[3].startswith(f"{I}x-anthropic-billing-header: ")
    assert lines[4:6] == ["    [1] unchanged since flow 3", "  tools  2 · unchanged since flow 3"]
    assert BODY_SENTINEL not in "\n".join(lines) and I + BODY_SENTINEL in shown_ok(four.run, 4, "--history").splitlines()
    # a system that is a string, and one of more blocks after the billing line
    old = {"system": "INVENTED SYSTEM", "tools": [], "messages": [{"role": "user", "content": "one"}]}
    new = old | {"messages": old["messages"] + [{"role": "assistant", "content": []}, {"role": "user", "content": "x"}]}
    view = {"kind": "create", "reference": old, "since": "flow 7"}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        show.print_request(json.dumps(new).encode(), {}, 500, view)
        billing = {"type": "text", "text": "x-anthropic-billing-header: cch=abc00;"}
        blocks = [{"type": "text", "text": text} for text in ("INVENTED A", "INVENTED B", "INVENTED C")]
        show.print_request(json.dumps(new | {"system": [billing, *blocks]}).encode(), {}, 500,
                           view | {"reference": old | {"system": [billing | {"text": billing["text"] + " n=1;"}, *blocks]}})
    lines = out.getvalue().splitlines()
    assert lines[1:3] == ["  system  1 · unchanged since flow 7", "  tools  0 · unchanged since flow 7"]
    assert "    [1..3] unchanged since flow 7" in lines and "INVENTED" not in "\n".join(lines)


# ---- the guard: a history that is not the predicted one is never hidden -----------------

def drop(body):
    del body["messages"][1]


def insert(body):
    body["messages"].insert(2, {"role": "user", "content": "INVENTED INSERTED MESSAGE"})


def alter(body):
    body["messages"][3]["content"][1]["content"][0]["text"] = "[cleared]"


def answer_twice(body):
    body["messages"].append({"role": "assistant", "content": [{"type": "text", "text": "INVENTED UNANSWERED"}]})


@pytest.mark.parametrize("change, at", [(alter, 3), (drop, 1), (insert, 2), (answer_twice, 8)])
def test_a_history_that_differs_from_the_log_is_said_and_the_whole_packet_is_printed(four, change, at):
    sized = rerecord(four, 3, change)
    lines = shown_ok(four.run, 3, "--cut", 0).splitlines()
    assert lines[:2] == [f"REQUEST  {sized:,} B", f"  history differs from the log at messages[{at}] (the log: requests "
                                                  f"of flows 1, 2 + their answers): the whole packet is printed"]
    # but for that line it is the view of --history
    assert lines[:1] + lines[2:] == shown_ok(four.run, 3, "--history", "--cut", 0).splitlines()
    assert "    [0] user       text, 19 chars" in lines and "  tools  2" in lines and I + BODY_SENTINEL in lines
    assert not [line for line in lines if line.startswith("    history:") or "unchanged since" in line]
    # the packet after it was recorded with the history as it was: it no longer starts with this request
    assert shown_ok(four.run, 4).splitlines()[1] == (f"  history differs from the log at messages[{at}] (the log: "
                                                     f"request of flow 3 + its answer): the whole packet is printed")


def test_a_history_that_cannot_be_checked_is_said_and_the_whole_packet_is_printed(four):
    whole = shown_ok(four.run, 4, "--history").splitlines()
    cannot = "  history cannot be checked against the log (%s): the whole packet is printed"

    def guarded(why):
        lines = shown_ok(four.run, 4).splitlines()
        assert lines[1] == cannot % why and lines[:1] + lines[2:] == whole

    # the answer of the packet before it is cut short in the extract
    message = four.run / "extract" / "003.response.message.json"
    kept = message.read_bytes()
    message.write_bytes(kept[:40])
    guarded("flow 3 has no complete answer")
    message.write_bytes(kept)
    request = four.run / "extract" / "003.request.json"
    kept = request.read_bytes()
    request.unlink()
    guarded("the request of flow 3 cannot be read")
    request.write_bytes(kept)
    assert "    history: 9 messages = request of flow 3 + its answer" in shown_ok(four.run, 4).splitlines()
    # the packet before it is not in the extract at all
    four.edit_json("extract/index.json", lambda index: index.update(
        inference=[entry for entry in index["inference"] if entry["flow"] != 3]))
    guarded("the packet before this one is not in the extract")
    # an earlier packet is not there, but the previous create request and all since are: the check is made
    four.edit_json("extract/index.json", lambda index: index.update(
        inference=[entry for entry in index["inference"] if entry["flow"] != 1]))
    assert shown_ok(four.run, 2) and refused(four.run, 3)


def test_the_limit_is_500_chars_of_each_block_wherever_the_block_stands(capsys):
    long = "".join(f"{n:04d} invented\n" for n in range(100))   # 1,400 chars
    kept = [I + line for line in long[:500].split("\n")]
    left = I + "… %s more chars (--cut 0 prints them)"
    assert show.cut(["abc", "def"], 5) == ["abc", "d", "… 2 more chars (--cut 0 prints them)"]
    assert show.cut(["abc", "def"], 7) == show.cut(["abc", "def"], 0) == ["abc", "def"]
    body = {"system": long, "tools": [{"name": f"Tool{n:03d}"} for n in range(80)], "thread": {"note": "x" * 600},
            "messages": [{"role": "system", "content": long},
                         {"role": "assistant", "content": [{"type": "thinking", "thinking": "t" * 501, "signature": ""},
                                                           {"type": "tool_use", "name": "Bash",
                                                            "input": {"command": "c" * 500, "timeout": 5}},
                                                           {"type": "text", "text": "e" * 500}]}]}
    show.print_request(json.dumps(body).encode(), {}, 500)
    lines = capsys.readouterr().out.splitlines()
    assert lines[1:3] == ["  system  1", "    [0] text       1,400 chars"]
    assert lines[3:3 + len(kept) + 1] == kept + [left % "899"]   # the line break at the end is not printed
    names = ", ".join(f"Tool{n:03d}" for n in range(80))
    at = lines.index("  tools  80")
    assert lines[at + 1:at + 3] == ["    " + names[:500], f"    … {len(names) - 500} more chars (--cut 0 prints them)"]
    thread = json.dumps(body["thread"])
    assert lines[at + 3:at + 5] == ["  thread  " + thread[:500], left % (len(thread) - 500)]
    at = lines.index("    [0] system     text, 1,400 chars")
    assert lines[at + 1:at + len(kept) + 2] == kept + [left % "899"]
    at = lines.index("    [1] assistant  thinking, 501 chars · signature 0 chars")
    assert lines[at + 1:] == [I + "t" * 500, left % 1, "        +          tool_use Bash", I + "c" * 500,
                              left % len('\nalso: {"timeout": 5}'), "        +          text, 500 chars", I + "e" * 500]
    # the answer is held to the same limit
    answer = {"status": 200, "body": None, "errors": [], "message": {"stop_reason": "end_turn", "content": [
        {"type": "text", "text": "a" * 400 + "\n" + "b" * 400}, {"type": "text", "text": "short"}]}}
    show.print_response(answer, 500)
    assert capsys.readouterr().out.splitlines()[1:] == [
        "    [0] text       " + "a" * 400, I + "b" * 99, left % 301, "    [1] text       short"]
    show.print_response(answer, 0)
    assert capsys.readouterr().out.splitlines()[1:] == [
        "    [0] text       " + "a" * 400, I + "b" * 400, "    [1] text       short"]


def test_a_block_of_an_unknown_type_is_printed_with_its_name_and_its_json(capsys):
    body = {"messages": [
        {"role": "user", "content": [{"type": "hologram", "frames": 2}, "bare"]},
        {"role": "assistant", "content": [{"type": "redacted_thinking", "data": "abcdef"}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_unknown", "content": [
            {"type": "text", "text": "one\ntwo"}, {"type": "image", "source": "invented"}]}]}]}
    show.print_request(json.dumps(body).encode(), {}, 500)
    assert capsys.readouterr().out.splitlines()[5:] == [
        "    [0] user       hologram · unknown block type", I + "{", I + '  "type": "hologram",', I + '  "frames": 2',
        I + "}", "        +          ? · not a block", I + '"bare"',
        "    [1] assistant  redacted_thinking · data 6 chars",
        "    [2] user       tool_result · answers a call that no response shown here made · 2 lines, 7 B · 1 part "
        "not text, as JSON", I + "one", I + "two", I + "{", I + '  "type": "image",', I + '  "source": "invented"',
        I + "}"]
    # a tool that comes inside a system-role message: its name and its definition, under the cut like any
    # block; one without a name is not known
    added = {"type": "tool_addition", "cache_control": {"type": "ephemeral"},
             "tool": {"type": "tool_definition", "definition": {"name": "Invented", "description": "D" * 600}}}
    body = {"messages": [{"role": "system", "content": [{"type": "text", "text": "note"}, added,
                                                        {"type": "tool_addition", "tool": {}}]}]}
    definition = ["{", '  "name": "Invented",', f'  "description": "{"D" * 600}"', "}"]
    for limit in (500, 0):
        show.print_request(json.dumps(body).encode(), {}, limit)
        lines = capsys.readouterr().out.splitlines()
        assert lines[:lines.index("  messages  1")] == ["REQUEST  879 B", "  system  absent", "  tools  absent",
                                                        "  thread  absent"]
        printed = definition if not limit else [*definition[:2], definition[2][:500 - len("{\n" + definition[1] + "\n")],
                                                f"… {len(chr(10).join(definition)) - 500} more chars (--cut 0 prints them)"]
        assert lines[lines.index("  messages  1") + 1:] == [
            "    [0] system     text, 4 chars", I + "note",
            "        +          tool_addition Invented · cache marker", *(I + line for line in printed),
            "        +          tool_addition · unknown block type", I + "{", I + '  "type": "tool_addition",',
            I + '  "tool": {}', I + "}"]
    show.print_request(b"not json", {}, 500)
    assert capsys.readouterr().out == f"REQUEST  8 B\n  the body is not a JSON object:\n{I}not json\n"


# ---- the autonomous replay ------------------------------------------------------------------

def test_the_list_of_a_session_names_each_request_by_the_flow_whose_place_it_took(shown):
    assert own_session(shown).returncode == 0
    lines = shown_ok(shown.run, "--autonomous").splitlines()
    assert lines[0].split() == ["request", "flow", "record", "step", "case", "kind", "size", "status", "stop", "in",
                                "out"]
    sizes = [f"{(shown.run / 'replay_autonomous' / '01' / f'{n:02d}' / 'request.body').stat().st_size:,}"
             for n in (1, 2, 3)]
    assert [line.split() for line in lines[1:4]] == [
        ["1", "1", "1", "1", "A1", "create", sizes[0], "B", "200", "tool_use", "33", "5"],
        ["2", "2", "2", "1", "A1", "continue", sizes[1], "B", "200", "end_turn", "33", "5"],
        ["3", "3", "3", "2", "-", "create", sizes[2], "B", "200", "end_turn", "33", "5"]]
    assert lines[4:] == ["session 1: completed; steps: 1 follows, 2 follows; 3 request(s)"]


def test_a_packet_of_a_session_is_what_the_session_sent_and_got(shown):
    own_session(shown)
    out = shown_ok(shown.run, 3, "--autonomous", "--history")
    lines = out.splitlines()
    assert "  messages  8" in lines and "INVENTED ANSWER" not in out   # its own history, not the recorded one
    assert "    [2] assistant  thinking, 15 chars · signature 20 chars" in lines
    assert lines[lines.index("        +          tool_use Bash") + 1] == I + "own command 1"
    # the recorded results, bound to the calls the session's own answer at the place of flow 1 made
    assert f"    [3] user       tool_result · answers Bash call of flow 1 · 500 lines, {len(LISTING):,} B" in lines
    assert "        +          tool_result · answers Read call of flow 1 · 1 line, 23 B · error" in lines
    assert lines[-2:] == [f"RESPONSE  200 · stop: end_turn · {USAGE}", "    [0] text       OWN ANSWER TWO"]
    assert I + BODY_SENTINEL in lines and f"{I}… {len(LISTING) - 500:,} more chars (--cut 0 prints them)" in lines
    full = shown_ok(shown.run, 3, "--autonomous", "--history", "--cut", 0).splitlines()
    assert sum(line.startswith(f"{I}listing line ") for line in full) == 500
    assert sum(line.startswith(f"{I}listing line ") for line in lines) < 20


def test_the_increment_of_a_session_packet_is_taken_against_the_session_s_own_requests(four):
    four.session([answer(1, OWN_THINKING, call(1), call(2, "Read")), answer(2, say("OWN ANSWER ONE")),
                  answer(3, say("OWN ANSWER TWO")), answer(4, say("OWN ANSWER THREE"))])
    views = {(history, cut): shown_ok(four.run, 3, "--autonomous", *history, *cut).splitlines()
             for history in ((), ("--history",)) for cut in ((), ("--cut", 0))}
    short, whole = views[(), ()], views[("--history",), ()]
    at = short.index("  messages  8")
    assert short[4:at] == ["    [1] unchanged since request 1 of session 1 (place of flow 1)",
                           "  tools  2 · unchanged since request 1 of session 1 (place of flow 1)",
                           '  thread  {"type": "create"}']
    assert short[at + 1] == ("    history: 6 messages = requests 1, 2 of session 1 (places of flows 1, 2) + their "
                             "answers")
    assert short[at + 2:] == whole[whole.index("    [6] user       text, 19 chars"):] and short[:4] == whole[:4]
    assert short[-1] == "    [0] text       OWN ANSWER TWO" and "own command 1" not in "\n".join(short)
    assert I + "own command 1" in whole and I + BODY_SENTINEL in whole
    # the cut changes the long block of the history and nothing else
    assert views[(), ()] == views[(), ("--cut", 0)]
    assert len(views[("--history",), ("--cut", 0)]) - len(whole) == 500 - len(LISTED_CUT.splitlines())
    assert "    history: 9 messages = request 3 of session 1 (place of flow 3) + its answer" in shown_ok(
        four.run, 4, "--autonomous").splitlines()
    # a continue request and the first request of a session have no history
    assert f"  messages  2{NO_HISTORY}" in shown_ok(four.run, 2, "--autonomous").splitlines()
    assert shown_ok(four.run, 1, "--autonomous") == shown_ok(four.run, 1, "--autonomous", "--history")


def test_the_guard_reads_the_session_s_own_requests_and_answers(four):
    four.session([answer(1, OWN_THINKING, call(1), call(2, "Read")), answer(2, say("OWN ANSWER ONE")),
                  answer(3, say("OWN ANSWER TWO"))])
    folder = four.run / "replay_autonomous" / "01"
    assert "    history: 6 messages = requests 1, 2 of session 1 (places of flows 1, 2) + their answers" in shown_ok(
        four.run, 3, "--autonomous").splitlines()
    # the request the session stored at the place of flow 3 is given another history
    body = json.loads((folder / "03" / "request.body").read_bytes())
    body["messages"][2]["content"] = [{"type": "text", "text": "INVENTED REWRITTEN ANSWER"}]
    (folder / "03" / "request.body").write_bytes(json.dumps(body).encode())
    lines = shown_ok(four.run, 3, "--autonomous").splitlines()
    assert lines[1] == ("  history differs from the log at messages[2] (the log: requests 1, 2 of session 1 (places of "
                        "flows 1, 2) + their answers): the whole packet is printed")
    assert lines[:1] + lines[2:] == shown_ok(four.run, 3, "--autonomous", "--history").splitlines()
    # an answer of its own that the session did not store whole
    (folder / "02" / "response.body").write_bytes(b"")
    assert shown_ok(four.run, 3, "--autonomous").splitlines()[1] == (
        "  history cannot be checked against the log (request 2 of session 1 (place of flow 2) has no complete "
        "answer): the whole packet is printed")


def test_the_session_is_chosen_by_its_number_and_the_last_one_is_the_default(shown):
    shown.session([answer(1, say("OWN TEXT INSTEAD OF TOOLS")), answer(2, say("OWN ANSWER TWO"))])
    own_session(shown)
    assert shown_ok(shown.run, "--autonomous").splitlines()[-1].startswith("session 2: completed; steps: 1 follows")
    assert shown_ok(shown.run, "--autonomous", 1).splitlines()[-1] == (
        "session 1: completed; steps: 1 ended early, 2 follows; 2 request(s)")
    assert shown_ok(shown.run, "--autonomous", 1, 1).splitlines()[-1] == "    [0] text       OWN TEXT INSTEAD OF TOOLS"
    # sessions stored under the older name are read as well
    (shown.run / "replay_autonomous").rename(shown.run / "session")
    assert f"{I}own command 1" in shown_ok(shown.run, 1, "--autonomous", 2).splitlines()


def test_a_place_the_session_did_not_reach_is_said_with_the_outcome_that_ended_the_step(shown):
    shown.session([answer(1, say("OWN TEXT INSTEAD OF TOOLS")), answer(2, say("OWN ANSWER TWO"))])
    assert shown_ok(shown.run, 2, "--autonomous") == (
        "session 1 did not reach the place of flow 2 (record 2, step 1): step 1 ended early\n"
        "session 1: completed; steps: 1 ended early, 2 follows; 2 request(s)\n")


def test_a_request_sent_twice_at_one_place_shows_the_last_and_names_the_other(shown):
    shown.session([busy_reply(), answer(1, say("OWN TEXT INSTEAD OF TOOLS")), answer(2, say("OWN ANSWER TWO"))])
    lines = shown_ok(shown.run, "--autonomous").splitlines()
    assert [line.split()[:2] + line.split()[-4:] for line in lines[1:3]] == [
        ["1", "1", "429", "-", "-", "-"], ["2", "1", "200", "end_turn", "33", "5"]]
    assert shown_ok(shown.run, 1, "--autonomous").splitlines()[-3:] == [
        "    [0] text       OWN TEXT INSTEAD OF TOOLS", "",
        "shown is request 2 of session 1; sent at this place before it: request 1 (status 429)"]


def test_a_rejected_request_of_a_session_shows_the_status_and_the_error(shown):
    assert shown.session([BAD_REQUEST]).returncode == 1
    out = shown_ok(shown.run, 1, "--autonomous")
    assert out.splitlines()[-1] == "RESPONSE  400 · error invalid_request_error: messages.1: unexpected role"
    lines = shown_ok(shown.run, "--autonomous").splitlines()
    assert lines[2].startswith("ended by: session 1 request 1 ") and lines[3].startswith("session 1: stopped; ")


# ---- verbatim attempts -----------------------------------------------------------------------

def test_a_verbatim_attempt_shows_its_answer_only(shown):
    shown.send(1, text_reply("VERBATIM ANSWER ONE"))
    shown.send(1, text_reply("VERBATIM ANSWER TWO"))
    shown.send(2, BAD_REQUEST)
    assert shown_ok(shown.run, 1, "--verbatim") == (
        f"RESPONSE  200 · stop: end_turn · {USAGE}\n    [0] text       VERBATIM ANSWER TWO\n")
    assert shown_ok(shown.run, 1, "--verbatim", 1).splitlines()[-1] == "    [0] text       VERBATIM ANSWER ONE"
    assert shown_ok(shown.run, 2, "--verbatim") == (
        "RESPONSE  400 · error invalid_request_error: messages.1: unexpected role\n")
    # only a response is printed: --history has nothing to add; --cut applies
    assert shown_ok(shown.run, 1, "--verbatim", "--history") == shown_ok(shown.run, 1, "--verbatim")
    assert shown_ok(shown.run, 1, "--verbatim", "--cut", 8).splitlines()[1:] == [
        "    [0] text       VERBATIM", f"{I}… 11 more chars (--cut 0 prints them)"]
    # attempts stored under the older name are read as well
    (shown.run / "replay_verbatim").rename(shown.run / "replay")
    assert "VERBATIM ANSWER TWO" in shown_ok(shown.run, 1, "--verbatim", 2)


def test_an_incomplete_answer_and_no_answer_at_all_are_said(shown):
    shown.send(1, text_reply("VERBATIM ANSWER", complete=False))
    assert shown_ok(shown.run, 1, "--verbatim").splitlines() == [
        f"RESPONSE  200 · stream is incomplete: no message_stop · stop: end_turn · {USAGE}",
        "    [0] text       VERBATIM ANSWER"]
    shown.send(3, base="http://127.0.0.1:9")
    assert shown_ok(shown.run, 3, "--verbatim").startswith("RESPONSE  none · no response, ConnectionRefusedError: ")


def test_a_damaged_attempt_of_an_earlier_run_shows_what_it_sent(shown):
    shown.store_damaged(3, text_reply("VERBATIM ANSWER"))
    lines = shown_ok(shown.run, 3, "--verbatim").splitlines()
    assert lines[:3] == ["attempt 1 sent a damaged body (halve-system-message), not the recorded request", "",
                         f"REQUEST  {len(shown.recorded[2]) + 1:,} B"]
    assert lines[-1] == "    [0] text       VERBATIM ANSWER"


# ---- refusals ------------------------------------------------------------------------------

def test_a_flow_that_is_not_in_the_extract_is_one_line_and_the_list(shown):
    lines = refused(shown.run, 9).splitlines()
    assert lines[0] == (f"show: flow 9 is not a request to the model in {shown.run / 'extract'}; this tool does not "
                        f"read the dump, so it cannot say what else flow 9 is, or whether there is one. What it can "
                        f"show:")
    assert lines[1:] == shown_ok(shown.run).splitlines()
    assert refused(shown.run, 9, "--verbatim").splitlines()[1:] == lines[1:]
    own_session(shown)
    assert refused(shown.run, 9, "--autonomous").splitlines()[1:] == shown_ok(shown.run, "--autonomous").splitlines()


def test_no_extract_and_an_extract_of_an_older_format_are_refused_with_the_way_out(shown):
    shown.edit_json("extract/index.json", lambda index: index.update(format_version=3))
    path = shown.run / "extract" / "index.json"
    assert refused(shown.run) == f"show: {path} has format_version 3, this tool reads 4: run tools/extract again\n"
    assert refused(shown.run, 1) == refused(shown.run)
    path.unlink()
    assert refused(shown.run, 1) == f"show: {path} not found: run tools/extract first\n"


def test_a_session_or_an_attempt_that_is_not_stored_is_refused(shown):
    assert refused(shown.run, "--autonomous") == f"show: no session of an autonomous replay is stored in {shown.run}\n"
    assert refused(shown.run, 1, "--verbatim") == (
        f"show: no verbatim attempt is stored for flow 1 (record 1) in {shown.run}\n")
    own_session(shown)
    shown.send(1)
    assert refused(shown.run, 1, "--autonomous", 4) == (
        f"show: no session 4 of the autonomous replay in {shown.run}; stored: 1\n")
    assert refused(shown.run, 1, "--verbatim", 2) == "show: no verbatim attempt 2 for flow 1 (record 1); stored: 1\n"
    assert refused(shown.run, 2, "--verbatim") == (
        f"show: no verbatim attempt is stored for flow 2 (record 2) in {shown.run}\n")


def test_a_stored_replay_that_cannot_be_read_is_refused_with_the_reader_s_message(shown):
    own_session(shown)
    shown.send(1)
    (shown.run / "replay_autonomous" / "01" / "02" / "request.json").write_text("{")
    assert refused(shown.run, 1, "--autonomous") == "show: replay_autonomous/01/02: request.json is not readable\n"
    (shown.run / "replay_autonomous" / "01" / "session.json").write_text("{")
    assert refused(shown.run, "--autonomous") == (f"show: no session of an autonomous replay is stored in {shown.run}; "
                                                  f"replay_autonomous/01: session.json is not readable\n")
    (shown.run / "replay_verbatim" / "001" / "01" / "attempt.json").write_text("{")
    assert refused(shown.run, 1, "--verbatim") == "show: replay_verbatim/001/01: attempt.json is not readable\n"


def test_a_flow_of_another_chain_is_no_place_of_a_session(shown):
    aside = shown.flows[2].copy()
    aside.request.headers["x-claude-code-request-class"] = "aux"
    aside.request.timestamp_start = shown.flows[2].request.timestamp_start + 1
    own_session(shown)
    shown.flows.append(aside)
    shown.prepare()
    lines = refused(shown.run, 4, "--autonomous").splitlines()
    assert lines[0] == ("show: flow 4 (record 4, step 2) is in chain c2, class aux: an autonomous replay sends the "
                        "requests of the main chain only. What session 1 sent:")
    assert lines[1:] == shown_ok(shown.run, "--autonomous").splitlines()


@pytest.mark.parametrize("arguments", [["--verbatim"], ["--history"], ["--cut", "0"], ["--autonomous", "--history"],
                                       ["--autonomous", "1", "--cut", "9"], ["1", "--autonomous", "--verbatim"],
                                       ["1", "--autonomous", "0"], ["1", "--list"], ["one"], ["1", "--cut", "-1"],
                                       ["1", "--cut", "many"], ["1", "--cut"]])
def test_options_that_do_not_go_together_are_refused(shown, arguments):
    done = run_show(shown.run, *arguments)
    assert done.returncode == 2 and done.stdout == "" and "usage: show" in done.stderr


@pytest.mark.parametrize("arguments", [["1", "--full"], ["--full"], ["1", "--autonomous", "--full"]])
def test_full_is_refused_with_what_says_the_same_now(shown, arguments):
    done = run_show(shown.run, *arguments)
    assert done.returncode == 2 and done.stdout == ""
    assert done.stderr.splitlines()[-1] == ("show: error: --full is gone: --cut 0 prints every block whole, --history "
                                            "prints the whole packet")


def test_the_cut_is_as_many_chars_as_the_option_says(shown):
    lines = shown_ok(shown.run, 2, "--cut", 40).splitlines()
    at = lines.index(f"    [0] user       tool_result · answers Bash call of flow 1 · 500 lines, {len(LISTING):,} B")
    assert lines[at + 1:at + 4] == [I + LISTING[:40], f"{I}… {len(LISTING) - 40:,} more chars (--cut 0 prints them)",
                                    "        +          tool_result · answers Read call of flow 1 · 1 line, 23 B · error"]
    assert lines[3] == I + "x-anthropic-billing-header: cc_version=9" and lines[4].startswith(f"{I}… ")
    # a block of exactly N chars is whole
    lines = shown_ok(shown.run, 2, "--cut", 23).splitlines()
    at = lines.index("        +          tool_result · answers Read call of flow 1 · 1 line, 23 B · error")
    assert lines[at + 1:at + 3] == [I + "No such file: notes.txt", "    [1] system     text, 17 chars · cache marker"]
    assert "more chars" not in shown_ok(shown.run, 2, "--cut", 0)


# ---- captured text does not drive the terminal ---------------------------------------------

def test_control_characters_are_printed_in_a_visible_form(capsys):
    raw = "\x1b[31mINVENTED RED\x1b[0m\r\nbell\x07 csi\x9b2J del\x7f nul\x00\ttab\x0cpage"
    body = {"system": "sys\x1b]0;INVENTED TITLE\x07", "tools": [{"name": "Tool\x1b[2J"}],
            "messages": [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": raw}]},
                         {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash",
                                                            "input": {"command": "echo \x1b[5m", "n": "\x85"}}]}]}
    answer = {"status": 200, "body": None, "errors": [], "message": {"stop_reason": "end\x1b[0m", "content": [
        {"type": "text", "text": raw}]}}
    show.print_request(json.dumps(body).encode(), {}, 0)
    show.print_response(answer, 0)
    out = capsys.readouterr().out
    assert not [char for char in out if char not in "\n\t" and (ord(char) < 0x20 or 0x7f <= ord(char) < 0xa0)]
    lines = out.splitlines()
    assert lines[lines.index("    [0] user       tool_result · answers a call that no response shown here made · "
                             "2 lines, 55 B") + 1:][:2] == [
        I + r"\x1b[31mINVENTED RED\x1b[0m\x0d", I + r"bell\x07 csi\x9b2J del\x7f nul\x00" + "\ttab" + r"\x0cpage"]
    assert I + r"sys\x1b]0;INVENTED TITLE\x07" in lines and r"    Tool\x1b[2J" in lines
    assert I + r"echo \x1b[5m" in lines
    assert I + r'also: {"n": "\x85"}' in lines
    assert lines[-3].startswith(r"RESPONSE  200 · stop: end\x1b[0m · ")
    assert lines[-2:] == [r"    [0] text       \x1b[31mINVENTED RED\x1b[0m\x0d", lines[lines.index(
        I + r"bell\x07 csi\x9b2J del\x7f nul\x00" + "\ttab" + r"\x0cpage")]]


def test_a_refusal_is_made_visible_as_well(shown):
    shown.edit_json("extract/index.json", lambda index: index["inference"][0]["chain_key"].update(
        request_class="main\x1b[2J"))
    err = refused(shown.run, 9)
    assert "\x1b" not in err and r"main\x1b[2J" in err


# ---- what it reads ---------------------------------------------------------------------------

OPENED, WATCHING = [], [False]


def _watch(event, arguments):
    if WATCHING[0] and event in ("open", "os.scandir", "os.listdir"):
        OPENED.append(str(arguments[0]))


sys.addaudithook(_watch)


def test_it_opens_neither_the_cli_output_nor_the_dump_and_writes_nothing(shown):
    own_session(shown)
    shown.send(1)
    (shown.run / "flows.mitm").write_bytes(b"not read")
    (shown.run / "steps").mkdir()
    before = sorted((str(path), path.stat().st_mtime_ns) for path in shown.run.rglob("*"))
    OPENED.clear()
    WATCHING[0] = True
    try:
        for arguments in ([], [1], [3], [3, "--history"], ["--autonomous"], [2, "--autonomous"],
                          [3, "--autonomous"], [1, "--verbatim"], [9]):
            run_show(shown.run, *arguments)
    finally:
        WATCHING[0] = False
    inside = [path for path in OPENED if path.startswith(str(shown.run))]
    assert any(path.endswith("extract/index.json") for path in inside)
    assert any("replay_autonomous" in path for path in inside) and any("replay_verbatim" in path for path in inside)
    assert not [path for path in inside if "cli_output" in path or "/steps" in path or "flows.mitm" in path]
    assert sorted((str(path), path.stat().st_mtime_ns) for path in shown.run.rglob("*")) == before


def test_the_tool_runs_as_a_program(shown):
    done = subprocess.run([sys.executable, str(TOOLS / "show"), str(shown.run), "1"], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0 and done.stderr == "" and done.stdout == shown_ok(shown.run, 1)
    done = subprocess.run([sys.executable, str(TOOLS / "show"), str(shown.run), "9"], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 2 and done.stdout == "" and done.stderr.startswith("show: flow 9 is not a request")
