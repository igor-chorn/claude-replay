"""tools/compare_replay on attempts stored by tools/replay --verbatim: the D and K rows, strict and
adapted, and the rows of continue records."""

import json
import subprocess
import sys

import pytest

from conftest import TOOLS, free_port
from replay_setup import (  # noqa: F401
    BAD_REQUEST, MISMATCH, ORIGINAL_TEXT, OTHER_TOTAL, READ, SAME_TOTAL_OTHER_SPLIT, THINKING, THREAD_RECORDS, Setup,
    api, busy_reply, compare_replay, oauth_setup, setup, statuses, stream, text_reply, tool_reply,
)

ADAPT = ("--adapt", "oauth-to-key")
NO_SESSION = "session: 0 row(s), 0 FAIL; session adapted: 0 row(s), 0 FAIL; "
NO_FORCED = "; forced: 0 row(s), 0 FAIL"
NO_CONTINUE = "; continue: 0 row(s), 0 FAIL; continue adapted: 0 row(s), 0 FAIL" + NO_FORCED


def no_listener(setup, record, *extra):
    return setup.store(record, None, *extra, base=f"http://127.0.0.1:{free_port()}")


def run_tool(setup):
    return subprocess.run([sys.executable, str(TOOLS / "compare_replay"), str(setup.run)],
                          capture_output=True, text=True)


# ---- what it reads ---------------------------------------------------------------------

def test_passes_on_an_accepted_replay_without_the_dump(setup):
    assert setup.store(3) == 0
    assert not (setup.run / "flows.mitm").exists()
    done, rows = setup.check()
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[1] == NO_SESSION + "strict: 4 row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL" + NO_CONTINUE
    assert statuses(rows) == [("D1.3.1", "PASS"), ("D2.3.1", "PASS"), ("D3.3", "SKIP"), ("D4.3", "SKIP")]
    assert rows[0][2].startswith("HTTP 200, stream of 7 events runs to message_stop, no error event, only known "
                                 "types, no anthropic-thinking-prefix-mismatch header; body sent is the recorded")
    assert rows[2][2] == "1 complete attempt(s), 2 needed"
    assert rows[3][2] == "1 attempt(s) with a text answer, 3 needed; 0 complete attempt(s) without text left out"
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert stored["run_id"] == "synthetic" and len(stored["index_sha256"]) == 64
    assert not (setup.run / "replay.json").exists()


def test_without_attempts_it_judges_nothing(setup):
    done = run_tool(setup)
    assert done.returncode == 2 and "no stored attempt" in done.stderr
    assert not (setup.run / "compare_replay.json").exists()


def test_needs_an_extract_of_the_known_format(setup):
    setup.store(3)
    setup.edit_json("extract/index.json", lambda index: index.update(format_version=4))
    done = run_tool(setup)
    assert done.returncode == 2 and "has format_version 4, this tool reads 3" in done.stderr
    (setup.run / "extract" / "index.json").unlink()
    done = run_tool(setup)
    assert done.returncode == 2 and "index.json not found: run tools/extract first" in done.stderr
    assert not (setup.run / "compare_replay.json").exists()


def test_fails_when_the_recorded_message_is_not_the_one_in_the_index(setup):
    setup.store(3)
    setup.store(3, None, "--mutation", "halve-system-message")
    message = setup.run / "extract" / "003.response.message.json"
    message.write_text(message.read_text().replace("sieve", "sleeve"))
    done, rows = setup.check()
    assert done.returncode == 1
    assert statuses(rows) == [("D1.3.1", "FAIL"), ("K.halve-system-message.3.2", "FAIL")]
    assert rows[0][2] == "record 3: extract/003.response.message.json does not match the sha256 in index.json"
    message.unlink()
    _, rows = setup.check()
    assert rows[0][2] == "record 3: extract/003.response.message.json is missing"


def test_an_attempt_of_a_record_that_is_not_in_the_extract(setup):
    setup.store(3)
    setup.edit_attempt(3, 1, **{"record": 9})
    done, rows = setup.check()
    assert done.returncode == 1 and rows == [["D1.9.1", "FAIL", "record 9 is not in the extract"]]


