"""How Claude Code puts a conversation together from the requests and responses before it.

Rules R1, R2 and R7 of docs/PLAN.md as code, shared by the two sides that need them: tools/verify
checks a recorded create request against the conversation rebuilt from the log, and
tools/replay --autonomous builds its own create requests the same way from its own requests and
responses. Nothing here reads the dump or imports mitmproxy.
"""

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
