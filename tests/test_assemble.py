import json

import pytest

import rundata
from synthetic import USAGE_FINAL, USAGE_START, good_events


def pairs(events):
    """(name, data dict) -> (name, data string), as parse_sse returns them."""
    return [(name, json.dumps(data)) for name, data in events]


def start(index, block):
    return ("content_block_start", {"type": "content_block_start", "index": index, "content_block": block})


def delta(index, **fields):
    return ("content_block_delta", {"type": "content_block_delta", "index": index, "delta": fields})


def stop(index):
    return ("content_block_stop", {"type": "content_block_stop", "index": index})


HEAD = good_events()[0]
TAIL = good_events()[-2:]


def test_text_with_ping():
    message = rundata.assemble(pairs(good_events()))
    assert message["id"] == "msg_test1" and message["model"] == "claude-test" and message["role"] == "assistant"
    assert message["content"] == [{"type": "text", "text": "Hello"}]
    assert rundata.message_text(message) == "Hello"
    assert message["stop_reason"] == "end_turn" and message["complete"] is True and message["error"] is None
    assert message["usage_message_start"] == USAGE_START and message["usage"] == USAGE_FINAL


def test_tool_use_input_split_over_deltas_and_empty_input():
    events = [
        HEAD,
        start(0, {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {}}),
        delta(0, type="input_json_delta", partial_json=""),
        delta(0, type="input_json_delta", partial_json='{"file_pa'),
        delta(0, type="input_json_delta", partial_json='th": "/tmp/x", "limit"'),
        delta(0, type="input_json_delta", partial_json=": 5}"),
        stop(0),
        start(1, {"type": "tool_use", "id": "toolu_2", "name": "ListAgents", "input": {}}),
        stop(1),
        *TAIL,
    ]
    message = rundata.assemble(pairs(events))
    assert message["content"] == [
        {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {"file_path": "/tmp/x", "limit": 5}},
        {"type": "tool_use", "id": "toolu_2", "name": "ListAgents", "input": {}},
    ]
    assert message["complete"] is True


def test_thinking_with_signature_then_text():
    events = [
        HEAD,
        start(0, {"type": "thinking", "thinking": "", "signature": ""}),
        delta(0, type="thinking_delta", thinking="Let me "),
        delta(0, type="thinking_delta", thinking="think."),
        delta(0, type="signature_delta", signature="c2lnbmF0dXJl"),
        stop(0),
        start(1, {"type": "redacted_thinking", "data": "b3BhcXVl"}),
        stop(1),
        start(2, {"type": "text", "text": ""}),
        ("ping", {"type": "ping"}),
        delta(2, type="text_delta", text="Done."),
        stop(2),
        *TAIL,
    ]
    message = rundata.assemble(pairs(events))
    assert message["content"] == [
        {"type": "thinking", "thinking": "Let me think.", "signature": "c2lnbmF0dXJl"},
        {"type": "redacted_thinking", "data": "b3BhcXVl"},
        {"type": "text", "text": "Done."},
    ]
    assert rundata.message_text(message) == "Done."


def test_error_event_mid_stream_and_truncated_stream():
    broken = good_events()[:4] + [("error", {"type": "error", "error": {"type": "overloaded_error", "message": "x"}})]
    message = rundata.assemble(pairs(broken))
    assert message["error"] == "overloaded_error" and message["complete"] is False
    assert message["content"] == [{"type": "text", "text": "Hel"}]

    for cut in (1, 4, len(good_events()) - 1):
        message = rundata.assemble(pairs(good_events()[:cut]))
        assert message["complete"] is False and message["error"] is None
    assert rundata.assemble([])["complete"] is False


@pytest.mark.parametrize("events, complaint", [
    ([HEAD, ("surprise", {"type": "surprise"})], "unknown SSE event type 'surprise'"),
    ([HEAD, start(0, {"type": "hologram"})], "unknown content block type 'hologram'"),
    ([HEAD, start(0, {"type": "text", "text": ""}), delta(0, type="citations_delta", citation={})],
     "unknown delta type 'citations_delta'"),
    ([HEAD, start(0, {"type": "text", "text": ""}), delta(0, type="input_json_delta", partial_json="{}")],
     "delta type 'input_json_delta' in a 'text' block"),
    ([HEAD, start(1, {"type": "text", "text": ""})], "content block index 1 out of order"),
    ([HEAD, delta(0, type="text_delta", text="x")], "delta for content block 0 that is not open"),
    ([start(0, {"type": "text", "text": ""})], "'content_block_start' before message_start"),
    ([HEAD, HEAD], "second message_start"),
    ([HEAD, start(0, {"type": "text", "text": ""}), TAIL[1]], "message_stop while a content block is open"),
    ([*good_events(), start(0, {"type": "text", "text": ""})], "after message_stop"),
    ([HEAD, ("ping", {"type": "message_stop"})], "carries data type 'message_stop'"),
    ([HEAD, start(0, {"type": "tool_use", "id": "t", "name": "n", "input": {}}),
      delta(0, type="input_json_delta", partial_json='{"a": '), stop(0)], "tool_use input is not valid JSON"),
])
def test_unknown_or_misplaced_things_are_errors(events, complaint):
    with pytest.raises(rundata.StreamError, match=complaint.replace("(", r"\(")):
        rundata.assemble(pairs(events))


def test_non_json_event_data_is_an_error():
    with pytest.raises(rundata.StreamError, match="non-JSON data"):
        rundata.assemble([("message_start", "{not json")])


def test_request_side_roles_and_block_types():
    ok = {"messages": [
        {"role": "user", "content": "plain string"},
        {"role": "assistant", "content": [{"type": "thinking"}, {"type": "text"}, {"type": "tool_use"}]},
        {"role": "user", "content": [{"type": "tool_result"}]},
        {"role": "system", "content": [{"type": "text"}, {"type": "tool_addition"}]},
    ]}
    rundata.check_request_types(ok)
    with pytest.raises(rundata.StreamError, match="unknown request role 'developer'"):
        rundata.check_request_types({"messages": [{"role": "developer", "content": "x"}]})
    with pytest.raises(rundata.StreamError, match="unknown request content block type 'hologram'"):
        rundata.check_request_types({"messages": [{"role": "user", "content": [{"type": "hologram"}]}]})