# ---- D1 --------------------------------------------------------------------------------

OVERLOADED = ("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})


@pytest.mark.parametrize("reply, complaint", [
    (BAD_REQUEST, "HTTP 400, error type invalid_request_error"),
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
    assert done.stdout.splitlines()[1] == NO_SESSION + "strict: 4 row(s), 1 FAIL; adapted: 0 row(s), 0 FAIL" + NO_CONTINUE
    assert statuses(rows) == [("D1.3.1", "FAIL"), ("D2.3.1", "SKIP"), ("D3.3", "SKIP"), ("D4.3", "SKIP")]
    assert complaint in rows[0][2] and rows[2][2] == "0 complete attempt(s), 2 needed"


def test_d1_fails_without_a_response_and_for_a_tampered_store(setup):
    no_listener(setup, 2)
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
    _, meta = setup.attempt(3, 1)
    setup.edit_attempt(3, 1, request=meta["request"] | {"body_sha256": "0" * 64})
    done, rows = setup.check()
    assert rows[0][:2] == ["D1.3.1", "FAIL"] and "the body sent is not the recorded request body" in rows[0][2]


def test_an_unreadable_attempt_is_a_failing_row(setup):
    setup.store(3)
    folder, _ = setup.attempt(3, 1)
    (folder / "attempt.json").write_text("{")
    done, rows = setup.check()
    assert done.returncode == 1
    assert rows == [["replay.1", "FAIL", "replay_verbatim/003/01: attempt.json is not readable"]]


def test_rows_carry_the_age_of_the_recording(setup):
    setup.store(3)
    setup.edit_attempt(3, 1, recording_age_seconds=4000)
    setup.store(3, None, "--mutation", "halve-system-message")
    setup.edit_attempt(3, 2, recording_age_seconds=86461)
    done, rows = setup.check()
    assert rows[0][2].endswith("; recording 4000 s old (1 h 06 min)")
    assert rows[-1][0] == "K.halve-system-message.3.2"
    assert rows[-1][2].endswith("; recording 86461 s old (24 h 01 min)")
    stored = json.loads((setup.run / "compare_replay.json").read_text())["checks"]
    assert stored[0]["recording_age_seconds"] == 4000


@pytest.mark.parametrize("status, kind", [(429, "rate_limit_error"), (529, "overloaded_error")])
def test_rate_limit_and_overload_say_nothing(setup, status, kind):
    busy = busy_reply(status, kind)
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


# ---- D2 --------------------------------------------------------------------------------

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


# ---- D3: one row per record, more than half must decide as recorded ----------------------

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
        "tool_names": ["Read"], "identical_input": None, "thinking_block": False, "text_characters": 12}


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
    setup.store(3, BAD_REQUEST)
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


def test_d3_is_decided_by_the_tool_name_and_counts_identical_inputs(setup):
    """The original itself is a tool call. The same tool with another input reproduces the decision,
    another tool deviates; how many attempts gave the recorded input is counted in the reason."""
    tool = {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "/tmp/x"}}
    for block in (tool | {"id": "toolu_other"}, tool | {"input": {"file_path": "/tmp/y"}}, tool | {"name": "Write"}):
        setup.store(3, tool_reply(block))
    setup.change_original([tool], stop_reason="tool_use")
    done, row = d3_row(setup)
    assert row[1] == "PASS"
    assert row[2] == ("2 of 3 complete attempts reproduce the recorded decision (stop_reason tool_use, block types "
                      "['tool_use'], tool Read); attempt 3 deviates: stop_reason tool_use, block types ['tool_use'], "
                      "tool Write; tool input identical to the recorded one in 1 of 2 attempt(s) that call the "
                      "recorded tools; thinking block: original no, replays 1: no, 2: no, 3: no")
    assert [d["identical_input"] for d in setup.details("D3.3")] == [True, False, None]
    assert [d["same_decision"] for d in setup.details("D3.3")] == [True, True, False]


def test_d3_fails_when_most_attempts_call_another_tool_or_other_tools_in_order(setup):
    tool = {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "/tmp/x"}}
    setup.store(3, tool_reply(tool | {"name": "Write"}))
    setup.store(3, tool_reply(tool))
    setup.store(3, {"status": 200, "content_type": "text/event-stream",
                    "body": stream([tool, tool | {"id": "toolu_2"}], stop_reason="tool_use")})
    setup.change_original([tool], stop_reason="tool_use")
    done, row = d3_row(setup)
    assert row[1] == "FAIL" and row[2].startswith("1 of 3 complete attempts reproduce the recorded decision")
    assert "attempt 3 deviates: stop_reason tool_use, block types ['tool_use'], tool Read, Read; " in row[2]
    assert "tool input identical to the recorded one in 1 of 1 attempt(s) that call the recorded tools" in row[2]


