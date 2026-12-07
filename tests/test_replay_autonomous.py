"""tools/replay_autonomous: a run replayed as a session of its own, against a local fake API that
answers by a script of its own."""

import json
import re

import pytest

from replay_setup import (  # noqa: F401
    BAD_REQUEST, BETA, KEY, LOOP, NEVER_PRINTED, ORIGINAL_TEXT, OWN_THINKING, PLAIN, RECORDED_CREDENTIAL, Setup, answer,
    api, as_program, busy_reply, call, loop, marked_loop, oauth_loop, plain, replay_autonomous, replaying, say,
    text_reply,
)
from synthetic import SESSION_ID, THINKING, billing_fields

session = replay_autonomous.sessions
from extracted import load_index  # noqa: E402  (tools/ is on the path once a tool is loaded)

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
# what the model and the server made in the recorded session, by the text it would leave in a body
RECORDED_MARKS = ("msg_test", "req_test", SESSION_ID, "prompt-of-step", THINKING["signature"], "Recorded answer",
                  ORIGINAL_TEXT)
RECORDED_TOOL_ID = re.compile(r"toolu_\d")
# the fake API following the recorded script of LOOP, with calls of its own
FOLLOWING = [(call(1),), (say("Own one."),), (OWN_THINKING, call(2), call(3, "Read")), (call(4),), (say("Own two."),),
             (say("Own three."),)]


def answers(*blocks_per_answer, first=1):
    return [answer(n, *blocks) for n, blocks in enumerate(blocks_per_answer, start=first)]


def ids_of(body) -> tuple[str, str]:
    """The session id and the prompt id a body names."""
    return json.loads(body["metadata"]["user_id"])["session_id"], billing_fields(body["system"][0]["text"])["cc_prompt_id"]


def nothing_recorded(setup, own_texts=()):
    """No body that left holds an id or an answer of the recorded session; nothing printed gives content away."""
    for request in setup.server.requests:
        text = request["body"].decode()
        assert not [mark for mark in RECORDED_MARKS if mark in text] and not RECORDED_TOOL_ID.search(text)
        headers = {name.lower(): value for name, value in request["headers"]}
        assert headers["x-api-key"] == KEY and headers["anthropic-beta"] == BETA
        assert headers["user-agent"].startswith("claude-replay/")
        assert not [name for name in headers if name.startswith(("x-claude", "x-app", "x-stainless", "authorization"))]
        assert RECORDED_CREDENTIAL not in str(request["headers"])


def quiet(done, *own_texts):
    for text in (*NEVER_PRINTED, *own_texts, "note 1", "file text", "own command"):
        assert text not in done.stdout and text not in done.stderr


def outcomes(setup, number=1) -> list[str]:
    return [step["outcome"] for step in setup.session_json(number)["steps"]]


# ---- a run without tools ---------------------------------------------------------

def test_a_session_without_tools_carries_the_servers_answers(plain):
    done = plain.session(answers((say("Own one."),), (OWN_THINKING, say("Own two.")), (say("Own three."),)))
    assert done.returncode == 0, done.stdout + done.stderr
    first, second, third = plain.sent()
    nothing_recorded(plain)
    quiet(done, "Own one.", "My own thought.")

    # the first request is the recorded one, except for the session id and the prompt id
    own_session, prompt_1 = ids_of(first)
    assert UUID.fullmatch(own_session) and UUID.fullmatch(prompt_1) and own_session != prompt_1
    raw = plain.server.requests[0]["body"].decode()
    assert raw.count(own_session) == 2 and raw.count(prompt_1) == 1
    assert raw.replace(own_session, SESSION_ID).replace(prompt_1, "prompt-of-step-1") == plain.recorded[0].decode()
    assert first["data_flow"]["session"]["id"] == own_session and first["data_flow"]["previous_message_ids"] == []
    assert first["diagnostics"] == {"previous_message_id": None}
    assert "cc_prev_req" not in billing_fields(first["system"][0]["text"])

    # the second: the server's first answer as history, the ids of the server's first response
    assert [m["role"] for m in second["messages"]] == ["user", "system", "assistant", "user", "system"]
    assert second["messages"][2] == {"role": "assistant", "content": [say("Own one.")]}
    assert second["messages"][1]["content"] == "note 1"  # spelled as the recorded request spells it there (R2)
    assert second["messages"][3:] == json.loads(plain.recorded[1])["messages"][3:]
    fields = billing_fields(second["system"][0]["text"])
    assert fields["cc_prev_req"] == "req_own1" and fields["cc_turn_index"] == "1" and fields["cch"] == "abc01"
    assert second["diagnostics"] == {"previous_message_id": "msg_own1"}
    assert second["data_flow"]["previous_message_ids"] == ["msg_own1"]
    session_2, prompt_2 = ids_of(second)
    assert session_2 == own_session and UUID.fullmatch(prompt_2) and prompt_2 != prompt_1

    # the third: both answers of the server, the thinking block with the server's signature
    assert third["messages"][2] == {"role": "assistant", "content": [say("Own one.")]}
    assert third["messages"][5] == {"role": "assistant", "content": [OWN_THINKING, say("Own two.")]}
    assert billing_fields(third["system"][0]["text"])["cc_prev_req"] == "req_own2"
    assert third["diagnostics"] == {"previous_message_id": "msg_own2"}
    assert len({ids_of(body)[1] for body in (first, second, third)}) == 3
    for body, recorded in zip((first, second, third), plain.recorded):
        assert {k: v for k, v in body.items() if k in ("model", "max_tokens", "stream", "tools", "thinking")} \
            == {k: v for k, v in json.loads(recorded).items() if k in ("model", "max_tokens", "stream", "tools", "thinking")}
        assert body["system"][1:] == json.loads(recorded)["system"][1:]

    assert outcomes(plain) == ["follows"] * 3
    assert done.stdout.splitlines()[0] == f"created dir {plain.run / 'replay_autonomous'}"
    assert done.stdout.splitlines()[-1] == "session 1: completed; steps: 1 follows, 2 follows, 3 follows; 3 request(s)"
    assert "session 1 request 2 (step 2, record 2, create): status 200; text" in done.stdout


