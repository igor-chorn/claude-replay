"""Inference responses without mitmproxy: hashes, SSE parsing, strict gzip, message assembly.

Used by tools/rundata.py for recorded responses and by the replay tools and
tools/compare_replay for replayed ones; those two must not depend on mitmproxy.
"""

import hashlib
import json
import zlib

KNOWN_SSE_EVENTS = {
    "message_start", "content_block_start", "content_block_delta", "content_block_stop",
    "message_delta", "message_stop", "ping", "error",
}
KNOWN_BLOCK_TYPES = {"text", "thinking", "redacted_thinking", "tool_use"}
KNOWN_DELTA_TYPES = {"text_delta", "thinking_delta", "signature_delta", "input_json_delta"}
# Rate limit and overload: the API did not look at the request, so the answer says nothing about it.
SAYS_NOTHING = {429, 529}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def content_sha256(value) -> str:
    """sha256 of a parsed JSON value, the same for every spelling of the same value."""
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


def parse_sse(data: bytes) -> list[tuple[str, str]]:
    """Return (event, data) pairs; raises ValueError on non-UTF-8 input."""
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    events = []
    for block in text.split("\n\n"):
        name, payload, seen = "message", [], False
        for line in block.split("\n"):
            if not line or line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            value = value.removeprefix(" ")
            if field == "event":
                name, seen = value, True
            elif field == "data":
                payload.append(value)
                seen = True
        if seen:
            events.append((name, "\n".join(payload)))
    return events


def gunzip(body: bytes) -> bytes:
    """Strict: a truncated stream or trailing data is an error, not partial output."""
    try:
        unpacker = zlib.decompressobj(wbits=31)
        out = unpacker.decompress(body)
    except zlib.error as e:
        raise ValueError(str(e)) from None
    if not unpacker.eof or unpacker.unused_data:
        raise ValueError("gzip stream is truncated or has trailing data")
    return out


def decode_body(body: bytes, content_encoding: str) -> bytes:
    if content_encoding == "gzip":
        return gunzip(body)
    raise ValueError("unknown content encoding")


class StreamError(Exception):
    """The stream holds something the assembler does not know or cannot place."""