# ---- D4: replays with a text answer only, coarse threshold ------------------------------

def d4_row(setup, record=3):
    done, rows = setup.check()
    (row,) = [row for row in rows if row[0] == f"D4.{record}"]
    return done, row


def original_text(setup, text):
    """Make `text` the recorded answer of record 3 (after the attempts are stored)."""
    setup.change_original([{"type": "text", "text": text}])


def test_d4_needs_three_text_answers(setup):
    setup.store(3)
    setup.store(3, tool_reply(READ))
    done, row = d4_row(setup)
    assert row[1:] == ["SKIP", "1 attempt(s) with a text answer, 3 needed; 1 complete attempt(s) without text "
                               "left out (2)"]
    # two texts: the lowest replay pair would be the only pair
    setup.store(3)
    done, row = d4_row(setup)
    assert done.returncode == 0
    assert row[1:] == ["SKIP", "2 attempt(s) with a text answer, 3 needed; 1 complete attempt(s) without text "
                               "left out (2)"]
    assert setup.details("D4.3") == {"attempts_with_text": [1, 3], "attempts_left_out": [2]}
    setup.store(3)
    done, row = d4_row(setup)
    assert row[1] == "PASS"
    assert row[2].startswith("3 replays with text, 1 complete attempt(s) without text left out (2); (a) median "
                             "word-set similarity original-replay 1.000 >= 0.500, half the lowest replay-replay "
                             "1.000; tight (a): yes (original-replay 1.000, 1.000, 1.000; replay-replay 1.000, "
                             "1.000, 1.000); ")
    assert setup.details("D4.3")["attempts_with_text"] == [1, 3, 4]
    assert setup.details("D4.3")["attempts_left_out"] == [2]


def test_two_identical_short_answers_no_longer_fail_d4(setup):
    """The case of F-062: two equal replays put the threshold at 0.5 and failed an original that shared 3 words of 7."""
    for _ in range(2):
        setup.store(3, text_reply("alpha beta gamma delta"))
    original_text(setup, "alpha beta gamma one two three")
    done, row = d4_row(setup)
    assert done.returncode == 0 and row[1] == "SKIP" and row[2].startswith("2 attempt(s) with a text answer, 3 needed")


def test_d4_does_not_use_an_attempt_that_failed_d1(setup):
    setup.store(3)
    setup.store(3, text_reply("something else entirely") | {"headers": MISMATCH})
    done, row = d4_row(setup)
    assert row[1:] == ["SKIP", "1 attempt(s) with a text answer, 3 needed; 0 complete attempt(s) without text "
                               "left out"]


REPLAY_WORDS = "alpha beta gamma delta"   # all three replays say this: lowest replay pair 1.0, half of it 0.5


@pytest.mark.parametrize("original, median, status, sign", [
    ("alpha beta gamma delta", "1.000", "PASS", ">="),
    ("alpha beta gamma one", "0.600", "PASS", ">="),           # 3 common words of 5
    ("alpha beta gamma one two", "0.500", "PASS", ">="),       # 3 of 6: exactly at the threshold
    ("alpha beta gamma one two three", "0.429", "FAIL", "<"),  # 3 of 7: just below
])
def test_d4_threshold_is_half_the_lowest_replay_pair(setup, original, median, status, sign):
    for _ in range(3):
        setup.store(3, text_reply(REPLAY_WORDS))
    original_text(setup, original)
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
    for last in ("eight", "nine", "ten"):
        setup.store(3, text_reply(f"one two three four five six seven {last}"))
    original_text(setup, "one two three four five six alpha beta gamma")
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
    assert compare_replay.words("The sieve, the SIEVE: решето!") == {"the", "sieve", "решето"}
    assert compare_replay.jaccard({"a", "b", "c"}, {"b", "c", "d"}) == 0.5
    assert compare_replay.jaccard(set(), set()) == 1.0 and compare_replay.jaccard({"a"}, set()) == 0.0