def test_what_a_session_stores(plain):
    plain.session(answers((say("Own one."),), (OWN_THINKING, say("Own two.")), (say("Own three."),)))
    summary = plain.session_json()
    assert summary["outcome"] == "completed" and summary["mutation"] is None and summary["adaptation"] is None
    assert summary["ids_made"] == {"session_ids": 1, "prompt_ids": 3}
    assert [(r["request"], r["record"], r["step"], r["kind"], r["outcome"], r["status"]) for r in summary["requests"]] \
        == [(n, n, n, "create", "ok", 200) for n in (1, 2, 3)]
    assert summary["steps"][1]["decisions"] == [{
        "record": 2, "request": 2, "decision": "text", "recorded_tools": [], "replay_tools": [],
        "identical_inputs": 0, "recorded_stop_reason": "end_turn", "replay_stop_reason": "end_turn"}]
    folder, meta = plain.request_json(1, 3)
    body = (folder / "request.body").read_bytes()
    assert body == plain.server.requests[2]["body"] and meta["request"]["body_sha256"] == replaying.sha256(body)
    assert meta["request"]["recorded_body_sha256"] == replaying.sha256(plain.recorded[2])
    assert meta["request"]["undamaged_body_sha256"] == meta["request"]["body_sha256"]
    assert meta["place"] == {"record": 3, "step": 3, "kind": "create", "flow": 3} and meta["sent"] is True
    assert ["x-api-key", "<redacted>"] in meta["request"]["headers"]
    assert meta["response"]["status"] == 200 and ["request-id", "req_own3"] in meta["response"]["headers"]
    assert (folder / "response.body").read_bytes() == answer(3, say("Own three."))["body"]
    assert isinstance(meta["recording_age_seconds"], int)
    # the check before sending: counts, and nothing found
    assert meta["check"] == {
        "recorded_ids_searched": {"message_ids": 3, "request_ids": 2, "tool_use_ids": 0, "thinking_signatures": 1,
                                  "session_ids": 1, "prompt_ids": 3},
        "recorded_ids_found": {kind: 0 for kind in session.ID_KINDS}, "assistant_messages": 2,
        "assistant_messages_not_of_this_session": 0, "own_answers_equal_to_a_recorded_answer": 0, "problems": []}
    # where each part came from: paths and sources, no values
    sources = {entry["path"]: entry for entry in meta["sources"]}
    assert sources["tools"] == {"path": "tools", "source": "recorded request", "record": 3}
    assert sources["messages[2]"] == {"path": "messages[2]", "role": "assistant",
                                      "source": "the replay's own response", "request": 1}
    assert sources["messages[5]"]["request"] == 2
    assert sources["messages[1]"] == {"path": "messages[1]", "role": "system", "source": "recorded request",
                                      "record": 3, "part": "history"}
    assert sources["messages[7]"]["part"] == "new content"
    assert sources["system[0].text cc_prev_req"] == {
        "path": "system[0].text cc_prev_req", "source": "request-id header of the replay's previous response", "request": 2}
    assert sources["diagnostics.previous_message_id"]["source"] == "message id of the replay's previous response"
    assert sources["metadata.user_id session_id"]["source"] == "made anew, one per session"
    stored = json.dumps(meta) + json.dumps(summary)
    assert KEY not in stored and "Own one." not in stored and "note 1" not in stored


def test_every_session_has_ids_of_its_own(plain):
    texts = [(say(f"Own {n}."),) for n in range(1, 7)]
    done = plain.session(answers(*texts), "--attempts", "2")
    assert done.returncode == 0 and len(plain.server.requests) == 6
    bodies = plain.sent()
    assert len({ids_of(body)[0] for body in bodies[:3]}) == 1 and len({ids_of(body)[0] for body in bodies}) == 2
    assert len({ids_of(body)[1] for body in bodies}) == 6
    # the second session starts anew: no history, no predecessor
    assert len(bodies[3]["messages"]) == 2 and bodies[3]["diagnostics"] == {"previous_message_id": None}
    assert bodies[4]["messages"][2]["content"] == [say("Own 4.")]
    assert plain.session_json(2)["session"] == 2 and outcomes(plain, 2) == ["follows"] * 3
    assert done.stdout.splitlines()[:2] == [
        f"created dir {plain.run / 'replay_autonomous'}",
        "sending up to 6 request(s): 2 session(s), each up to 3 request(s) over 3 step(s), with the API key, "
        "strict; at most 200 request(s) in all, repeats included"]


