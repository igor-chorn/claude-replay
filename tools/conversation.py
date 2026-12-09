"""How Claude Code puts a conversation together from the requests and responses before it.

Rules R1, R2 and R7 of docs/PLAN.md as code, shared by the sides that need them: tools/verify
checks a recorded create request against the conversation rebuilt from the log,
tools/replay_autonomous builds its own create requests the same way from its own requests and
responses, and tools/show makes the check of tools/verify for the one packet it shows. Nothing
here reads the dump or imports mitmproxy.
"""

import re

from streams import content_sha256

MISSING = object()
BILLING_HEADER = "x-anthropic-billing-header"
R2_BLOCK_KEYS = {"type", "text", "cache_control"}


def parse_billing(text) -> dict | None:
    """Fields of the billing-header line 'x-anthropic-billing-header: name=value; ...', or None."""
    if not isinstance(text, str):
        return None
    head, colon, rest = text.partition(":")
    if not colon or head.strip() != BILLING_HEADER:
        return None
    fields = {}
    for part in rest.split(";"):
        if not part.strip():
            continue
        name, equals, value = part.strip().partition("=")
        if not equals or not name or name in fields:
            return None
        fields[name] = value
    return fields


def r1_applies(before, after) -> bool:
    """R1: `before` is a tool_result block that was sent with a cache_control key, `after` the same
    block as a later create request holds it in its history: without that key, otherwise equal."""
    return (isinstance(before, dict) and isinstance(after, dict) and before.get("type") == "tool_result"
            and "cache_control" in before and "cache_control" not in after
            and {key: value for key, value in before.items() if key != "cache_control"} == after)


def r2_problem(before, after) -> str | None:
    """None if R2 makes the two spellings of a message content equal, else what breaks the rule."""
    blocks, text = (before, after) if isinstance(before, list) else (after, before)
    if not isinstance(blocks, list) or not isinstance(text, str):
        return "not an array on one side and a string on the other"
    if len(blocks) != 1 or not isinstance(blocks[0], dict) or blocks[0].get("type") != "text":
        return "the array does not hold exactly one text block"
    extra = sorted(set(blocks[0]) - R2_BLOCK_KEYS)
    if extra:
        return f"the block has a key besides type, text, cache_control: {', '.join(extra)}"
    if blocks[0].get("text") != text:
        return "the string differs from the text of the block"
    return None


def rebuild_conversation(since: list[dict]) -> tuple[list[dict], list[tuple[int, int | None]]]:
    """R7: the conversation that the next create request must start with.

    `since` holds the last create request and every continue request after it, each with its
    request and the message assembled from its response. The conversation is the create request's
    messages, then for each continue request the assistant message assembled from the response
    before it followed by that request's messages, then the assistant message assembled from the
    last response. Returns the messages and, for each, where it came from: (index in `since`,
    index in that request's messages), or (index in `since`, None) for an assembled response.
    """
    messages, sources = [], []
    for k, record in enumerate(since):
        own = record["request"].get("messages") or []
        messages += [*own, {"role": "assistant", "content": record["message"]["content"]}]
        sources += [(k, j) for j in range(len(own))] + [(k, None)]
    return messages, sources


def request_edges(request: dict):
    data_flow = request.get("data_flow")
    return data_flow.get("edges", MISSING) if isinstance(data_flow, dict) else MISSING


def rebuild_edges(since: list[dict]):
    """R7 for data_flow.edges: the list of the last create request followed by the edges of the
    continue requests since; MISSING if one of them has no such list."""
    edges = []
    for record in since:
        found = request_edges(record["request"])
        if not isinstance(found, list):
            return MISSING
        edges = edges + found
    return edges


# New content after the expected prefix may be user input (prompts, tool
# results) and injected system-role messages. An assistant message there was
# produced by a response that is not in the chain.
NEW_CONTENT_ROLES = {"user", "system"}
R1_PATH = re.compile(r"messages\[(\d+)\]\.content\[(\d+)\]\.cache_control")
R2_PATH = re.compile(r"messages\[(\d+)\]\.content")