# ---- K ---------------------------------------------------------------------------------

ABSENT = "anthropic-thinking-prefix-mismatch header absent; recording "
PRESENT = "anthropic-thinking-prefix-mismatch header present; recording "


def test_k_rows_for_mutation_attempts(setup):
    mutation = ("--mutation", "halve-system-message")
    setup.store(3, BAD_REQUEST, *mutation)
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


def test_k_needs_a_damaged_body_and_a_response(setup):
    setup.store(3, None, "--mutation", "halve-system-message")
    _, meta = setup.attempt(3, 1)
    setup.edit_attempt(3, 1, request=meta["request"] | {"body_sha256": meta["request"]["recorded_body_sha256"]})
    no_listener(setup, 3, "--mutation", "halve-system-message")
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
                              ("D3.3", "PASS"), ("D4.3", "SKIP"), ("K.drop-last-exchange.3.2", "PASS")]


# ---- adapted attempts: rows of their own -------------------------------------------------

ADAPTED_NOTE = "; adapted: oauth-to-key (drop-oauth-beta); recording "


def test_adapted_attempts_get_a_rows(oauth_setup):
    setup = oauth_setup
    for _ in range(3):
        assert setup.store(3, None, *ADAPT) == 0
    setup.store(2, text_reply("Second answer."), *ADAPT)
    setup.store(3, text_reply(usage=OTHER_TOTAL), *ADAPT, "--mutation", "drop-last-exchange")
    done, rows = setup.check()
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[1] == NO_SESSION + "strict: 0 row(s), 0 FAIL; adapted: 13 row(s), 0 FAIL" + NO_CONTINUE
    assert statuses(rows) == [
        ("D1a.2.1", "PASS"), ("D2a.2.1", "PASS"), ("D3a.2", "SKIP"), ("D4a.2", "SKIP"),
        ("D1a.3.1", "PASS"), ("D2a.3.1", "PASS"), ("D1a.3.2", "PASS"), ("D2a.3.2", "PASS"),
        ("D1a.3.3", "PASS"), ("D2a.3.3", "PASS"),
        ("D3a.3", "PASS"), ("D4a.3", "PASS"), ("Ka.drop-last-exchange.3.4", "PASS")]
    assert ADAPTED_NOTE in rows[0][2] and ADAPTED_NOTE in rows[-1][2]
    assert "body sent is the recorded request" in rows[0][2]
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert all(check["adapted"] for check in stored["checks"])
    assert stored["checks"][0]["adaptation"] == "oauth-to-key"
    assert (stored["strict"], stored["adapted"]) == ({"rows": 0, "failed": 0}, {"rows": 13, "failed": 0})


def test_a_failing_adapted_row_is_fail_and_is_counted_apart(oauth_setup):
    setup = oauth_setup
    setup.store(3, BAD_REQUEST, *ADAPT)
    done, rows = setup.check()
    assert done.returncode == 1
    assert done.stdout.splitlines()[1] == NO_SESSION + "strict: 0 row(s), 0 FAIL; adapted: 4 row(s), 1 FAIL" + NO_CONTINUE
    assert statuses(rows) == [("D1a.3.1", "FAIL"), ("D2a.3.1", "SKIP"), ("D3a.3", "SKIP"), ("D4a.3", "SKIP")]
    assert rows[0][2].startswith("HTTP 400, error type invalid_request_error" + ADAPTED_NOTE)