def test_fed_with_the_recorded_answers_the_builder_rebuilds_every_recorded_request(loop):
    """The session builder puts requests together as Claude Code does: with the recorded answers
    and the recorded ids in place of its own it gives back the recorded bodies, byte for byte."""
    index, _ = load_index(loop.run)
    script = session.load_script(loop.run, index)
    own = session.Session(script)
    own.session_id = SESSION_ID
    own.prompt_ids = {place["prompt_id"]: place["prompt_id"] for place in script["places"]}
    for n, place in enumerate(script["places"], start=1):
        body, tags, _ = own.build(place)
        assert session.serialise(body) == loop.recorded[n - 1]
        own.follow(place, place["message"])
        own.record(n, place, body, tags, place["message"], f"req_test{n}")
    assert [(p["kind"], p["history"]) for p in script["places"]] == [
        ("create", 0), ("continue", 0), ("create", 6), ("continue", 0), ("continue", 0), ("create", 15)]


def test_the_builder_follows_r1(marked_loop):
    """A tool_result block that a continue request sent with the cache marker stands in the next
    create request without it, in the recording and in what the builder puts together."""
    setup = marked_loop
    recorded = [json.loads(body) for body in setup.recorded]
    assert [len(body["messages"]) for body in recorded if body["thread"]["type"] == "continue"] == [1, 1, 1]
    assert all("cache_control" in body["messages"][0]["content"][-1]
               for body in recorded if body["thread"]["type"] == "continue")
    index, _ = load_index(setup.run)
    script = session.load_script(setup.run, index)
    own = session.Session(script)
    own.session_id = SESSION_ID
    own.prompt_ids = {place["prompt_id"]: place["prompt_id"] for place in script["places"]}
    for n, place in enumerate(script["places"], start=1):
        body, tags, _ = own.build(place)
        assert session.serialise(body) == setup.recorded[n - 1]
        own.follow(place, place["message"])
        own.record(n, place, body, tags, place["message"], f"req_test{n}")

    done = setup.session(answers(*FOLLOWING))
    assert done.returncode == 0, done.stdout + done.stderr
    assert outcomes(setup) == ["follows"] * 3
    sent = setup.sent()
    results = [block for body in sent if body["thread"]["type"] == "continue" for block in body["messages"][0]["content"]]
    assert [("cache_control" in block) for block in results] == [True, False, True, True]
    in_history = [block for message in sent[5]["messages"] if isinstance(message["content"], list)
                  for block in message["content"] if block.get("type") == "tool_result"]
    assert len(in_history) == 4 and not any("cache_control" in block for block in in_history)
    assert {block["tool_use_id"] for block in in_history} == {f"toolu_own{n}" for n in (1, 2, 3, 4)}


def test_a_marker_that_stays_on_a_tool_result_block_in_history_is_no_script(marked_loop):
    """R1 goes one way: the builder reads only a recording that verify would pass."""
    index, _ = load_index(marked_loop.run)
    script = session.load_script(marked_loop.run, index)
    later, earlier = script["places"][2], script["places"][1]
    with_marker = earlier["request"]["messages"][0]
    without = later["request"]["messages"][3]
    assert session.same_message(with_marker, without) and not session.same_message(without, with_marker)
    other_key = {"role": "user", "content": [block | {"citations": 1} for block in without["content"]]}
    assert not session.same_message(other_key, without)


# ---- a run with a tool loop --------------------------------------------------------

