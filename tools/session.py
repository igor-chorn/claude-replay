"""A run as a script, and the conversation of an autonomous replay (docs/PLAN.md, "Replay rules").

An autonomous replay is a session of its own. It sends nothing that the model or the server
produced in the recorded session: its history is made of its own answers and its ids are its
own. From the recording it takes what the client supplied and, as the one exception, the content
of tool results. This module holds what tools/replay_autonomous and tools/compare_replay share:

    load_script     the main chain of a verified extract as a script: one place per record
    Session.build   the request to send at a place, from the session's own requests and responses
    leak_check      nothing recorded that the model or the server made is in a body
    decide, after   the replay's answer against the recorded one, and what the script says next
    step_outcomes   follows / ended early / diverged / not reached / stopped, per step
    carried         what a recorded request that tools/replay_verbatim sends as it is holds of
                    recorded material

It reads the JSON side of a run only and never imports mitmproxy.
"""

import copy
import json
import re
import uuid
from pathlib import Path

from conversation import parse_billing, r1_applies, r2_problem, rebuild_conversation, rebuild_edges
from extracted import ExtractError, main_chains, read_extract_file
from streams import content_sha256

RECORDED = "recorded request"
OWN_ANSWER = "the replay's own response"
OWN_MESSAGE_ID = "message id of the replay's previous response"
ID_KINDS = ("message_ids", "request_ids", "tool_use_ids", "thinking_signatures", "session_ids", "prompt_ids")
SERVER_MADE_IDS = ("message_ids", "request_ids", "tool_use_ids")
# what a step of a session can come to; the first three say what the model decided
DECIDED = ("follows", "ended early", "diverged")
OUTCOMES = (*DECIDED, "not reached", "stopped")


class ScriptError(Exception):
    """The extract cannot be replayed as a session, and why."""


class BuildError(Exception):
    """A request of the session cannot be put together: a part has no source."""


def serialise(body: dict) -> bytes:
    """The bytes of a body, spelled as Claude Code spells one."""
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


def tool_calls(message: dict) -> list[dict]:
    return [block for block in message["content"] if block.get("type") == "tool_use"]


def same_message(before, after) -> bool:
    """A message as an earlier request sent it against the same message in the history of a later
    create request: equal, or equal apart from the two spellings of a content that R2 allows, or
    apart from the cache_control key that R1 lets a tool_result block lose on the way."""
    if before == after:
        return True
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False
    rest_before, rest_after = ({k: v for k, v in m.items() if k != "content"} for m in (before, after))
    if rest_before != rest_after:
        return False
    sent, held = before.get("content"), after.get("content")
    if r2_problem(sent, held) is None:
        return True
    return (isinstance(sent, list) and isinstance(held, list) and len(sent) == len(held)
            and all(a == b or r1_applies(a, b) for a, b in zip(sent, held)))


# ---- the script: the recorded main chain, one place per record -----------------

def _system0(request: dict):
    system = request.get("system")
    return system[0].get("text") if isinstance(system, list) and system and isinstance(system[0], dict) else None


def recorded_material(run_dir: Path, index: dict) -> dict:
    """What the model and the server made in the recorded session, over every inference record of
    the run: the ids, and the sha256 of every answer. None of it may be in a replayed body."""
    found = {kind: set() for kind in ID_KINDS} | {"answers": set()}

    def answer(content):
        found["answers"].add(content_sha256(content))
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                found["tool_use_ids"].add(block.get("id"))
            if isinstance(block, dict) and block.get("signature"):
                found["thinking_signatures"].add(block["signature"])

    for entry in index["inference"]:
        found["message_ids"].add(entry["message_id"])
        found["session_ids"].add(entry["chain_key"]["session_id"])
        try:
            request = json.loads(read_extract_file(run_dir, entry, "request", "request_sha256"))
            if entry["files"].get("message"):
                answer(json.loads(read_extract_file(run_dir, entry, "message", "message_sha256"))["content"])
        except (ExtractError, ValueError) as e:
            raise ScriptError(f"record {entry['record']}: {e}") from None
        billing = parse_billing(_system0(request)) or {}
        found["prompt_ids"].add(billing.get("cc_prompt_id"))
        found["request_ids"].add(billing.get("cc_prev_req"))
        for message in request.get("messages") or []:
            if isinstance(message, dict) and message.get("role") == "assistant":
                answer(message.get("content"))
    return {kind: {value for value in values if isinstance(value, str) and value} for kind, values in found.items()}