def as_adapted(setup, record, attempt):
    """Turn a stored strict attempt into what an adapted one looks like."""
    setup.edit_attempt(record, attempt, adaptation="oauth-to-key", adaptation_changes=[
        {"step": "drop-oauth-beta", "header": "anthropic-beta", "removed_value": "oauth-2025-04-20", "removed": 1}])


def test_strict_and_adapted_attempts_of_one_record_are_kept_apart(setup):
    """Two strict attempts decide as recorded, two adapted ones do not: neither pair changes the other's row."""
    setup.store(3)
    setup.store(3, tool_reply(READ))
    setup.store(3)
    setup.store(3, tool_reply(READ))
    setup.store(3, text_reply(usage=SAME_TOTAL_OTHER_SPLIT), "--mutation", "halve-system-message")
    for attempt in (2, 4, 5):
        as_adapted(setup, 3, attempt)
    done, rows = setup.check()
    assert done.returncode == 1
    assert done.stdout.splitlines()[1] == NO_SESSION + "strict: 6 row(s), 0 FAIL; adapted: 7 row(s), 2 FAIL" + NO_CONTINUE
    assert statuses(rows) == [
        ("D1.3.1", "PASS"), ("D2.3.1", "PASS"), ("D1.3.3", "PASS"), ("D2.3.3", "PASS"),
        ("D3.3", "PASS"), ("D4.3", "SKIP"),
        ("D1a.3.2", "PASS"), ("D2a.3.2", "PASS"), ("D1a.3.4", "PASS"), ("D2a.3.4", "PASS"),
        ("D3a.3", "FAIL"), ("D4a.3", "SKIP"), ("Ka.halve-system-message.3.5", "FAIL")]
    by_id = {row[0]: row[2] for row in rows}
    assert by_id["D3.3"].startswith("2 of 2 complete attempts reproduce the recorded decision")
    assert by_id["D3.3"].endswith("replays 1: no, 3: no")
    assert by_id["D3a.3"].startswith("0 of 2 complete attempts reproduce the recorded decision")
    assert "attempt 2 deviates" in by_id["D3a.3"] and "attempt 4 deviates" in by_id["D3a.3"]
    assert setup.details("D4.3")["attempts_with_text"] == [1, 3]
    assert setup.details("D4a.3") == {"attempts_with_text": [], "attempts_left_out": [2, 4]}
    assert "adapted" not in by_id["D1.3.1"] and ADAPTED_NOTE in by_id["D1a.3.2"]
    stored = {check["id"]: check for check in json.loads((setup.run / "compare_replay.json").read_text())["checks"]}
    assert not stored["D3.3"]["adapted"] and stored["D3a.3"]["adapted"]


def test_one_strict_and_one_adapted_attempt_do_not_add_up_to_two(setup):
    setup.store(3)
    setup.store(3)
    as_adapted(setup, 3, 2)
    done, rows = setup.check()
    assert done.returncode == 0
    by_id = {row[0]: row for row in rows}
    assert by_id["D3.3"][1:] == ["SKIP", "1 complete attempt(s), 2 needed"]
    assert by_id["D3a.3"][1:] == ["SKIP", "1 complete attempt(s), 2 needed"]
    assert by_id["D4.3"][1] == by_id["D4a.3"][1] == "SKIP"


# ---- only an extract that verify passed ---------------------------------------------------

def not_judged(setup, why, hint=" Run compare_replay --force to compare anyway.\n"):
    done = run_tool(setup)
    assert done.returncode == 2 and done.stderr == f"cannot compare: {why}.{hint}", done.stdout + done.stderr
    assert done.stdout == "" and not (setup.run / "compare_replay.json").exists()


def test_refuses_without_a_verify_result(setup):
    setup.store(3)
    (setup.run / "verify.json").unlink()
    not_judged(setup, "verify has not been run on this recording")
    (setup.run / "verify.json").write_text("{not json")
    not_judged(setup, f"{setup.run / 'verify.json'} is not readable: run tools/verify again", hint="\n")


def test_refuses_when_verify_has_a_fail(setup):
    setup.store(3)

    def fail_t3(result):
        (row,) = [check for check in result["checks"] if check["id"] == "T3.2"]
        row["status"] = "FAIL"

    setup.edit_json("verify.json", fail_t3)
    not_judged(setup, "verify failed on this recording (FAIL in T3.2)")