def test_recorded_results_answer_the_servers_own_tool_calls(loop):
    done = loop.session(answers(*FOLLOWING))
    assert done.returncode == 0, done.stdout + done.stderr
    bodies = loop.sent()
    nothing_recorded(loop)
    quiet(done)
    assert outcomes(loop) == ["follows"] * 3 and len(bodies) == 6
    own_session = ids_of(bodies[0])[0]

    # the continue request: the recorded result under the id of the server's call
    resume = bodies[1]
    assert resume["thread"] == {"type": "continue", "previous_message_id": "msg_own1"}
    assert resume["messages"][0] == {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_own1", "content": "file text 1", "is_error": False}]}
    assert resume["messages"][1:] == json.loads(loop.recorded[1])["messages"][1:]
    assert "tools" not in resume and len(resume["system"]) == 1
    assert resume["diagnostics"] == {"previous_message_id": "msg_own1"}
    assert billing_fields(resume["system"][0]["text"])["cc_prev_req"] == "req_own1"
    assert ids_of(resume) == ids_of(bodies[0])  # one prompt id for the requests of a step

    # the next step's full request: the server's tool_use block, with its input, and the recorded result
    full = bodies[2]
    assert full["thread"] == {"type": "create"}
    assert [m["role"] for m in full["messages"]] == ["user", "system", "assistant", "user", "system", "assistant",
                                                     "user", "system"]
    assert full["messages"][2] == {"role": "assistant", "content": [call(1)]}
    assert full["messages"][3] == resume["messages"][0]
    assert full["messages"][4]["content"] == "note 1b" and full["messages"][5]["content"] == [say("Own one.")]
    assert full["diagnostics"] == {"previous_message_id": "msg_own2"}

    # two tool calls in one response: two recorded results, matched in order
    two = bodies[3]
    assert [(b["tool_use_id"], b["content"]) for b in two["messages"][0]["content"]] == [
        ("toolu_own2", "file text 2"), ("toolu_own3", "file text 3")]
    assert bodies[4]["messages"][0]["content"][0]["tool_use_id"] == "toolu_own4"

    # the last full request holds the whole of the session's own conversation
    last = bodies[5]
    assert last["messages"][8] == {"role": "assistant", "content": [OWN_THINKING, call(2), call(3, "Read")]}
    assert [m["role"] for m in last["messages"]] == [m["role"] for m in json.loads(loop.recorded[5])["messages"]]
    assert ids_of(last)[0] == own_session

    decisions = [d for step in loop.session_json()["steps"] for d in step["decisions"]]
    assert [(d["record"], d["decision"], d["replay_tools"], d["identical_inputs"]) for d in decisions] == [
        (1, "same tools", ["Bash"], 0), (2, "text", [], 0), (3, "same tools", ["Bash", "Read"], 0),
        (4, "same tools", ["Bash"], 0), (5, "text", [], 0), (6, "text", [], 0)]
    assert "session 1 request 3 (step 2, record 3, create): status 200; same tools (Bash, Read)" in done.stdout
    _, meta = loop.request_json(1, 3)
    sources = {entry["path"]: entry for entry in meta["sources"]}
    assert sources["messages[3]"] == {"path": "messages[3]", "role": "user", "source": "recorded request", "record": 3,
                                      "part": "history", "tool_use_ids": "1 from the replay's own tool calls"}
    assert meta["check"]["recorded_ids_searched"]["tool_use_ids"] == 4


def test_subscription_shape_data_flow_and_edges_carry_own_ids(oauth_loop):
    oauth_loop.session(answers(*FOLLOWING))
    bodies = oauth_loop.sent()
    own_session = ids_of(bodies[0])[0]

    def tool_ids(body):
        return [edge["trigger"]["tool_use_id"] for edge in body["data_flow"]["edges"]]

    def apart_from_ids(body):
        return [edge | {"trigger": edge["trigger"] | {"tool_use_id": None},
                        "destination": edge["destination"] | {"id": None}} for edge in body["data_flow"]["edges"]]

    assert [tool_ids(body) for body in bodies] == [
        [], ["toolu_own1"], ["toolu_own1"], ["toolu_own2", "toolu_own3"], ["toolu_own4"],
        ["toolu_own1", "toolu_own2", "toolu_own3", "toolu_own4"]]  # a full request adds up the session's own edges
    for n, (body, recorded) in enumerate(zip(bodies, map(json.loads, oauth_loop.recorded))):
        assert apart_from_ids(body) == apart_from_ids(recorded)  # source and action as recorded
        assert {edge["destination"]["id"] for edge in body["data_flow"]["edges"]} <= {own_session}
        assert body["data_flow"]["session"] == {"type": "claude_code_session", "id": own_session}
        assert body["data_flow"]["previous_message_ids"] == ([f"msg_own{n}"] if n else [])
        assert body["data_flow"]["complete"] is True
    sources = {entry["path"]: entry["source"] for entry in oauth_loop.request_json(1, 2)[1]["sources"]}
    assert sources["data_flow.edges"] == "recorded request" and sources["data_flow.session.id"].startswith("made anew")


def test_a_tool_call_with_the_recorded_input_is_counted(loop):
    same_input = {"type": "tool_use", "id": "toolu_own1", "name": "Bash", "input": {"file_path": "/tmp/file-1"}}
    loop.session(answers((same_input,), *FOLLOWING[1:]))
    decisions = [d for step in loop.session_json()["steps"] for d in step["decisions"]]
    assert [d["identical_inputs"] for d in decisions] == [1, 0, 0, 0, 0, 0]


# ---- outcomes -------------------------------------------------------------------

def test_text_where_the_recording_called_a_tool_ends_the_step_early_and_the_session_goes_on(loop):
    done = loop.session(answers((say("No tool needed."),), *FOLLOWING[2:]))
    assert done.returncode == 0, done.stdout + done.stderr
    assert outcomes(loop) == ["ended early", "follows", "follows"]
    bodies = loop.sent()
    nothing_recorded(loop)
    assert len(bodies) == 5
    # step 2 starts from the session's own, shorter conversation: no tool result that was never asked for
    assert [m["role"] for m in bodies[1]["messages"]] == ["user", "system", "assistant", "user", "system"]
    assert bodies[1]["messages"][2]["content"] == [say("No tool needed.")]
    assert bodies[1]["messages"][3:] == json.loads(loop.recorded[2])["messages"][6:]
    assert bodies[1]["data_flow"]["edges"] == []
    assert [e["trigger"]["tool_use_id"] for e in bodies[4]["data_flow"]["edges"]] == ["toolu_own2", "toolu_own3",
                                                                                     "toolu_own4"]
    assert loop.session_json()["steps"][0]["decisions"][0]["decision"] == "text for tools"
    assert "session 1: completed; steps: 1 ended early, 2 follows, 3 follows; 5 request(s)" in done.stdout


@pytest.mark.parametrize("replies, decision, at, steps", [
    ([(call(1, "Read"),)], "other tools", 1, ["diverged", "not reached", "not reached"]),
    ([(call(1), call(2))], "other number of tools", 1, ["diverged", "not reached", "not reached"]),
    # a call where the recording ended with text: the recorded results of the step are used up
    ([(call(1),), (call(2),)], "tools for text", 2, ["diverged", "not reached", "not reached"]),
    ([(call(1),), (say("Own one."),), (OWN_THINKING, call(2)), ], "other number of tools", 3,
     ["follows", "diverged", "not reached"]),
    ([*FOLLOWING[:5], (call(5),)], "tools for text", 6, ["follows", "follows", "diverged"]),
])
def test_a_call_without_a_recorded_result_stops_the_session_as_diverged(loop, replies, decision, at, steps):
    done = loop.session(answers(*replies))
    assert done.returncode == 0, done.stdout + done.stderr  # a divergence is a result, not an error of the tool
    assert outcomes(loop) == steps and len(loop.server.requests) == len(replies)
    summary = loop.session_json()
    assert summary["outcome"] == "diverged"
    last = [d for step in summary["steps"] for d in step["decisions"]][-1]
    assert (last["record"], last["decision"]) == (at, decision)
    assert f"session 1: diverged; steps: {', '.join(f'{n} {o}' for n, o in enumerate(steps, start=1))}" in done.stdout


def test_a_tool_call_where_a_run_without_tools_answered_diverges(plain):
    plain.session(answers((call(1),)))
    assert outcomes(plain) == ["diverged", "not reached", "not reached"] and len(plain.server.requests) == 1


def test_the_next_session_starts_after_a_divergence(loop):
    done = loop.session([answer(1, call(1, "Read")), *answers(*FOLLOWING, first=2)], "--attempts", "2")
    assert done.returncode == 0 and len(loop.server.requests) == 7
    assert loop.session_json(1)["outcome"] == "diverged" and loop.session_json(2)["outcome"] == "completed"


# ---- stopping --------------------------------------------------------------------

def test_a_rejected_request_ends_the_session_and_the_call(plain):
    done = plain.session([answer(1, say("Own one.")), BAD_REQUEST], "--attempts", "2")
    assert done.returncode == 1 and len(plain.server.requests) == 2
    assert "session 1 request 2 (step 2, record 2, create): status 400, error invalid_request_error: " \
           "messages.1: unexpected role" in done.stdout
    assert outcomes(plain) == ["follows", "stopped", "not reached"]
    summary = plain.session_json()
    assert summary["outcome"] == "stopped" and summary["requests"][1]["status"] == 400
    assert not (plain.run / "replay_autonomous" / "02").exists()
    folder, meta = plain.request_json(1, 2)
    assert meta["response"]["status"] == 400 and (folder / "response.body").read_bytes() == BAD_REQUEST["body"]


@pytest.mark.parametrize("reply, said", [
    (text_reply(complete=False), "status 200, but stream is incomplete: no message_stop"),
    (text_reply() | {"cut": True}, "status 200, then IncompleteRead"),
])
def test_an_incomplete_answer_ends_the_session(plain, reply, said):
    done = plain.session([answer(1, say("Own one.")), reply])
    assert done.returncode == 1 and said in done.stdout
    assert outcomes(plain) == ["follows", "stopped", "not reached"]


def test_a_busy_api_gets_the_request_once_more(plain):
    done = plain.session([busy_reply(), *answers((say("Own one."),), (say("Own two."),), (say("Own three."),))])
    assert done.returncode == 0, done.stdout + done.stderr
    assert outcomes(plain) == ["follows"] * 3 and len(plain.server.requests) == 4
    assert plain.server.requests[0]["body"] == plain.server.requests[1]["body"]
    requests = plain.session_json()["requests"]
    assert [(r["request"], r["record"], r["outcome"], r["status"], r["repeat_of"]) for r in requests] == [
        (1, 1, "busy", 429, None), (2, 1, "ok", 200, 1), (3, 2, "ok", 200, None), (4, 3, "ok", 200, None)]
    assert "status 429, error rate_limit_error: try again later; once more in 0 s" in done.stdout
    assert plain.request_json(1, 2)[1]["repeat_of"] == 1
    # the history names the request that was answered
    assert billing_fields(plain.sent()[2]["system"][0]["text"])["cc_prev_req"] == "req_own1"


def test_a_request_is_repeated_once_only(plain):
    done = plain.session([busy_reply(), busy_reply(529, "overloaded_error")])
    assert done.returncode == 1 and len(plain.server.requests) == 2
    assert outcomes(plain) == ["stopped", "not reached", "not reached"]
    assert "status 529, error overloaded_error" in done.stdout


def test_max_requests_covers_the_whole_call_repeats_included(plain):
    refused = plain.session([], "--attempts", "2", "--max-requests", "5")
    assert refused.returncode == 2 and plain.server.requests == []
    assert "up to 6 request(s) needed (3 per session x 2 session(s)), --max-requests allows 5" in refused.stderr
    done = plain.session([busy_reply(), *answers((say("Own one."),), (say("Own two."),))], "--max-requests", "3")
    assert done.returncode == 1 and len(plain.server.requests) == 3
    assert "session 1: --max-requests is used up, request 4 is not sent" in done.stdout
    assert outcomes(plain) == ["follows", "follows", "not reached"] and plain.session_json()["outcome"] == "stopped"


# ---- what a session is refused for --------------------------------------------------

def test_no_session_without_a_passed_verify(plain):
    (plain.run / "verify.json").unlink()
    done = plain.session([])
    assert done.returncode == 2 and plain.server.requests == []
    assert done.stderr == ("cannot replay: verify has not been run on this recording. Run replay_autonomous --force "
                           "to send anyway.\n")
    assert not (plain.run / "replay_autonomous").exists() and done.stdout == ""


def test_force_sends_a_session_although_verify_did_not_pass_and_marks_it(plain):
    plain.edit_json("verify.json", lambda result: [check.update(status="FAIL") for check in result["checks"]
                                                   if check["id"] == "T2.1"])
    done = plain.session(answers((say("Own one."),), (say("Own two."),), (say("Own three."),)), "--force")
    assert done.returncode == 0 and len(plain.server.requests) == 3
    assert done.stdout.splitlines()[:2] == [
        f"created dir {plain.run / 'replay_autonomous'}",
        "forced: verify failed on this recording (FAIL in T2.1); what is sent is stored as forced and is no evidence"]
    state = {"state": "failed", "failed_rows": ["T2.1"]}
    summary = plain.session_json()
    assert summary["forced"] is True and summary["verify"] == state
    assert all(plain.request_json(1, n)[1]["forced"] is True and plain.request_json(1, n)[1]["verify"] == state
               for n in (1, 2, 3))
    # the check before sending is not what --force overrides: nothing recorded left with it either
    assert all(plain.request_json(1, n)[1]["check"]["problems"] == [] for n in (1, 2, 3))


def test_without_force_a_session_stores_that_it_is_not_forced(plain):
    plain.session(answers((say("Own one."),), (say("Own two."),), (say("Own three."),)))
    assert plain.session_json()["forced"] is False and plain.session_json()["verify"] == {"state": "passed"}
    assert plain.request_json(1, 2)[1]["forced"] is False


def test_a_changed_request_file_is_refused(plain):
    path = plain.run / "extract" / "002.request.json"
    path.write_bytes(path.read_bytes().replace(b"prompt 2", b"prompt X"))
    done = plain.session([])
    assert done.returncode == 2 and "does not match the sha256 in index.json" in done.stderr
    assert plain.server.requests == []


ADAPTED = ("adapted: the recording was made under the subscription (auth kind oauth), every request goes out with "
           "the API key and the value oauth-2025-04-20 is dropped from anthropic-beta (oauth-to-key); the results "
           "are judged in rows of their own")


def test_a_subscription_recording_is_adapted_without_a_flag_and_the_first_lines_say_so(oauth_loop):
    done = oauth_loop.session(answers(*FOLLOWING))
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[:3] == [
        f"created dir {oauth_loop.run / 'replay_autonomous'}", ADAPTED,
        "sending up to 6 request(s): 1 session(s), each up to 6 request(s) over 3 step(s), with the API key, adapted "
        "(oauth-to-key); at most 200 request(s) in all, repeats included"]
    assert len(oauth_loop.server.requests) == 6
    nothing_recorded(oauth_loop)  # also: anthropic-beta without the oauth value, the key, no token
    summary = oauth_loop.session_json()
    assert summary["adaptation"] == "oauth-to-key" and summary["recording_auth_kind"] == "oauth"
    assert oauth_loop.request_json(1, 2)[1]["adaptation"] == "oauth-to-key"
    assert oauth_loop.request_json(1, 2)[1]["adaptation_changes"] == [
        {"step": "drop-oauth-beta", "header": "anthropic-beta", "removed_value": "oauth-2025-04-20", "removed": 1}]
    assert "session 1 request 2 (step 1, record 2, continue, adapted oauth-to-key): status 200" in done.stdout


def test_a_key_recording_is_sent_strict_and_says_how_many_requests_it_is_about_to_make(plain):
    done = plain.session(answers((say("Own one."),), (say("Own two."),), (say("Own three."),)), "--attempts", "2")
    assert done.stdout.splitlines()[:2] == [
        f"created dir {plain.run / 'replay_autonomous'}",
        "sending up to 6 request(s): 2 session(s), each up to 3 request(s) over 3 step(s), with the API key, strict; "
        "at most 200 request(s) in all, repeats included"]
    assert "adapted" not in done.stdout and plain.session_json()["adaptation"] is None


def test_the_tool_runs_as_a_program(plain):
    plain.server.reply, plain.server.replies = None, answers((say("Own one."),), (say("Own two."),), (say("Own three."),))
    done = as_program("replay_autonomous", [str(plain.run), "--key-file", str(plain.key_file), "--base-url", plain.base])
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.splitlines()[-1] == "session 1: completed; steps: 1 follows, 2 follows, 3 follows; 3 request(s)"
    assert len(plain.server.requests) == 3


# ---- the damaged first request (check SK) ---------------------------------------------

def test_damaged_sends_the_first_request_damaged_and_nothing_else(plain):
    done = plain.session(answers((say("Own one."),)), "--damaged")
    assert done.returncode == 0, done.stdout + done.stderr
    (body,) = plain.sent()
    nothing_recorded(plain)
    assert body["messages"][1]["content"][0]["text"] == "not"  # half of "note 1"
    undamaged = json.loads(plain.recorded[0])
    assert body["messages"][0] == undamaged["messages"][0] and body["tools"] == undamaged["tools"]
    summary = plain.session_json()
    assert summary["outcome"] == "damaged request sent" and summary["mutation"] == "halve-system-message"
    _, meta = plain.request_json(1, 1)
    assert meta["mutation"] == "halve-system-message"
    assert meta["request"]["undamaged_body_sha256"] != meta["request"]["body_sha256"]
    assert "session 1 request 1 (step 1, record 1, create, damaged, halve-system-message): status 200" in done.stdout
    assert done.stdout.splitlines()[1] == (
        "sending up to 1 request(s): 1 session(s), each the first request damaged (halve-system-message) and nothing "
        "after it, with the API key, strict; at most 200 request(s) in all, repeats included")


def test_a_damaged_body_keeps_non_ascii_text_and_stays_valid_json(plain):
    body = json.loads(plain.recorded[0])
    body["messages"][0]["content"] = "Привет — 你好"
    damaged = json.loads(json.dumps(body))
    replaying.halve_system_message(damaged)
    sent = session.serialise(damaged)
    assert "Привет — 你好".encode() in sent and json.loads(sent)["messages"][0] == body["messages"][0]
    assert json.loads(sent)["messages"][1] != body["messages"][1]


def test_damaged_sessions_are_one_request_each(plain):
    done = plain.session(answers((say("Own one."),), (say("Own one."),)), "--damaged", "--attempts", "2")
    assert done.returncode == 0 and len(plain.server.requests) == 2
    assert [plain.session_json(n)["outcome"] for n in (1, 2)] == ["damaged request sent"] * 2
    assert plain.server.requests[0]["body"] != plain.server.requests[1]["body"]  # each session has its own ids


def test_a_rejected_damaged_request_is_a_result(plain):
    done = plain.session([BAD_REQUEST], "--damaged")
    assert done.returncode == 0 and plain.session_json()["outcome"] == "damaged request sent"


def test_damaged_is_refused_where_the_damage_does_not_apply(tmp_path, api):
    bare = Setup(tmp_path, api, records=[record | {"new": record["new"][:1]} for record in PLAIN], shaped=True)
    done = bare.session([], "--damaged")
    assert done.returncode == 2 and bare.server.requests == [] and not (bare.run / "replay_autonomous").exists()
    assert done.stderr == ("replay_autonomous: refused: --damaged does not apply to the first request of the session: "
                           "the request has no system-role message\n")


# ---- no recorded model output and no recorded id may leave ------------------------------

def built(setup, upto):
    """A session in process that followed the script up to place `upto` with answers of its own,
    and the body it builds there."""
    index, _ = load_index(setup.run)
    script = session.load_script(setup.run, index)
    own = session.Session(script)
    for n, place in enumerate(script["places"][:upto], start=1):
        body, tags, _ = own.build(place)
        message = {"id": f"msg_own{n}", "content": [say(f"Own {n}.")], "stop_reason": "end_turn"}
        own.record(n, place, body, tags, message, f"req_own{n}")
    return script, own, session.serialise(own.build(script["places"][upto])[0])


def test_the_check_passes_a_body_of_the_sessions_own(plain):
    script, own, raw = built(plain, 2)
    check = session.leak_check(raw, script["recorded"], own.answered)
    assert check["problems"] == [] and check["assistant_messages"] == 2
    assert check["own_answers_equal_to_a_recorded_answer"] == 0


@pytest.mark.parametrize("own_value, recorded_value, problem", [
    ("msg_own2", "msg_test2", "1 recorded message id(s) in the body"),
    ("req_own2", "req_test2", "1 recorded request id(s) in the body"),
    ("OWN-SESSION-ID", SESSION_ID, "1 recorded session id(s) in the body"),
    ("OWN-PROMPT-ID", "prompt-of-step-3", "1 recorded prompt id(s) in the body"),
    ('"text":"Own 2."', '"signature":"c2lnbmF0dXJl","text":"Own 2."', "1 recorded thinking signature(s) in the body"),
])
def test_a_planted_recorded_id_fails_the_check(plain, own_value, recorded_value, problem):
    script, own, raw = built(plain, 2)
    body = json.loads(raw)
    text = raw.decode().replace(ids_of(body)[0], "OWN-SESSION-ID").replace(ids_of(body)[1], "OWN-PROMPT-ID")
    assert own_value in text
    planted = text.replace(own_value, recorded_value, 1).encode()
    check = session.leak_check(planted, script["recorded"], own.answered)
    assert problem in check["problems"] and sum(check["recorded_ids_found"].values()) >= 1


def test_a_planted_recorded_tool_use_id_fails_the_check(loop):
    index, _ = load_index(loop.run)
    script = session.load_script(loop.run, index)
    check = session.leak_check(loop.recorded[1], script["recorded"], [])
    assert {"1 recorded tool use id(s) in the body", "1 recorded message id(s) in the body",
            "1 recorded request id(s) in the body"} <= set(check["problems"])


def test_a_planted_recorded_answer_fails_the_check(plain):
    script, own, raw = built(plain, 2)
    body = json.loads(raw)
    body["messages"][2]["content"] = [say("Recorded answer one.")]
    check = session.leak_check(session.serialise(body), script["recorded"], own.answered)
    assert check["problems"] == ["1 assistant message(s) that are not answers of this session"]
    assert check["assistant_messages_not_of_this_session"] == 1
    # any assistant message the session did not get is refused, recorded or not
    body["messages"][2]["content"] = [say("Made up.")]
    assert session.leak_check(session.serialise(body), script["recorded"], own.answered)["problems"]


def test_an_own_answer_that_says_what_the_recording_said_is_the_sessions_own(plain):
    done = plain.session(answers((say("Recorded answer one."),), (say("Own two."),), (say("Own three."),)))
    assert done.returncode == 0 and len(plain.server.requests) == 3
    assert plain.sent()[1]["messages"][2]["content"] == [say("Recorded answer one.")]
    check = plain.request_json(1, 2)[1]["check"]
    assert check["problems"] == [] and check["own_answers_equal_to_a_recorded_answer"] == 1


@pytest.mark.parametrize("plant, problem", [
    (lambda body, recorded: body["diagnostics"].update(recorded["diagnostics"]), "1 recorded message id(s) in the body"),
    (lambda body, recorded: body["messages"].__setitem__(2, recorded["messages"][2]),
     "1 assistant message(s) that are not answers of this session"),
])
@pytest.mark.parametrize("force", [(), ("--force",)])
def test_a_body_that_fails_the_check_is_stored_and_not_sent(plain, monkeypatch, capsys, plant, problem, force):
    """With --force too: the check before sending is not the verify gate."""
    if force:
        (plain.run / "verify.json").unlink()
    build = session.Session.build

    def leaky(self, place):
        body, tags, sources = build(self, place)
        if place["record"] == 2:
            plant(body, place["request"])
        return body, tags, sources

    monkeypatch.setattr(session.Session, "build", leaky)
    plain.server.reply, plain.server.replies = None, answers((say("Own one."),), (say("Own two."),))
    code = replay_autonomous.main([str(plain.run), "--key-file", str(plain.key_file), "--base-url", plain.base,
                                   "--attempts", "2", *force])
    assert code == 3 and len(plain.server.requests) == 1  # the leaking body never left; no second session
    out = capsys.readouterr().out
    assert f"session 1 request 2 (step 2, record 2, create): NOT SENT, the body failed the check against the " \
           f"recording: {problem}" in out
    folder, meta = plain.request_json(1, 2)
    assert meta["sent"] is False and meta["sent_at"] is None and meta["response"] is None
    assert meta["check"]["problems"] == [problem] and (folder / "request.body").is_file()
    summary = plain.session_json()
    assert summary["outcome"] == "not sent" and outcomes(plain) == ["follows", "stopped", "not reached"]
    assert summary["requests"][1]["outcome"] == "not sent"


def test_a_request_that_cannot_be_built_is_not_sent(plain, monkeypatch, capsys):
    def no_request_id(self, n, place, body, tags, message, request_id, record=session.Session.record):
        record(self, n, place, body, tags, message, None)

    monkeypatch.setattr(session.Session, "record", no_request_id)
    plain.server.reply, plain.server.replies = None, answers((say("Own one."),))
    code = replay_autonomous.main([str(plain.run), "--key-file", str(plain.key_file), "--base-url", plain.base])
    assert code == 3 and len(plain.server.requests) == 1
    assert "the request for record 2 could not be built: record 2 names a previous request, the session has no " \
           "request-id header of a previous response" in capsys.readouterr().out
    assert plain.session_json()["outcome"] == "not sent"


# ---- --list: what would be sent; sends nothing --------------------------------------------

LISTED = "record step chain position kind class body_bytes model auth_kind"


def test_list_says_what_a_session_would_send_and_sends_nothing(loop):
    loop.session(answers(*FOLLOWING))
    loop.server.requests.clear()
    stored = sorted(str(path) for path in loop.run.rglob("*"))
    loop.key_file.unlink()   # the listing needs no key
    done = loop.listing("replay_autonomous", "--attempts", "2")
    assert done.returncode == 0 and loop.server.requests == []
    assert sorted(str(path) for path in loop.run.rglob("*")) == stored
    lines = done.stdout.splitlines()
    assert lines[0] == ("run synthetic: 6 inference record(s); recording auth kind api_key; model asked not "
                        "recorded; extract format 4")
    assert lines[1].startswith("verify: passed on this extract (index sha256 ") and lines[2] == LISTED
    sizes = [len(body) for body in loop.recorded]
    kinds = ["create", "continue", "create", "continue", "continue", "create"]
    assert lines[3:9] == [f"     {n} {step} c1 {n} {kind} main {size} claude-test api_key"
                          for n, (step, kind, size) in enumerate(zip((1, 1, 2, 2, 2, 3), kinds, sizes), start=1)]
    assert lines[9:] == [
        "1 session(s) stored",
        "would send up to 12 request(s): 2 session(s), each up to 6 request(s) over 3 step(s), with the API key, "
        "strict", "nothing sent"]
    quiet(done)


def test_list_of_a_damaged_session(plain):
    done = plain.listing("replay_autonomous", "--damaged")
    assert done.stdout.splitlines()[2:] == [
        LISTED, f"     1 1 c1 1 create main {len(plain.recorded[0])} claude-test api_key", "0 session(s) stored",
        "would send up to 1 request(s): 1 session(s), each the first request damaged (halve-system-message) and "
        "nothing after it, with the API key, strict", "nothing sent"]
    assert plain.server.requests == [] and not (plain.run / "replay_autonomous").exists()


def test_list_of_a_subscription_recording_names_the_adaptation(oauth_loop):
    done = oauth_loop.listing("replay_autonomous")
    assert done.returncode == 0 and done.stdout.splitlines()[2] == ADAPTED
    assert done.stdout.splitlines()[-2].endswith("with the API key, adapted (oauth-to-key)")
    assert oauth_loop.server.requests == [] and not (oauth_loop.run / "replay_autonomous").exists()


def test_list_is_refused_where_sending_is(plain):
    (plain.run / "verify.json").unlink()
    done = plain.listing("replay_autonomous")
    assert done.returncode == 2 and done.stdout == ""
    assert done.stderr == ("cannot replay: verify has not been run on this recording. Run replay_autonomous --force "
                           "to send anyway.\n")
    done = plain.listing("replay_autonomous", "--force")
    assert done.returncode == 0 and done.stdout.splitlines()[1] == (
        "forced: verify has not been run on this recording; what is sent is stored as forced and is no evidence")
    refused = plain.listing("replay_autonomous", "--force", "--attempts", "67")
    assert refused.returncode == 2
    assert "up to 201 request(s) needed (3 per session x 67 session(s)), --max-requests allows 200" in refused.stderr


def test_sessions_are_numbered_after_those_an_earlier_version_stored(plain):
    texts = [(say(f"Own {n}."),) for n in (1, 2, 3)]
    assert plain.session(answers(*texts)).returncode == 0
    (plain.run / "replay_autonomous").rename(plain.run / "session")   # where sessions went before 2026-12-04
    done = plain.session(answers(*texts))
    assert done.returncode == 0 and done.stdout.splitlines()[0] == f"created dir {plain.run / 'replay_autonomous'}"
    assert sorted(str(p.relative_to(plain.run)) for p in plain.run.glob("*/*/session.json")) == [
        "replay_autonomous/02/session.json", "session/01/session.json"]
    assert plain.session_json(2)["session"] == 2
    assert "2 session(s) stored" in plain.listing("replay_autonomous").stdout