def load_script(run_dir: Path, index: dict) -> dict:
    """The main chain as a script. Each place holds the recorded request, the recorded answer, how
    many of its messages are history (the rest is the new content the client added there), and a
    tag for each message that names it across requests: ("new", record, index) for content the
    client added in that record, ("answer", record) for the answer to it."""
    chains = main_chains(index)
    if len(chains) != 1:
        raise ScriptError(f"an autonomous replay needs exactly one main chain, the run has {len(chains)}")
    entries = {entry["record"]: entry for entry in index["inference"]}
    places, since = [], []
    for number in chains[0]["records"]:
        entry = entries[number]
        if entry["kind"] not in ("create", "continue"):
            raise ScriptError(f"record {number}: the extract does not say whether it is a create or a continue request")
        if not entry["complete"]:
            raise ScriptError(f"record {number} has no complete response in the recording")
        if entry["step"] is None:
            raise ScriptError(f"record {number} belongs to no step")
        try:
            raw = read_extract_file(run_dir, entry, "request", "request_sha256")
            request = json.loads(raw)
            message = json.loads(read_extract_file(run_dir, entry, "message", "message_sha256"))
        except (ExtractError, ValueError) as e:
            raise ScriptError(f"record {number}: {e}") from None
        billing = parse_billing(_system0(request)) if isinstance(request, dict) else None
        if billing is None or "cc_prompt_id" not in billing:
            raise ScriptError(f"record {number}: system[0].text is not a billing-header line with cc_prompt_id")
        messages = request.get("messages")
        if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
            raise ScriptError(f"record {number}: the request has no list of messages")
        place = {"record": number, "step": entry["step"], "kind": entry["kind"], "entry": entry, "request": request,
                 "raw": raw, "message": message, "prompt_id": billing["cc_prompt_id"], "history": 0}
        tags = []
        if entry["kind"] == "create":
            history, sources = rebuild_conversation(since) if since else ([], [])
            for i, expected in enumerate(history):
                if i >= len(messages) or not same_message(expected, messages[i]):
                    raise ScriptError(f"record {number}: messages[{i}] is not what rule R7 rebuilds from the "
                                      f"records before it")
            tags = [since[k]["tags"][j] if j is not None else ("answer", since[k]["record"]) for k, j in sources]
            place["history"] = len(history)
            since = [place]
        elif not since:
            raise ScriptError(f"record {number} is a continue request with no create request before it")
        else:
            since.append(place)
        place["tags"] = tags + [("new", number, j) for j in range(len(messages) - len(tags))]
        places.append(place)
    if not places:
        raise ScriptError("the main chain has no record")
    in_order = [place["step"] for place in places]
    if in_order != sorted(in_order):
        raise ScriptError("the records of the main chain are not in the order of their steps")
    return {"places": places, "steps": list(dict.fromkeys(in_order)), "recorded": recorded_material(run_dir, index)}


def step_places(script: dict, step: int) -> list[dict]:
    return [place for place in script["places"] if place["step"] == step]


# ---- the replay's answer against the recorded one --------------------------------

def decide(recorded: dict, replayed: dict) -> dict:
    """The decision of a replayed response against the recorded response at the same place.

    same tools: the recording called tools and the replay calls the same ones, by name, number and
    order (the input may differ). text: both answer without a tool call. text for tools: the
    recording called tools, the replay does not. The rest is a call the recording has no result
    for: other tools, other number of tools, tools for text.
    """
    want = [(block.get("name"), block.get("input")) for block in tool_calls(recorded)]
    got = [(block.get("name"), block.get("input")) for block in tool_calls(replayed)]
    names_want, names_got = [name for name, _ in want], [name for name, _ in got]
    if not names_got:
        kind = "text for tools" if names_want else "text"
    elif not names_want:
        kind = "tools for text"
    elif names_got == names_want:
        kind = "same tools"
    else:
        kind = "other tools" if len(names_got) == len(names_want) else "other number of tools"
    return {"decision": kind, "recorded_tools": names_want, "replay_tools": names_got,
            "identical_inputs": sum(a == b for a, b in zip(want, got)) if kind == "same tools" else 0,
            "recorded_stop_reason": recorded.get("stop_reason"), "replay_stop_reason": replayed.get("stop_reason")}