def test_refuses_when_verify_judged_another_index(setup):
    setup.store(3)
    path = setup.run / "extract" / "index.json"
    path.write_text(json.dumps(json.loads(path.read_text())))
    not_judged(setup, "verify is out of date: it judged another extract/index.json than the one present")
    # a verify.json written before the index was named in it
    assert setup.prepare() == 0
    setup.edit_json("verify.json", lambda result: result.pop("index_sha256"))
    not_judged(setup, "verify is out of date: it judged another extract/index.json than the one present")
    # verify again on the extract that is there: the stored attempts are judged
    assert setup.prepare() == 0
    done, rows = setup.check()
    assert done.returncode == 0 and statuses(rows)[0] == ("D1.3.1", "PASS")


# ---- verbatim attempts of continue records: rows of their own --------------------------------

def test_attempts_of_a_continue_record_get_c_rows_counted_apart(tmp_path, api):
    """Record 2 continues a thread: it names a message of the recorded session. Its attempts are
    judged like the others, without a D4 row, and never counted with those of create records."""
    setup = Setup(tmp_path, api, records=THREAD_RECORDS, threads=True)
    setup.store(1, tool_reply({"type": "tool_use", "id": "toolu_other", "name": "Read", "input": {"file_path": "/tmp/file-1"}}))
    setup.store(2, text_reply("Hello there."))
    setup.store(2, text_reply("Hello again.", usage=OTHER_TOTAL))
    setup.store(2, BAD_REQUEST)
    done, rows = setup.check()
    assert done.returncode == 1
    assert done.stdout.splitlines()[1] == (NO_SESSION + "strict: 4 row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL; "
                                           "continue: 7 row(s), 2 FAIL; continue adapted: 0 row(s), 0 FAIL" + NO_FORCED)
    assert statuses(rows) == [
        ("D1.1.1", "PASS"), ("D2.1.1", "PASS"), ("D3.1", "SKIP"), ("D4.1", "SKIP"),
        ("D1c.2.1", "PASS"), ("D2c.2.1", "PASS"), ("D1c.2.2", "PASS"), ("D2c.2.2", "FAIL"),
        ("D1c.2.3", "FAIL"), ("D2c.2.3", "SKIP"), ("D3c.2", "PASS")]
    by_id = {row[0]: row[2] for row in rows}
    assert by_id["D1c.2.1"].startswith("HTTP 200, stream of 7 events runs to message_stop") \
        and "body sent is the recorded request" in by_id["D1c.2.1"]
    assert by_id["D2c.2.1"].startswith("total input tokens 33 in both")
    assert by_id["D2c.2.2"].startswith("total input tokens differ: original 33, replay 32")
    assert by_id["D1c.2.3"].startswith("HTTP 400, error type invalid_request_error; recording ")
    assert by_id["D3c.2"].startswith("2 of 2 complete attempts reproduce the recorded decision")
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert stored["continue"] == {"rows": 7, "failed": 2} and stored["strict"] == {"rows": 4, "failed": 0}
    assert [check["of_continue"] for check in stored["checks"]] == [False] * 4 + [True] * 7


def test_adapted_attempts_of_a_continue_record_get_ca_rows(tmp_path, api):
    setup = Setup(tmp_path, api, records=THREAD_RECORDS, threads=True, auth_kind="oauth")
    setup.store(2, text_reply("Hello there."), *ADAPT)
    done, rows = setup.check()
    assert done.returncode == 0, done.stdout
    assert statuses(rows) == [("D1ca.2.1", "PASS"), ("D2ca.2.1", "PASS"), ("D3ca.2", "SKIP")]
    assert done.stdout.splitlines()[1].endswith("continue: 0 row(s), 0 FAIL; continue adapted: 3 row(s), 0 FAIL" + NO_FORCED)


