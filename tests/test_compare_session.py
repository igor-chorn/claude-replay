"""tools/compare_replay on stored sessions: rows S1-S4, SC and SK, counted apart from the D rows."""

import json

import pytest

from replay_setup import (  # noqa: F401
    BAD_REQUEST, MISMATCH, ORIGINAL_TEXT, OTHER_TOTAL, OWN_THINKING, answer, api, busy_reply, call, loop, oauth_loop,
    plain, say, statuses, text_reply,
)
from test_session import FOLLOWING, answers

ADAPT = ("--adapt", "oauth-to-key")
MUTATION = ("--mutation", "halve-system-message")
NO_FORCED = "; forced: 0 row(s), 0 FAIL"
NO_CONTINUE = "; continue: 0 row(s), 0 FAIL; continue adapted: 0 row(s), 0 FAIL" + NO_FORCED
NO_ATTEMPTS = "; strict: 0 row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL" + NO_CONTINUE
NOT_JUDGED = "ended early 0, diverged 0, not reached 0, stopped by a request without a complete answer 0"


def as_recorded(first=1):
    """Three answers that say what the recording said, under ids of their own."""
    return [answer(first, say("Recorded answer one.")), answer(first + 1, OWN_THINKING, say("Recorded answer two.")),
            answer(first + 2, say(ORIGINAL_TEXT))]


def details(setup, row_id):
    (row,) = [c for c in json.loads((setup.run / "compare_replay.json").read_text())["checks"] if c["id"] == row_id]
    return row["details"]