def after(decision: str, last_of_step: bool) -> str:
    """What the script says after a response: "continue" with the next record of the step (the
    recorded tool results go out), or the outcome that ends the step."""
    if decision == "same tools":
        return "follows" if last_of_step else "continue"
    return {"text": "follows", "text for tools": "ended early"}.get(decision, "diverged")


def step_outcomes(script: dict, answers: list[tuple[int, dict | None]]) -> dict[int, dict]:
    """The outcome of every step of a session, from its answered requests in order: (record number
    of the place, assembled message or None for a request without a complete answer)."""
    out = {step: {"step": step, "outcome": "not reached", "decisions": []} for step in script["steps"]}
    places = {place["record"]: place for place in script["places"]}
    for number, message in answers:
        place = places[number]
        step = out[place["step"]]
        if message is None:
            step["outcome"] = "stopped"
            break
        made = decide(place["message"], message)
        step["decisions"].append({"record": number} | made)
        step["outcome"] = after(made["decision"], place is step_places(script, place["step"])[-1])
        if step["outcome"] == "diverged":
            break
    for step in out.values():
        if step["outcome"] == "continue":
            step["outcome"] = "stopped"
    return out


# ---- the session's own requests ---------------------------------------------------

def _set_billing_field(text: str, name: str, value: str) -> str:
    pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(name)}=[^;]*;")
    if len(pattern.findall(text)) != 1:
        raise BuildError(f"the billing line does not have exactly one field {name}")
    return pattern.sub(lambda _: f"{name}={value};", text)