def test_an_attempt_number_stored_twice_is_a_failing_row(setup):
    setup.store(3)
    (setup.run / "replay" / "003" / "01").mkdir(parents=True)
    (setup.run / "replay" / "003" / "01" / "attempt.json").write_text(
        (setup.run / "replay_verbatim" / "003" / "01" / "attempt.json").read_text())
    done, rows = setup.check()
    assert done.returncode == 1
    assert rows[0] == ["replay.1", "FAIL", "replay_verbatim/003/01: attempt 1 of record 3 is stored twice"]


# ---- --force: judged without a passed verify, and what tools/replay sent with --force ----------

def test_compare_with_force_judges_and_marks_every_row(setup):
    setup.store(3)
    (setup.run / "verify.json").unlink()
    done = subprocess.run([sys.executable, str(TOOLS / "compare_replay"), str(setup.run), "--force"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    lines = done.stdout.splitlines()
    assert lines[0] == f"created file {setup.run / 'compare_replay.json'}"
    assert lines[1] == ("forced: verify has not been run on this recording; every row is marked as forced and is no "
                        "evidence")
    assert lines[2] == (NO_SESSION + "strict: 0 row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL; continue: 0 row(s), 0 FAIL; "
                        "continue adapted: 0 row(s), 0 FAIL; forced: 4 row(s), 0 FAIL")
    assert [line.split()[0] for line in lines[3:]] == ["D1.3.1", "D2.3.1", "D3.3", "D4.3"]
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert stored["judged_forced"] is True and stored["verify"] == {"state": "missing"}
    assert all(check["forced"] for check in stored["checks"])
    assert stored["forced"] == {"rows": 4, "failed": 0} and stored["strict"] == {"rows": 0, "failed": 0}


def test_compare_with_force_changes_nothing_where_verify_passed(setup):
    setup.store(3)
    done = subprocess.run([sys.executable, str(TOOLS / "compare_replay"), str(setup.run), "--force"],
                          capture_output=True, text=True)
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert done.returncode == 0 and not done.stdout.splitlines()[1].startswith("forced:")
    assert stored["judged_forced"] is False and stored["verify"] == {"state": "passed"}
    assert stored["strict"] == {"rows": 4, "failed": 0} and stored["forced"] == {"rows": 0, "failed": 0}


def test_attempts_sent_with_force_get_rows_of_their_own_and_are_counted_apart(setup):
    """Two attempts sent while verify passed, then two with --force after a FAIL; verify passes again
    when they are judged. The forced ones stay forced and are not mixed into D3 and D4."""
    setup.store(3)
    setup.store(3)
    passed = (setup.run / "verify.json").read_text()
    setup.edit_json("verify.json", lambda result: [check.update(status="FAIL") for check in result["checks"]
                                                   if check["id"] == "T3.2"])
    assert setup.store(3, None, "--force") == 0
    assert setup.store(3, BAD_REQUEST, "--force") == 1
    (setup.run / "verify.json").write_text(passed)
    done, rows = setup.check()
    assert done.returncode == 1
    assert done.stdout.splitlines()[1] == (NO_SESSION + "strict: 6 row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL; continue: "
                                           "0 row(s), 0 FAIL; continue adapted: 0 row(s), 0 FAIL; forced: 6 row(s), 1 FAIL")
    assert statuses(rows) == [
        ("D1.3.1", "PASS"), ("D2.3.1", "PASS"), ("D1.3.2", "PASS"), ("D2.3.2", "PASS"), ("D3.3", "PASS"), ("D4.3", "SKIP"),
        ("D1f.3.3", "PASS"), ("D2f.3.3", "PASS"), ("D1f.3.4", "FAIL"), ("D2f.3.4", "SKIP"), ("D3f.3", "SKIP"),
        ("D4f.3", "SKIP")]
    by_id = {row[0]: row[2] for row in rows}
    assert "; forced, no evidence: sent although verify failed on this recording (FAIL in T3.2); recording " \
        in by_id["D1f.3.3"]
    assert "forced" not in by_id["D1.3.1"] and by_id["D3.3"].startswith("2 of 2 complete attempts")
    stored = json.loads((setup.run / "compare_replay.json").read_text())
    assert [check["forced"] for check in stored["checks"]] == [False] * 6 + [True] * 6
    assert stored["judged_forced"] is False
