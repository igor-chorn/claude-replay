"""tools/replaying.py, what the two replay tools share: their options, the adaptation of a recording
made under the subscription, the one damage left, the two waits."""

import copy
import importlib.util
import json

import pytest

from conftest import TOOLS
from replay_setup import (  # noqa: F401
    SYSTEM_TEXT, api, as_program, in_process, oauth_setup, replaying, setup,
)

BOTH = ("replay_autonomous", "replay_verbatim")


# ---- options --------------------------------------------------------------------------

@pytest.mark.parametrize("tool", BOTH)
def test_help_names_the_options_that_are_left_and_no_other(tool):
    done = as_program(tool, ["--help"])
    assert done.returncode == 0
    usage = done.stdout[:done.stdout.index("\n\n")]
    own = "--damaged" if tool == "replay_autonomous" else "--record K"
    for option in ("--attempts N", "--list", "--force", "--key-file KEY_FILE", "--max-requests M", own):
        assert option in usage
    assert usage.count("[--") == 6
    assert "(default 200)" in done.stdout
    for gone in ("--base-url", "--all", "--adapt", "--mutation", "--busy-wait", "--timeout", "--session",
                 "--autonomous", "--verbatim", "tools/replay "):
        assert gone not in done.stdout


REMOVED = [("--all",), ("--adapt", "oauth-to-key"), ("--mutation", "halve-system-message"), ("--busy-wait", "0"),
           ("--timeout", "10"), ("--session",), ("--autonomous",), ("--verbatim",)]


@pytest.mark.parametrize("tool", BOTH)
@pytest.mark.parametrize("removed", REMOVED + [("--other-tool",)])
def test_removed_options_and_those_of_the_other_tool_are_refused(setup, tool, removed):
    if removed == ("--other-tool",):
        removed = ("--record", "1") if tool == "replay_autonomous" else ("--damaged",)
    setup.server.reply = None
    done = in_process(tool, [str(setup.run), "--key-file", str(setup.key_file), "--base-url", setup.base, *removed])
    assert done.returncode == 2 and "unrecognized arguments: " + removed[0] in done.stderr and done.stdout == ""
    assert setup.server.requests == []
    assert not (setup.run / "replay_verbatim").exists() and not (setup.run / "replay_autonomous").exists()


@pytest.mark.parametrize("tool", BOTH)
def test_attempts_and_max_requests_take_a_positive_number(setup, tool):
    for option in ("--attempts", "--max-requests"):
        done = in_process(tool, [str(setup.run), "--base-url", setup.base, option, "0"])
        assert done.returncode == 2 and "--attempts and --max-requests take a positive number" in done.stderr
    assert setup.server.requests == []


def test_the_waits_and_the_request_limit_are_constants():
    """The tests shorten the waits in the module they share; a fresh copy shows what ships."""
    spec = importlib.util.spec_from_file_location("replaying_as_shipped", TOOLS / "replaying.py")
    shipped = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shipped)
    assert (shipped.BUSY_WAIT, shipped.TIMEOUT, shipped.DEFAULT_MAX_REQUESTS) == (60.0, 600.0, 200)
    assert shipped.API_BASE == "https://api.anthropic.com"


def test_neither_tool_imports_the_other():
    for tool, other in (BOTH, BOTH[::-1]):
        assert other not in (TOOLS / tool).read_text().replace(f"tools/{other}", "")
    assert not (TOOLS / "replay").exists()


# ---- the adaptation of a recording made under the subscription --------------------------

ADAPTED_STEP = {"step": "drop-oauth-beta", "header": "anthropic-beta", "removed_value": "oauth-2025-04-20",
                "removed": 1}


def test_adaptation_is_an_ordered_list_of_named_steps():
    assert list(replaying.ADAPTATIONS) == ["oauth-to-key"]
    assert replaying.ADAPTATIONS["oauth-to-key"]["for"] == "oauth"
    assert [name for name, _ in replaying.ADAPTATIONS["oauth-to-key"]["steps"]] == ["drop-oauth-beta"]
    agent = ("user-agent", replaying.user_agent())

    def adapted(*values, auth_kind="oauth"):
        headers = [["content-type", "application/json"], *(["anthropic-beta", value] for value in values)]
        return replaying.request_headers({"auth_kind": auth_kind, "replay_headers": headers})

    headers, name, changes = adapted("a-1, oauth-2025-04-20 ,b-2")
    assert headers == [("content-type", "application/json"), ("anthropic-beta", "a-1,b-2"), agent]
    assert name == "oauth-to-key" and changes == [ADAPTED_STEP]
    # a header line that held nothing else is not sent empty
    headers, _, changes = adapted("oauth-2025-04-20", "c-3")
    assert headers == [("content-type", "application/json"), ("anthropic-beta", "c-3"), agent]
    assert changes == [ADAPTED_STEP]
    # nothing to remove: sent as recorded, and the attempt says so
    headers, _, changes = adapted("a-1,oauth-2025-04-200")
    assert headers[1] == ("anthropic-beta", "a-1,oauth-2025-04-200") and changes == [ADAPTED_STEP | {"removed": 0}]
    # a recording made with the key is sent as recorded, whatever it holds
    headers, name, changes = adapted("a-1,oauth-2025-04-20", auth_kind="api_key")
    assert headers[1] == ("anthropic-beta", "a-1,oauth-2025-04-20") and (name, changes) == (None, None)


def test_which_recording_is_adapted_is_decided_by_its_auth_kind():
    assert replaying.adaptation_of({"auth_kind": "api_key"}) == ""
    assert replaying.adaptation_of({"auth_kind": "oauth"}) == "oauth-to-key"
    assert replaying.adaptation_of({"auth_kind": "unknown"}) is None


# ---- the one damage left: halve-system-message --------------------------------------------

def halved(body: dict) -> dict:
    replaying.halve_system_message(body)
    return body


def test_halve_system_message_takes_the_first_of_several(setup):
    original = json.loads(setup.recorded[2])
    original["messages"].insert(4, {"role": "system", "content": "a second system-role message"})
    expected = copy.deepcopy(original)
    expected["messages"][1]["content"] = SYSTEM_TEXT[:len(SYSTEM_TEXT) // 2]
    assert halved(copy.deepcopy(original)) == expected


@pytest.mark.parametrize("as_block", [False, True])
def test_halve_system_message_cuts_only_that_text(setup, as_block):
    original = json.loads(setup.recorded[2])
    if as_block:
        original["messages"][1]["content"] = [{"type": "text", "text": SYSTEM_TEXT,
                                               "cache_control": {"type": "ephemeral"}}]
    expected = copy.deepcopy(original)
    half = SYSTEM_TEXT[:len(SYSTEM_TEXT) // 2]
    if as_block:
        expected["messages"][1]["content"][0]["text"] = half
    else:
        expected["messages"][1]["content"] = half
    mutated = halved(copy.deepcopy(original))
    assert mutated == expected and mutated != original


def test_a_damage_that_does_not_apply_raises(setup):
    body = json.loads(setup.recorded[2])
    system = {"role": "system", "content": "s"}
    for messages, complaint in [
        ([m for m in body["messages"] if m["role"] != "system"], "the request has no system-role message"),
        ([system | {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}],
         "the first system-role message is neither a string nor one text block"),
        ([system | {"content": ""}], "the first system-role message is empty"),
    ]:
        with pytest.raises(replaying.DamageError, match=complaint):
            replaying.halve_system_message(body | {"messages": messages})
    assert replaying.DAMAGE == "halve-system-message"