class Session:
    """One autonomous session: the ids it made, and the requests it sent with the answers it got."""

    def __init__(self, script: dict):
        self.script = script
        self.session_id = str(uuid.uuid4())
        self.prompt_ids: dict[str, str] = {}  # recorded prompt id -> the one made for this session
        self.tool_ids: dict[str, str] = {}    # recorded tool_use id -> id of the replay's own call
        self.answered: list[dict] = []

    def ids_made(self) -> dict:
        return {"session_ids": 1, "prompt_ids": len(self.prompt_ids)}

    def record(self, n: int, place: dict, body: dict, tags: list, message: dict, request_id: str | None) -> None:
        """A request of the session that got a complete answer."""
        self.answered.append({"n": n, "place": place, "request": body, "tags": tags, "message": message,
                              "request_id": request_id})

    def follow(self, place: dict, message: dict) -> None:
        """The replay called the tools the recording called at this place: each recorded result now
        answers the replay's own call, matched in order."""
        for recorded, own in zip(tool_calls(place["message"]), tool_calls(message)):
            self.tool_ids[recorded["id"]] = own["id"]

    def _since_create(self) -> list[dict]:
        for i in range(len(self.answered) - 1, -1, -1):
            if self.answered[i]["place"]["kind"] == "create":
                return self.answered[i:]
        return []

    def _own_tool_ids(self, message: dict, path: str) -> tuple[dict, int]:
        """A recorded message with its tool results tied to the replay's own tool calls."""
        message, replaced = copy.deepcopy(message), 0
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                if block.get("tool_use_id") not in self.tool_ids:
                    raise BuildError(f"{path}: a recorded tool result answers a call that the session has no "
                                     f"call of its own for")
                block["tool_use_id"] = self.tool_ids[block["tool_use_id"]]
                replaced += 1
        return message, replaced

    def build(self, place: dict) -> tuple[dict, list, list[dict]]:
        """The request to send at this place of the script: the body, the tag of each of its
        messages, and where each part came from (paths and sources, no values)."""
        recorded, number = place["request"], place["record"]
        recorded_session = place["entry"]["chain_key"]["session_id"]
        previous = self.answered[-1] if self.answered else None
        body = copy.deepcopy(recorded)
        sources = [{"path": key, "source": RECORDED, "record": number} for key in body if key != "messages"]
        messages, tags = [], []
        since = self._since_create() if place["kind"] == "create" else []

        def add(message, tag, source):
            sources.append({"path": f"messages[{len(messages)}]", "role": message.get("role")} | source)
            messages.append(message)
            tags.append(tag)

        def client_message(index, part):
            path = f"messages[{len(messages)}]"
            message, replaced = self._own_tool_ids(recorded["messages"][index], path)
            source = {"source": RECORDED, "record": number, "part": part}
            if replaced:
                source["tool_use_ids"] = f"{replaced} from the replay's own tool calls"
            return message, source

        # history: the session's own conversation, rebuilt as R7 rebuilds one; what the client had
        # supplied is spelled as the recorded request spells it at this place (R2)
        history, where = rebuild_conversation(since) if since else ([], [])
        for own, (k, j) in zip(history, where):
            tag = since[k]["tags"][j] if j is not None else ("answer", since[k]["place"]["record"])
            if tag[0] == "answer":
                asked = next(answer["n"] for answer in self.answered if answer["place"]["record"] == tag[1])
                add(copy.deepcopy(own), tag, {"source": OWN_ANSWER, "request": asked})
                continue
            if tag not in place["tags"][:place["history"]]:
                raise BuildError(f"record {number} does not hold a message that the session sent before it")
            message, source = client_message(place["tags"].index(tag), "history")
            if not same_message(own, message):
                raise BuildError(f"messages[{len(messages)}]: what the session sent before is not what record "
                                 f"{number} holds there")
            add(message, tag, source)
        for index in range(place["history"], len(recorded["messages"])):
            message, source = client_message(index, "new content")
            add(message, place["tags"][index], source)
        body["messages"] = messages

        def note(path, source, **more):
            sources.append({"path": path, "source": source} | more)

        system = body.get("system")
        text = _system0(body)
        fields = parse_billing(text)
        if fields is None:
            raise BuildError(f"record {number}: system[0].text is not a billing-header line")
        text = _set_billing_field(text, "cc_prompt_id", self.prompt_ids.setdefault(place["prompt_id"], str(uuid.uuid4())))
        note("system[0].text cc_prompt_id", "made anew, one for each prompt id of the recording")
        if "cc_prev_req" in fields:
            if previous is None or not previous["request_id"]:
                raise BuildError(f"record {number} names a previous request, the session has no request-id header "
                                 f"of a previous response")
            text = _set_billing_field(text, "cc_prev_req", previous["request_id"])
            note("system[0].text cc_prev_req", "request-id header of the replay's previous response",
                 request=previous["n"])
        elif previous is not None:
            raise BuildError(f"record {number} names no previous request, although the session has sent one")
        system[0]["text"] = text

        metadata = body.get("metadata")
        user_id = metadata.get("user_id") if isinstance(metadata, dict) else None
        try:
            inner = json.loads(user_id) if isinstance(user_id, str) else None
        except ValueError:
            inner = None
        if isinstance(inner, dict) and "session_id" in inner:
            if inner["session_id"] != recorded_session or user_id.count(recorded_session) != 1:
                raise BuildError(f"record {number}: metadata.user_id does not name the session of the request once")
            metadata["user_id"] = user_id.replace(recorded_session, self.session_id)
            note("metadata.user_id session_id", "made anew, one per session")

        diagnostics = body.get("diagnostics")
        if isinstance(diagnostics, dict) and "previous_message_id" in diagnostics:
            diagnostics["previous_message_id"] = previous["message"]["id"] if previous else None
            note("diagnostics.previous_message_id", OWN_MESSAGE_ID if previous else "null: no previous response")

        if place["kind"] == "continue":
            thread = body.get("thread")
            if previous is None or not isinstance(thread, dict):
                raise BuildError(f"record {number}: a continue request needs a previous response of the session")
            thread["previous_message_id"] = previous["message"]["id"]
            note("thread.previous_message_id", OWN_MESSAGE_ID, request=previous["n"])

        data_flow = body.get("data_flow")
        if isinstance(data_flow, dict):
            flow_session = data_flow.get("session")
            if isinstance(flow_session, dict) and "id" in flow_session:
                if flow_session["id"] != recorded_session:
                    raise BuildError(f"record {number}: data_flow.session.id is not the session of the request")
                flow_session["id"] = self.session_id
                note("data_flow.session.id", "made anew, one per session")
            if "previous_message_ids" in data_flow:
                data_flow["previous_message_ids"] = [previous["message"]["id"]] if previous else []
                note("data_flow.previous_message_ids", OWN_MESSAGE_ID if previous else "empty: no previous response")
            if "edges" in data_flow and place["kind"] == "create":
                edges = rebuild_edges(since)
                if not isinstance(edges, list) or (not since and data_flow["edges"] != []):
                    raise BuildError(f"record {number}: data_flow.edges cannot be rebuilt from the session's requests")
                data_flow["edges"] = copy.deepcopy(edges)
                note("data_flow.edges", "the session's own requests since its last create request, as R7 adds them up",
                     entries=len(edges))
            elif "edges" in data_flow:
                data_flow["edges"] = [self._own_edge(edge, recorded_session, number) for edge in data_flow["edges"]]
                note("data_flow.edges", RECORDED, record=number,
                     ids="trigger.tool_use_id from the replay's own tool calls, destination.id the session id made anew")
        return body, tags, sources

    def _own_edge(self, edge, recorded_session: str, number: int):
        edge = copy.deepcopy(edge)
        trigger = edge.get("trigger") if isinstance(edge, dict) else None
        if isinstance(trigger, dict) and "tool_use_id" in trigger:
            if trigger["tool_use_id"] not in self.tool_ids:
                raise BuildError(f"record {number}: an edge names a call that the session has no call of its own for")
            trigger["tool_use_id"] = self.tool_ids[trigger["tool_use_id"]]
        destination = edge.get("destination") if isinstance(edge, dict) else None
        if isinstance(destination, dict) and destination.get("id") == recorded_session:
            destination["id"] = self.session_id
        return edge