def test_three_sessions_that_follow_the_script_pass_every_row(plain):
    plain.session([*as_recorded(1), *as_recorded(4), *as_recorded(7)], "--attempts", "3")
    done, rows = plain.check()
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[1] == "session: 13 row(s), 0 FAIL; session adapted: 0 row(s), 0 FAIL" + NO_ATTEMPTS
    assert statuses(rows) == [(row, "PASS") for row in (
        "S1.1", "S2.1", "S1.2", "S2.2", "S1.3", "S2.3", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3", "SC")]
    by_id = {row[0]: row[2] for row in rows}
    assert by_id["S1.2"].startswith(
        "3 request(s) (3 create), each HTTP 200 with a stream that runs to message_stop, no error event, only known "
        "types, no anthropic-thinking-prefix-mismatch header; before sending, no recorded id and no assistant message "
        "of the recording in any body (2 own answer(s) sent as history say exactly what a recorded answer says); "
        "steps: 1 follows, 2 follows, 3 follows; recording ")
    assert by_id["S1.2"].endswith(" at the first request")
    assert by_id["S2.1"] == (
        "3 request(s) judged, each with the input total the recording predicts; first request: total input tokens "
        "33 in both; input/cache_creation/cache_read: original 3/10/20, replay 3/10/20; later requests, replay total "
        "against predicted total: record 2 33 against 33 predicted (recorded 33 + own output 5 - recorded output 5), "
        "record 3 33 against 33 predicted (recorded 33 + own output 10 - recorded output 10)")
    assert by_id["SC"] == ("all 3 places of the script were sent in at least one of 3 session(s); places sent, "
                           "session 1: 3, session 2: 3, session 3: 3")
    assert by_id["S3.2"] == (f"3 of 3 session(s) that reached the step follow the script; {NOT_JUDGED}; tool calls "
                             f"with an input identical to the recorded one: 0 of 0")
    assert by_id["S4.3"].startswith("3 replays with text, 0 complete session(s) without text left out; (a) median "
                                    "word-set similarity original-replay 1.000 >= 0.500")
    assert by_id["S4.3"].endswith("; of these, sessions whose step ended early: none")
    stored = json.loads((plain.run / "compare_replay.json").read_text())
    assert stored["session"] == {"rows": 13, "failed": 0} and stored["strict"] == {"rows": 0, "failed": 0}
    assert stored["continue"] == stored["continue_adapted"] == {"rows": 0, "failed": 0}
    assert all(check["of_session"] and not check["adapted"] for check in stored["checks"])
    assert details(plain, "S4.1")["sessions_with_text"] == [1, 2, 3]
    assert details(plain, "S3.1")["sessions"]["follows"] == [1, 2, 3]


def total(n) -> dict:
    """Usage whose three input fields add up to n."""
    return {"input_tokens": 3, "cache_creation_input_tokens": 0, "cache_read_input_tokens": n - 3}


def test_s2_judges_every_request_by_the_output_tokens_of_the_answers_before_it(plain):
    """The recorded answers have 5 output tokens each and every recorded request counts 33 input
    tokens. A session whose answers have 7 and 9 must count 33, then 33 + 7 - 5, then 33 + 16 - 10."""
    plain.session([answer(1, say("Own one."), output=7), answer(2, say("Own two."), usage=total(35), output=9),
                   answer(3, say("Own three."), usage=total(39))])
    plain.session([answer(4, say("Own one."), output=7), answer(5, say("Own two."), usage=total(35), output=9),
                   answer(6, say("Own three."), usage=total(38))])
    done, rows = plain.check()
    assert done.returncode == 1
    by_id = {row[0]: row for row in rows}
    assert by_id["S2.1"][1] == "PASS" and by_id["S2.1"][2] == (
        "3 request(s) judged, each with the input total the recording predicts; first request: total input tokens "
        "33 in both; input/cache_creation/cache_read: original 3/10/20, replay 3/10/20; later requests, replay total "
        "against predicted total: record 2 35 against 35 predicted (recorded 33 + own output 7 - recorded output 5), "
        "record 3 39 against 39 predicted (recorded 33 + own output 16 - recorded output 10)")
    # one token off in one request fails the row; the reason names the place, the predicted and the found total
    assert by_id["S2.2"][1] == "FAIL" and by_id["S2.2"][2].startswith(
        "1 of 3 request(s) judged do not have the predicted input total: request 3 (step 3, record 3, create): 38 "
        "against 39 predicted (recorded 33 + own output 16 - recorded output 10); first request: total input tokens "
        "33 in both")
    assert details(plain, "S2.2")["requests"][2] == {
        "request": 3, "step": 3, "record": 3, "kind": "create", "recorded_total": 33, "own_output_before": 16,
        "recorded_output_before": 10, "expected_total": 39, "replay_total": 38, "places_left_out_before": [],
        "judged": True, "as_predicted": False}
    assert (details(plain, "S2.2")["judged"], details(plain, "S2.2")["not_judged"]) == (3, 0)


def test_s2_fails_on_another_total_of_the_first_request_and_of_later_ones(plain):
    plain.session([answer(1, say("Own one."), usage=OTHER_TOTAL),
                   answer(2, say("Own two."), usage={"cache_read_input_tokens": 25}),
                   answer(3, say("Own three."), usage={"cache_creation_input_tokens": 0})])
    done, rows = plain.check()
    assert done.returncode == 1
    by_id = {row[0]: row for row in rows}
    assert by_id["S1.1"][1] == "PASS" and by_id["S2.1"][1] == "FAIL"
    assert by_id["S2.1"][2] == (
        "3 of 3 request(s) judged do not have the predicted input total: request 1 (step 1, record 1, create): 32 "
        "against 33 predicted (recorded 33 + own output 0 - recorded output 0); request 2 (step 2, record 2, create): "
        "38 against 33 predicted (recorded 33 + own output 5 - recorded output 5); request 3 (step 3, record 3, "
        "create): 23 against 33 predicted (recorded 33 + own output 10 - recorded output 10); first request: total "
        "input tokens differ: original 33, replay 32; input/cache_creation/cache_read: original 3/10/20, replay "
        "3/10/19")
    assert [row["as_predicted"] for row in details(plain, "S2.1")["requests"]] == [False, False, False]
    assert done.stdout.splitlines()[1].startswith("session: 9 row(s), 1 FAIL;")


def test_s2_does_not_judge_what_follows_a_step_that_ended_early(loop):
    """After a step that ended early the session's conversation lacks the recorded tool results:
    the recording predicts no total for the requests after it."""
    loop.session([answer(11, say("No tool needed.")),
                  *answers(*FOLLOWING[2:], first=12)])
    done, rows = loop.check()
    by_id = {row[0]: row for row in rows}
    assert by_id["S1.1"][1] == "PASS" and "; steps: 1 ended early, 2 follows, 3 follows; " in by_id["S1.1"][2]
    assert by_id["S2.1"][1] == "PASS" and by_id["S2.1"][2].startswith("1 request(s) judged, each with the input total")
    assert by_id["S2.1"][2].endswith(
        "; 4 request(s) not judged, the session had left out a place of the script before them: request 2 (step 2, "
        "record 3, create), request 3 (step 2, record 4, continue), request 4 (step 2, record 5, continue), request 5 "
        "(step 3, record 6, create)")
    assert details(loop, "S2.1")["requests"][1]["places_left_out_before"] == [2]
    # the place the session left out is not covered
    assert by_id["SC"][1] == "FAIL" and by_id["SC"][2] == (
        "1 of 6 places of the script were sent in no session: record 2 (step 1, continue); 1 session(s); places "
        "sent, session 1: 5")
    assert details(loop, "SC") == {"places": 6, "not_reached": [2], "sessions_by_record": {
        "1": [1], "2": [], "3": [1], "4": [1], "5": [1], "6": [1]}}


def test_sc_is_met_by_sessions_that_together_reach_every_place(loop):
    loop.session([answer(11, say("No tool needed.")), *answers(*FOLLOWING[2:], first=12)])  # leaves out record 2
    loop.session(answers(FOLLOWING[0], FOLLOWING[1], (call(23, "Read"),), first=21))        # diverges at record 3
    done, rows = loop.check()
    by_id = {row[0]: row for row in rows}
    assert by_id["SC"][1] == "PASS" and by_id["SC"][2] == (
        "all 6 places of the script were sent in at least one of 2 session(s); places sent, session 1: 5, session 2: 3")
    assert "; steps: 1 follows, 2 diverged, 3 not reached; " in by_id["S1.2"][2]


@pytest.mark.parametrize("second, complaint, steps", [
    (BAD_REQUEST, "request 2 (step 2, record 2, create): HTTP 400, error type invalid_request_error",
     "1 follows, 2 stopped, 3 not reached"),
    (text_reply(complete=False), "request 2 (step 2, record 2, create): stream is incomplete: no message_stop",
     "1 follows, 2 stopped, 3 not reached"),
    (text_reply() | {"cut": True}, "the connection ended with IncompleteRead", "1 follows, 2 stopped, 3 not reached"),
])
def test_s1_fails_on_a_request_that_was_not_accepted(plain, second, complaint, steps):
    plain.session([answer(1, say("Own one.")), second])
    done, rows = plain.check()
    assert done.returncode == 1
    by_id = {row[0]: row for row in rows}
    assert by_id["S1.1"][1] == "FAIL" and complaint in by_id["S1.1"][2] and f"; steps: {steps}; " in by_id["S1.1"][2]
    # the first request was answered: S2 stands; the steps after it were reached by no session
    assert by_id["S2.1"][1] == "PASS" and by_id["S2.1"][2].endswith("predicted total: none")
    assert by_id["S2.1"][2].startswith("1 request(s) judged, ")
    assert statuses(rows)[2:] == [("S3.1", "PASS"), ("S3.2", "SKIP"), ("S3.3", "SKIP"), ("S4.1", "SKIP"),
                                  ("S4.2", "SKIP"), ("S4.3", "SKIP"), ("SC", "FAIL")]
    assert by_id["SC"][2] == ("1 of 3 places of the script were sent in no session: record 3 (step 3, create); "
                              "1 session(s); places sent, session 1: 2")
    assert by_id["S3.2"][2].startswith("no session reached the step; ended early 0, diverged 0, not reached 0, "
                                       "stopped by a request without a complete answer 1 (session 1)")
    assert by_id["S4.1"][2].startswith("1 session(s) with a text answer, 3 needed")


def test_s1_fails_on_the_prefix_mismatch_header_although_the_session_ran_through(plain):
    done = plain.session([answer(1, say("Own one.")), answer(2, say("Own two."), headers=MISMATCH),
                          answer(3, say("Own three."))])
    assert done.returncode == 0  # replay only sends; the header is for compare_replay to judge
    done, rows = plain.check()
    assert statuses(rows)[0] == ("S1.1", "FAIL")
    assert "request 2 (step 2, record 2, create): the response has the header anthropic-thinking-prefix-mismatch; " \
           "steps: 1 follows, 2 follows, 3 follows" in rows[0][2]


def test_a_session_that_met_only_a_busy_api_says_nothing(plain):
    plain.session([busy_reply(), busy_reply(529, "overloaded_error")])
    done, rows = plain.check()
    assert done.returncode == 0
    assert statuses(rows)[:2] == [("S1.1", "SKIP"), ("S2.1", "SKIP")]
    assert rows[0][2].startswith("no request of the session was looked at by the API; 2 request(s) answered with "
                                 "429 or 529 left out; steps: 1 stopped, 2 not reached, 3 not reached")
    assert {status for _, status in statuses(rows)} == {"SKIP"}
    assert rows[-1][0] == "SC" and rows[-1][2] == "no request of any session was looked at by the API"


def test_a_repeated_request_is_judged_by_its_second_answer(plain):
    plain.session([busy_reply(), *answers((say("Own one."),), (say("Own two."),), (say("Own three."),))])
    done, rows = plain.check()
    assert statuses(rows)[:2] == [("S1.1", "PASS"), ("S2.1", "PASS")]
    assert rows[0][2].startswith("3 request(s) (3 create)") and "; 1 request(s) answered with 429 or 529 left out; " \
        "steps: 1 follows, 2 follows, 3 follows" in rows[0][2]


def test_s3_counts_the_sessions_that_reached_a_step(loop):
    same_input = {"type": "tool_use", "id": "toolu_own1", "name": "Bash", "input": {"file_path": "/tmp/file-1"}}
    loop.session(answers((same_input,), *FOLLOWING[1:]))                     # follows throughout
    loop.session(answers((say("No tool needed."),), *FOLLOWING[2:], first=11))  # step 1 ends early, then follows
    loop.session(answers((call(21, "Read"),), first=21))                        # diverges in step 1
    done, rows = loop.check()
    by_id = {row[0]: row for row in rows}
    assert [by_id[f"S1.{n}"][1] for n in (1, 2, 3)] == ["PASS"] * 3 and [by_id[f"S2.{n}"][1] for n in (1, 2, 3)] == ["PASS"] * 3
    assert by_id["S1.2"][2].startswith("5 request(s) (3 create, 2 continue), each HTTP 200")
    assert "; steps: 1 diverged, 2 not reached, 3 not reached; " in by_id["S1.3"][2]
    assert by_id["S3.1"][1] == "FAIL" and by_id["S3.1"][2] == (
        "1 of 3 session(s) that reached the step follow the script; ended early 1 (session 2), diverged 1 (session 3), "
        "not reached 0, stopped by a request without a complete answer 0; session 2 ended early at record 1: text for "
        "tools, recorded ['Bash'], replay no tool; session 3 diverged at record 1: other tools, recorded ['Bash'], "
        "replay ['Read']; tool calls with an input identical to the recorded one: 1 of 1")
    assert by_id["S3.2"][1] == "PASS" and by_id["S3.2"][2] == (
        "2 of 2 session(s) that reached the step follow the script; ended early 0, diverged 0, not reached 1 (session "
        "3), stopped by a request without a complete answer 0; tool calls with an input identical to the recorded "
        "one: 0 of 6")
    assert by_id["S3.3"][1] == "PASS"
    # the final text of step 1: a session that followed and one that ended early; two are not enough
    assert by_id["S4.1"][1] == "SKIP" and by_id["S4.1"][2] == (
        "2 session(s) with a text answer, 3 needed; 0 complete session(s) without text left out; of these, sessions "
        "whose step ended early: 2")
    assert done.returncode == 1
    assert details(loop, "S3.1")["sessions"] == {"follows": [1], "ended early": [2], "diverged": [3],
                                                 "not reached": [], "stopped": []}
    assert by_id["SC"][1] == "PASS" and by_id["SC"][2].endswith("places sent, session 1: 6, session 2: 5, session 3: 1")


def test_s4_fails_when_the_recorded_answer_is_unlike_the_replays(plain):
    for first in (1, 4, 7):
        plain.session(answers((say("Own one."),), (say("Own two."),), (say("the same short reply"),), first=first))
    done, rows = plain.check()
    by_id = {row[0]: row for row in rows}
    assert by_id["S4.3"][1] == "FAIL" and "(a) median word-set similarity original-replay" in by_id["S4.3"][2]
    assert by_id["S3.3"][1] == "PASS"  # the decision was the recorded one all the same


@pytest.mark.parametrize("replies, status, reason", [
    ([BAD_REQUEST], "PASS", "mutation halve-system-message: rejected: HTTP 400, error type invalid_request_error; "
                            "anthropic-thinking-prefix-mismatch header absent; recording "),
    ([text_reply(usage=OTHER_TOTAL)], "PASS", "mutation halve-system-message: accepted, total input tokens differ: "
                                              "original 33, damaged 32; anthropic-thinking-prefix-mismatch header absent"),
    ([text_reply()], "FAIL", "mutation halve-system-message: accepted with the same total input tokens (33) as the "
                             "recorded first request; "),
    ([busy_reply(), busy_reply()], "SKIP", "no request of the session was looked at by the API"),
    ([busy_reply(), text_reply(usage=OTHER_TOTAL)], "PASS", "accepted, total input tokens differ"),
])
def test_sk_judges_the_damaged_first_request(plain, replies, status, reason):
    plain.session(replies, *MUTATION)
    done, rows = plain.check()
    assert statuses(rows) == [("SK.1", status)] and reason in rows[0][2]
    assert done.stdout.splitlines()[1] == (f"session: 1 row(s), {int(status == 'FAIL')} FAIL; session adapted: 0 "
                                           f"row(s), 0 FAIL" + NO_ATTEMPTS)


def test_a_damaged_session_is_no_evidence_for_s1_to_s4(plain):
    plain.session(as_recorded())
    plain.session([text_reply(usage=OTHER_TOTAL)], *MUTATION)
    done, rows = plain.check()
    assert [row_id for row_id, _ in statuses(rows)] == ["S1.1", "S2.1", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3",
                                                        "SC", "SK.2"]
    assert details(plain, "S3.1")["sessions"]["follows"] == [1]
    # the damaged request does not count for the coverage either
    assert details(plain, "SC")["sessions_by_record"] == {"1": [1], "2": [1], "3": [1]}


def test_adapted_sessions_get_rows_of_their_own(oauth_loop):
    oauth_loop.session(answers(*FOLLOWING), *ADAPT)
    oauth_loop.session([BAD_REQUEST], *ADAPT, *MUTATION)
    done, rows = oauth_loop.check()
    assert done.returncode == 0, done.stdout
    assert [row_id for row_id, _ in statuses(rows)] == ["S1a.1", "S2a.1", "S3a.1", "S3a.2", "S3a.3", "S4a.1", "S4a.2",
                                                        "S4a.3", "SCa", "SKa.2"]
    assert done.stdout.splitlines()[1] == "session: 0 row(s), 0 FAIL; session adapted: 10 row(s), 0 FAIL" + NO_ATTEMPTS
    by_id = {row[0]: row[2] for row in rows}
    assert "; adapted: oauth-to-key (drop-oauth-beta); recording " in by_id["S1a.1"]
    assert "; adapted: oauth-to-key (drop-oauth-beta); recording " in by_id["SKa.2"]
    stored = json.loads((oauth_loop.run / "compare_replay.json").read_text())
    assert all(check["adapted"] and check["of_session"] for check in stored["checks"])


def test_session_rows_are_counted_apart_from_the_rows_of_single_records(plain):
    assert plain.send(1, text_reply()).returncode == 0  # the first record, as recorded: rows D1-D4
    plain.session(as_recorded())
    done, rows = plain.check()
    assert done.stdout.splitlines()[1] == ("session: 9 row(s), 0 FAIL; session adapted: 0 row(s), 0 FAIL; strict: 4 "
                                           "row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL" + NO_CONTINUE)
    assert [row_id for row_id, _ in statuses(rows)] == ["S1.1", "S2.1", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3",
                                                        "SC", "D1.1.1", "D2.1.1", "D3.1", "D4.1"]
    stored = json.loads((plain.run / "compare_replay.json").read_text())
    assert [check.get("of_session", False) for check in stored["checks"]] == [True] * 9 + [False] * 4


def test_sessions_and_attempts_an_earlier_version_stored_are_still_read(plain):
    """Before 2026-12-04 tools/replay wrote to session/ and replay/; new ones are added beside them."""
    assert plain.send(1, text_reply()).returncode == 0
    plain.session(as_recorded())
    (plain.run / "replay_autonomous").rename(plain.run / "session")
    (plain.run / "replay_verbatim").rename(plain.run / "replay")
    before = plain.check()[1]
    assert [row[0] for row in before] == ["S1.1", "S2.1", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3", "SC",
                                          "D1.1.1", "D2.1.1", "D3.1", "D4.1"]
    assert plain.send(1, text_reply()).returncode == 0
    plain.session(as_recorded(4))
    done, rows = plain.check()
    assert done.stdout.splitlines()[0] == f"updated file {plain.run / 'compare_replay.json'}"
    assert [row[0] for row in rows] == ["S1.1", "S2.1", "S1.2", "S2.2", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3",
                                        "SC", "D1.1.1", "D2.1.1", "D1.1.2", "D2.1.2", "D3.1", "D4.1"]
    assert details(plain, "SC")["sessions_by_record"]["1"] == [1, 2]


def test_a_session_number_stored_twice_is_a_failing_row(plain):
    plain.session(as_recorded())
    (plain.run / "replay_autonomous").rename(plain.run / "session")
    (plain.run / "replay_autonomous" / "01").mkdir(parents=True)
    (plain.run / "replay_autonomous" / "01" / "session.json").write_text(
        (plain.run / "session" / "01" / "session.json").read_text())
    done, rows = plain.check()
    assert done.returncode == 1
    assert rows[0] == ["session.1", "FAIL", "replay_autonomous/01: session 1 is stored twice"]


def test_a_summary_that_disagrees_with_the_stored_responses_fails(plain):
    plain.session(as_recorded())
    plain.edit_json("replay_autonomous/01/session.json", lambda summary: summary["steps"][1].update(outcome="diverged"))
    done, rows = plain.check()
    assert done.returncode == 1 and ("session.1.summary", "FAIL") in statuses(rows)
    (row,) = [row for row in rows if row[0] == "session.1.summary"]
    assert "session.json gives the steps as" in row[2] and "the stored responses give" in row[2]
    assert ("S1.1", "PASS") in statuses(rows)


def test_an_unreadable_session_and_a_request_outside_the_script_fail(plain):
    plain.session(as_recorded())
    plain.session(as_recorded(4))
    (plain.run / "replay_autonomous" / "01" / "session.json").write_text("{")
    plain.edit_json("replay_autonomous/02/02/request.json", lambda meta: meta["place"].update(record=9))
    done, rows = plain.check()
    assert done.returncode == 1
    by_id = {row[0]: row for row in rows}
    assert by_id["session.1"][1:] == ["FAIL", "replay_autonomous/01: session.json is not readable"]
    assert by_id["S1.2"][1] == "FAIL" and "a request names record 9, which is not in the main chain" in by_id["S1.2"][2]


def test_a_changed_response_body_fails_s1(plain):
    plain.session(as_recorded())
    (plain.run / "replay_autonomous" / "01" / "03" / "response.body").write_bytes(b"event: ping\n\n")
    done, rows = plain.check()
    by_id = {row[0]: row for row in rows}
    assert by_id["S1.1"][1] == "FAIL" and "request 3 (step 3, record 3, create): response.body is missing or does " \
        "not match the sha256 in request.json" in by_id["S1.1"][2]
    # the summary said the step followed; what is stored no longer shows it
    assert by_id["session.1.summary"][1] == "FAIL" and by_id["S3.3"][1] == "SKIP"


def test_a_session_sent_with_force_gets_rows_of_its_own(plain):
    plain.session(as_recorded())
    passed = (plain.run / "verify.json").read_text()
    (plain.run / "verify.json").unlink()
    plain.session(as_recorded(4), "--force")
    (plain.run / "verify.json").write_text(passed)
    done, rows = plain.check()
    assert done.returncode == 0, done.stdout
    assert [row[0] for row in rows] == ["S1.1", "S2.1", "S3.1", "S3.2", "S3.3", "S4.1", "S4.2", "S4.3", "SC",
                                        "S1f.2", "S2f.2", "S3f.1", "S3f.2", "S3f.3", "S4f.1", "S4f.2", "S4f.3", "SCf"]
    assert done.stdout.splitlines()[1] == ("session: 9 row(s), 0 FAIL; session adapted: 0 row(s), 0 FAIL; strict: 0 "
                                           "row(s), 0 FAIL; adapted: 0 row(s), 0 FAIL; continue: 0 row(s), 0 FAIL; "
                                           "continue adapted: 0 row(s), 0 FAIL; forced: 9 row(s), 0 FAIL")
    by_id = {row[0]: row[2] for row in rows}
    assert "; forced, no evidence: sent although verify has not been run on this recording; recording " in by_id["S1f.2"]
    assert "forced" not in by_id["S1.1"]
    # the forced session is no evidence for the coverage of the run, nor for S3
    assert details(plain, "SC")["sessions_by_record"] == {"1": [1], "2": [1], "3": [1]}
    assert details(plain, "S3.1")["sessions"]["follows"] == [1] and details(plain, "S3f.1")["sessions"]["follows"] == [2]
    stored = json.loads((plain.run / "compare_replay.json").read_text())
    assert [check["forced"] for check in stored["checks"]] == [False] * 9 + [True] * 9