def assemble(events: list[tuple[str, str]]) -> dict:
    """Assistant message from the (event, data) pairs of one SSE stream.

    Unknown event, block or delta types raise StreamError with the type name.
    A stream without message_stop, or with an error event, is returned with
    complete = False (and error set), not raised: it is a fact about the
    recording, not about our parser.
    """
    message = {"id": None, "model": None, "role": None, "content": [], "stop_reason": None,
               "stop_sequence": None, "usage": {}, "usage_message_start": {}, "complete": False, "error": None}
    partial_json: dict[int, str] = {}
    open_blocks: set[int] = set()
    started = False
    for name, payload in events:
        if name not in KNOWN_SSE_EVENTS:
            raise StreamError(f"unknown SSE event type {name!r}")
        try:
            data = json.loads(payload)
        except ValueError:
            raise StreamError(f"SSE event {name!r} has non-JSON data") from None
        if data.get("type") != name:
            raise StreamError(f"SSE event {name!r} carries data type {data.get('type')!r}")
        if name == "ping":
            continue
        if name == "error":
            message["error"] = (data.get("error") or {}).get("type") or "unknown"
            continue
        if message["complete"]:
            raise StreamError(f"SSE event {name!r} after message_stop")
        if name == "message_start":
            if started:
                raise StreamError("second message_start in one stream")
            started = True
            start = data.get("message") or {}
            for key in ("id", "model", "role", "stop_reason", "stop_sequence"):
                message[key] = start.get(key)
            if start.get("content"):
                raise StreamError("message_start already carries content blocks")
            message["usage_message_start"] = dict(start.get("usage") or {})
            message["usage"] = dict(start.get("usage") or {})
            continue
        if not started:
            raise StreamError(f"SSE event {name!r} before message_start")
        if name == "content_block_start":
            block = dict(data.get("content_block") or {})
            if block.get("type") not in KNOWN_BLOCK_TYPES:
                raise StreamError(f"unknown content block type {block.get('type')!r}")
            if data.get("index") != len(message["content"]):
                raise StreamError(f"content block index {data.get('index')!r} out of order")
            message["content"].append(block)
            open_blocks.add(data["index"])
        elif name == "content_block_delta":
            delta = data.get("delta") or {}
            kind, index = delta.get("type"), data.get("index")
            if kind not in KNOWN_DELTA_TYPES:
                raise StreamError(f"unknown delta type {kind!r}")
            if index not in open_blocks:
                raise StreamError(f"delta for content block {index!r} that is not open")
            block = message["content"][index]
            expected = {"text_delta": "text", "input_json_delta": "tool_use",
                        "thinking_delta": "thinking", "signature_delta": "thinking"}[kind]
            if block["type"] != expected:
                raise StreamError(f"delta type {kind!r} in a {block['type']!r} block")
            if kind == "text_delta":
                block["text"] = block.get("text", "") + delta.get("text", "")
            elif kind == "thinking_delta":
                block["thinking"] = block.get("thinking", "") + delta.get("thinking", "")
            elif kind == "signature_delta":
                block["signature"] = block.get("signature", "") + delta.get("signature", "")
            else:
                partial_json[index] = partial_json.get(index, "") + delta.get("partial_json", "")
        elif name == "content_block_stop":
            index = data.get("index")
            if index not in open_blocks:
                raise StreamError(f"content_block_stop for block {index!r} that is not open")
            open_blocks.discard(index)
            if partial_json.get(index):
                try:
                    message["content"][index]["input"] = json.loads(partial_json[index])
                except ValueError:
                    raise StreamError("tool_use input is not valid JSON once assembled") from None
        elif name == "message_delta":
            for key, value in (data.get("delta") or {}).items():
                message[key] = value
            message["usage"].update(data.get("usage") or {})
        elif name == "message_stop":
            if open_blocks:
                raise StreamError("message_stop while a content block is open")
            message["complete"] = True
    return message


def message_text(message: dict) -> str:
    return "".join(block.get("text", "") for block in message["content"] if block.get("type") == "text")


def analyse_response(status: int, content_type: str, content_encoding: str, raw: bytes, decode=decode_body) -> dict:
    """An inference response body, recorded or replayed: decoded, parsed and assembled as far as it goes.

    "response_errors" lists what is wrong with it; the first problem ends the analysis.
    """
    out = {"raw": raw, "encoding": content_encoding, "decoded": None, "is_stream": False, "events": None,
           "message": None, "response_errors": []}
    errors = out["response_errors"]
    if not raw:
        errors.append("response body is missing")
        return out
    try:
        out["decoded"] = decode(raw, content_encoding) if content_encoding else raw
    except ValueError as e:
        errors.append(f"response body does not decompress ({content_encoding}): {e}")
        return out
    out["is_stream"] = content_type.startswith("text/event-stream")
    if not out["is_stream"]:
        errors.append(f"response is not an event stream (status {status})")
        return out
    try:
        out["events"] = parse_sse(out["decoded"])
    except ValueError:
        errors.append("response stream is not UTF-8")
        return out
    try:
        out["message"] = assemble(out["events"])
    except StreamError as e:
        errors.append(str(e))
        return out
    if out["message"]["error"]:
        errors.append(f"stream carries an error event of type {out['message']['error']!r}")
    if not out["message"]["complete"]:
        errors.append("stream is incomplete: no message_stop")
    return out


def api_error(body: bytes) -> tuple[str, str] | None:
    """(type, message) of an API error object, or None if the body is not one."""
    try:
        error = json.loads(body).get("error")
        return str(error["type"]), str(error["message"])
    except (ValueError, AttributeError, KeyError, TypeError):
        return None