# ---- nothing recorded that the model or the server made may leave ------------------

def leak_check(raw: bytes, recorded: dict, answered: list[dict]) -> dict:
    """The body about to be sent against the recording. Counts only.

    No recorded message id, request id, tool_use id, thinking signature, session id or prompt id
    may occur anywhere in the body, and every assistant message of the body must be an answer this
    session got itself. An own answer that says exactly what a recorded one says is the session's
    own all the same; it is counted.
    """
    text = raw.decode("utf-8", errors="replace")
    found = {kind: sum(value in text for value in recorded[kind]) for kind in ID_KINDS}
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    messages = body.get("messages") if isinstance(body, dict) else None
    assistant = [m for m in messages if isinstance(m, dict) and m.get("role") == "assistant"] \
        if isinstance(messages, list) else []
    own = {content_sha256(answer["message"]["content"]) for answer in answered}
    hashes = [content_sha256(message.get("content")) for message in assistant]
    foreign = sum(h not in own for h in hashes)
    problems = [f"{count} recorded {kind.replace('_', ' ')[:-1]}(s) in the body" for kind, count in found.items() if count]
    if body is None:
        problems.append("the body is not valid JSON")
    if foreign:
        problems.append(f"{foreign} assistant message(s) that are not answers of this session")
    return {"recorded_ids_searched": {kind: len(recorded[kind]) for kind in ID_KINDS}, "recorded_ids_found": found,
            "assistant_messages": len(assistant), "assistant_messages_not_of_this_session": foreign,
            "own_answers_equal_to_a_recorded_answer": sum(h in own and h in recorded["answers"] for h in hashes),
            "problems": problems}


def carried(raw: bytes, recorded: dict) -> dict:
    """What a recorded request holds of the model's and the server's making, for a request that
    tools/replay_verbatim sends as it is. Counts only."""
    check = leak_check(raw, recorded, [])
    found = check["recorded_ids_found"]
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    thread = body.get("thread") if isinstance(body, dict) else None
    named = thread.get("previous_message_id") if isinstance(thread, dict) else None
    return {"assistant_messages": check["assistant_messages"],
            "thinking_signatures": found["thinking_signatures"],
            "server_made_ids": {kind: found[kind] for kind in SERVER_MADE_IDS},
            "names_recorded_message": isinstance(named, str) and named in recorded["message_ids"]}