def describe_value(value) -> dict | None:
    if value is MISSING:
        return None
    return {"json_type": {dict: "object", list: "array", str: "string", bool: "boolean", type(None): "null"}
            .get(type(value), "number"),
            "length": len(value) if isinstance(value, (str, list, dict)) else None,
            "sha256": content_sha256(value)}


def diff_json(before, after, path: str, block_type=None) -> list[dict]:
    """Structural differences between two parsed JSON values; never the values themselves."""
    if isinstance(before, dict) and isinstance(before.get("type"), str):
        block_type = before["type"]
    elif isinstance(after, dict) and isinstance(after.get("type"), str):
        block_type = after["type"]
    if before is MISSING or after is MISSING:
        return [{"path": path, "kind": "added" if before is MISSING else "removed", "block_type": block_type,
                 "before": describe_value(before), "after": describe_value(after)}]
    if type(before) is type(after) and before == after:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for key in [*before, *(k for k in after if k not in before)]:
            out += diff_json(before.get(key, MISSING), after.get(key, MISSING), f"{path}.{key}", block_type)
        return out
    if isinstance(before, list) and isinstance(after, list):
        out = []
        for i in range(max(len(before), len(after))):
            out += diff_json(before[i] if i < len(before) else MISSING, after[i] if i < len(after) else MISSING,
                             f"{path}[{i}]", block_type)
        return out
    entry = {"path": path, "kind": "changed", "block_type": block_type,
             "before": describe_value(before), "after": describe_value(after)}
    if isinstance(before, str) and isinstance(after, str):
        entry["first_difference"] = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b),
                                         min(len(before), len(after)))
    return [entry]


def compare_history(since: list[dict], actual: list) -> dict:
    """R7 for the messages of a create request: `actual` against the conversation rebuilt from
    `since` (see rebuild_conversation).

    "expected" is the rebuilt conversation, which `actual` must start with; what follows it is new
    content. "differences" lists where `actual` is not that, each with the role of its message and
    with "rule": R1 or R2 when one of them covers it, else None (and "violates" when it breaks R2).
    A message after the prefix that is neither a user nor a system message is a difference too: no
    response of the log produced it. "stops_at" is the first message with a difference that no rule
    covers, or None when the request starts as the log predicts.
    """
    expected, sources = rebuild_conversation(since)
    from_request = [j is not None for _, j in sources]
    differences = diff_json(expected, actual[:len(expected)], "messages")
    for offset, message in enumerate(actual[len(expected):]):
        if not isinstance(message, dict) or message.get("role") not in NEW_CONTENT_ROLES:
            # an assistant message nobody answered in this log: a response is missing between the two records
            differences.append({"path": f"messages[{len(expected) + offset}]", "kind": "added",
                                "block_type": None, "before": None, "after": describe_value(message),
                                "unaccounted": True})
    combined = expected + actual[len(expected):]
    for difference in differences:
        at = int(re.match(r"messages\[(\d+)\]", difference["path"])[1])
        message = combined[at] if at < len(combined) else None
        difference["message_role"] = message.get("role") if isinstance(message, dict) else None
        difference["rule"] = None
        r1 = R1_PATH.fullmatch(difference["path"])
        if r1 and difference["kind"] == "removed" and at < len(expected) and from_request[at] \
                and r1_applies(expected[at]["content"][int(r1[2])], actual[at]["content"][int(r1[2])]):
            difference["rule"] = "R1"
            continue
        # R2 speaks of messages that a request carried, not of an assistant message assembled from a response
        r2 = R2_PATH.fullmatch(difference["path"])
        if r2 and at < len(expected) and from_request[at] \
                and {difference["before"]["json_type"], difference["after"]["json_type"]} == {"array", "string"}:
            problem = r2_problem(expected[at].get("content"), actual[at].get("content"))
            if problem is None:
                difference["rule"] = "R2"
            else:
                difference |= {"violates": "R2", "note": problem}
    stops = [int(re.match(r"messages\[(\d+)\]", d["path"])[1]) for d in differences if d["rule"] is None]
    return {"expected": expected, "sources": sources, "differences": differences,
            "stops_at": min(stops) if stops else None}
