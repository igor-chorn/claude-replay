import hashlib
import json
import os
import subprocess
import sys
import time
import tomllib

import pytest
from mitmproxy import io as mitm_io

import cases
from conftest import CAPTURE_OPTIONS, MITMDUMP, REPO, SSE_EVENTS, TOOLS, free_port, load_tool

ENV_NAMES = ["HOME", "HTTPS_PROXY", "HTTP_PROXY", "NODE_EXTRA_CA_CERTS", "PATH", "PWD", "SHLVL"]

# Stand-in for the claude binary: the prompt is the URL to call. It reports its
# environment and arguments on stderr and talks to the local test server
# through the proxy it was given, like the real CLI would.
FAKE_CLAUDE = r'''#!{python}
import http.client, json, os, subprocess, sys, time
from urllib.parse import urlsplit
if "--version" in sys.argv:
    print("0.0.0 (Fake Claude)")
    sys.exit(0)
files = sorted([os.path.relpath(os.path.join(d, f)), os.path.getsize(os.path.join(d, f))]
               for d, _, names in os.walk(".") for f in names)
print(json.dumps({{"env": sorted(os.environ), "argv": sys.argv[1:], "cwd": os.getcwd(), "pid": os.getpid(),
                  "files": files}}), file=sys.stderr, flush=True)
if "make-file" in sys.argv[2]:
    os.makedirs("made", exist_ok=True)
    open("made/by-claude.txt", "w").write("hello")
if "hang" in sys.argv[2]:
    child = subprocess.Popen(["sleep", "120"])
    open("child.pid", "w").write(str(child.pid))
    time.sleep(120)
proxy = urlsplit(os.environ["HTTPS_PROXY"])
conn = http.client.HTTPConnection(proxy.hostname, proxy.port, timeout=30)
url = sys.argv[sys.argv.index("-p") + 1]
key = os.environ.get("ANTHROPIC_API_KEY")
if "force-key" in url:
    auth = {{"x-api-key": "fake-key"}}
elif key and "ignore-key" not in url:
    auth = {{"x-api-key": key}}
else:
    auth = {{"authorization": "fake-login"}}
conn.request("POST", url, body=b"{{}}", headers=auth)
body = conn.getresponse().read()
print(json.dumps({{"type": "system", "subtype": "init", "session_id": "sess-fake-1"}}))
print(json.dumps({{"type": "result", "subtype": "success", "result": str(len(body))}}))
'''
DEV, CONFIRM, TOP = "claude-testdev-1-0", "claude-testconfirm-2-0", "claude-testtop-3-0"
MODELS = f'dev-model = "{DEV}"\nconfirm-model = "{CONFIRM}"\ntop-model = "{TOP}"\n'
CASES = '''\
[category]
id = "T"
title = "Test category"

[cases.T1]
prompt = "{base}/v1/messages?case=1"
looks_at = "first"

[cases.T2]
prompt = "{base}/v1/messages?case=2"
looks_at = "second"

[scenarios.T1-T2]
cases = ["T1", "T2"]
'''


class Setup:
    def __init__(self, tmp_path, confdir, base="http://127.0.0.1:9"):
        self.tmp_path, self.confdir, self.base = tmp_path, confdir, base
        self.logs = tmp_path / "logs"
        self.fake = tmp_path / "bin" / "claude"
        self.fake.parent.mkdir()
        self.fake.write_text(FAKE_CLAUDE.format(python=sys.executable))
        self.fake.chmod(0o755)
        self.cases_dir = tmp_path / "cases"
        self.cases_dir.mkdir()
        self.cases_file = self.cases_dir / "T.toml"
        self.cases_file.write_text(CASES.format(base=base))
        (confdir / "mitmproxy-ca-cert.pem").touch()
        self.fixtures_dir = tmp_path / "fixtures"
        self.fixtures_dir.mkdir()
        self.models_file = tmp_path / "models.toml"
        self.models_file.write_text(MODELS)

    def run_case(self, *args, scratch_root=None, auth="subscription"):
        """run_case with --auth subscription unless the arguments name another or auth is None."""
        if auth and "--auth" not in args:
            args = ("--auth", auth, *args)
        return subprocess.run(
            [sys.executable, str(TOOLS / "run_case"), "--port", str(free_port()), "--logs-dir", str(self.logs),
             "--scratch-root", str(scratch_root or self.tmp_path / "scratch"), "--confdir", str(self.confdir),
             "--cases-dir", str(self.cases_dir), "--claude-bin", str(self.fake), "--mitmdump-bin", str(MITMDUMP),
             "--models-file", str(self.models_file), "--fixtures-dir", str(self.fixtures_dir), *args],
            capture_output=True, text=True, timeout=120, env=os.environ | {"LEAK_CANARY": "1", "CLAUDECODE": "1"},
        )

    def only_run(self):
        (run,) = self.logs.iterdir()
        return run, json.loads((run / "manifest.json").read_text())

    def seen_by_claude(self, run):
        return [json.loads(p.read_text()) for p in sorted(run.glob("cli_output/*/stderr.txt"))]


def test_scenario_runs_its_cases_in_one_session(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    urls = [f"{setup.base}/v1/messages?case={n}" for n in (1, 2)]
    done = setup.run_case("T1-T2", "--model", "claude-test-9-9", "--profile", "as-is")
    assert done.returncode == 0, done.stdout + done.stderr

    run, manifest = setup.only_run()
    assert run.name.endswith("Z-T1-T2")
    # the first line says where the output goes, the last names the run directory again
    assert done.stdout.splitlines()[0] == f"created dir {setup.logs / run.name}"
    assert done.stdout.splitlines()[-1] == f"run directory: {run.resolve()}"
    assert manifest["category"] == "T" and manifest["scenario"] == "T1-T2" and manifest["adhoc"] is False
    assert manifest["cases"] == ["T1", "T2"] and manifest["prompts"] == urls
    assert manifest["cases_files"] == [
        {"file": str(setup.cases_file), "sha256": hashlib.sha256(setup.cases_file.read_bytes()).hexdigest()}]
    assert "cases_file" not in manifest
    assert [(s["n"], s["case"], s["prompt"], s["exit_code"]) for s in manifest["steps"]] == [
        (1, "T1", urls[0], 0), (2, "T2", urls[1], 0)]
    assert all(s["started_at"] <= s["ended_at"] for s in manifest["steps"])
    assert manifest["claude_code_version"] == "0.0.0 (Fake Claude)"
    assert manifest["mitmproxy_version"].startswith("Mitmproxy")
    assert manifest["auth_kind"] == "oauth" and manifest["auth_requested"] == "subscription"
    assert "auth" not in manifest
    assert (manifest["model"], manifest["model_role"]) == ("claude-test-9-9", None)
    assert manifest["mitmdump_exit_code"] == 0 and manifest["error"] is None
    assert manifest["claude_env_names"] == ENV_NAMES
    assert manifest["mitmdump_argv"][-4:] == CAPTURE_OPTIONS and "-s" not in manifest["mitmdump_argv"]
    assert (manifest["profile"], manifest["profile_flags"], manifest["profile_env"]) == ("as-is", [], {})

    first, second = setup.seen_by_claude(run)
    for step, url in ((first, urls[0]), (second, urls[1])):
        # LC_CTYPE is set by the Python interpreter of the fake itself
        assert [name for name in step["env"] if name != "LC_CTYPE"] == ENV_NAMES
        assert step["cwd"] == str(tmp_path / "scratch" / run.name) == manifest["scratch_dir"]
        assert step["argv"][:7] == ["-p", url, "--output-format", "stream-json", "--verbose",
                                    "--model", "claude-test-9-9"]
    assert "--resume" not in first["argv"]
    assert second["argv"][-2:] == ["--resume", "sess-fake-1"]

    stdout = (run / "cli_output" / "01" / "stdout.jsonl").read_text().splitlines()
    assert json.loads(stdout[-1])["result"] == str(len(b"".join(SSE_EVENTS)))
    assert manifest["scratch_entries_left"] == 0 and not (tmp_path / "scratch" / run.name).exists()
    assert sorted(p.name for p in run.iterdir()) == ["cli_output", "flows.mitm", "manifest.json", "mitmdump.log",
                                                     "scratch"]
    # no fixture: the scratch directory starts empty, and the fake leaves nothing in it
    assert [json.loads((run / "scratch" / f"{n:02d}.json").read_text()) for n in (0, 1, 2)] == [
        {"after": "start", "files": [], "other": []}, {"after": "step 1", "files": [], "other": []},
        {"after": "step 2", "files": [], "other": []}]
    assert (manifest["claude_args"], manifest["fixture"], manifest["fixture_sha256"]) == ([], None, None)
    assert manifest["step_timeout_seconds"] == 300
    with open(run / "flows.mitm", "rb") as f:
        flows = list(mitm_io.FlowReader(f).stream())
    assert [flow.request.path for flow in flows] == ["/v1/messages?case=1", "/v1/messages?case=2"]
    assert [flow.response.raw_content for flow in flows] == [b"".join(SSE_EVENTS)] * 2


def test_case_name_gives_one_invocation(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T2")
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()
    assert run.name.endswith("Z-T2")
    assert (manifest["category"], manifest["scenario"], manifest["cases"]) == ("T", None, ["T2"])
    assert manifest["prompts"] == [f"{setup.base}/v1/messages?case=2"] and manifest["adhoc"] is False
    (seen,) = setup.seen_by_claude(run)
    assert seen["argv"][:2] == ["-p", f"{setup.base}/v1/messages?case=2"] and "--resume" not in seen["argv"]
    # the default profile is clean
    profiles = load_tool("run_case").PROFILES
    assert manifest["profile"] == "clean" and manifest["profile_flags"] == profiles["clean"]["flags"]
    assert manifest["profile_env"] == profiles["clean"]["env"]
    # the model is named in every invocation, the default being the role dev-model of models.toml
    assert seen["argv"][5:] == [*profiles["clean"]["flags"], "--model", DEV]
    assert (manifest["model"], manifest["model_role"]) == (DEV, "dev-model")
    assert set(profiles["clean"]["env"]) <= set(seen["env"])


def test_manifest_lists_every_cases_file_that_gave_a_prompt(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    other = setup.cases_dir / "U.toml"
    other.write_text(CASES.format(base=setup.base).replace('"T"', '"U"').replace("T1", "U1").replace("T2", "U2")
                     .replace('cases = ["U1", "U2"]', 'cases = ["U1", "T2", "U2"]'))
    done = setup.run_case("U1-U2")
    assert done.returncode == 0, done.stdout + done.stderr
    _, manifest = setup.only_run()
    assert manifest["category"] == "U" and manifest["cases"] == ["U1", "T2", "U2"]
    assert manifest["cases_files"] == [
        {"file": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in (other, setup.cases_file)]


def test_adhoc_prompts_make_one_session(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    urls = [f"{setup.base}/v1/messages?adhoc={n}" for n in (1, 2)]
    done = setup.run_case("--prompt", urls[0], "--prompt", urls[1])
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()
    assert run.name.endswith("Z-adhoc")
    assert manifest["adhoc"] is True and manifest["prompts"] == urls
    assert [manifest[k] for k in ("category", "scenario", "cases", "cases_files")] == [None] * 4
    assert [s["case"] for s in manifest["steps"]] == [None, None]
    first, second = setup.seen_by_claude(run)
    assert first["argv"][1] == urls[0] and second["argv"][1] == urls[1]
    assert second["argv"][-2:] == ["--resume", "sess-fake-1"]


def test_nothing_starts_on_a_bad_request(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for args, message in [
        (["T9"], "T9: no such case or scenario"),
        (["T1", "--prompt", "x"], "either a case or scenario name, or --prompt"),
        ([], "either a case or scenario name, or --prompt"),
    ]:
        done = setup.run_case(*args)
        assert done.returncode == 2 and message in done.stderr, done.stderr

    setup.cases_file.write_text(CASES.format(base=setup.base).replace('looks_at = "first"', 'looks_at = ""'))
    for args in (["T1"], ["--prompt", "x"], ["--list"]):
        done = setup.run_case(*args)
        assert done.returncode == 2
        assert f"{setup.cases_file}: cases.T1.looks_at:" in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()


def test_refuses_scratch_under_instruction_files(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "CLAUDE.md").write_text("leak")
    done = setup.run_case("T1", scratch_root=tmp_path / "project" / "deep" / "scratch")
    assert done.returncode == 2
    assert "would inherit instruction files" in done.stderr and "project/CLAUDE.md" in done.stderr
    assert not setup.logs.exists()


# ---- --auth key ---------------------------------------------------------------

KEY = "sk-test-KEY-FILE-VALUE-0123456789"


def key_file(tmp_path, text=KEY + "\n", mode=0o600):
    path = tmp_path / "keydir" / "key"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    path.chmod(mode)
    return path


def test_auth_key_gives_the_key_to_the_claude_steps_only(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T1-T2", "--auth", "key", "--key-file", str(key_file(tmp_path)))
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()
    assert manifest["auth_requested"] == "key" and manifest["auth_kind"] == "api_key"
    assert manifest["auth_header_names"] == ["x-api-key"] and manifest["error"] is None
    assert manifest["claude_env_names"] == sorted([*ENV_NAMES, "ANTHROPIC_API_KEY"])
    for step in setup.seen_by_claude(run):
        assert "ANTHROPIC_API_KEY" in step["env"]
    # the key went out in the request header, so it is in the dump, and nowhere else
    with open(run / "flows.mitm", "rb") as f:
        assert [flow.request.headers["x-api-key"] for flow in mitm_io.FlowReader(f).stream()] == [KEY, KEY]
    holders = [p.name for p in run.rglob("*") if p.is_file() and KEY.encode() in p.read_bytes()]
    assert holders == ["flows.mitm"]
    assert KEY not in done.stdout and KEY not in done.stderr
    assert "auth kind: api_key" in done.stdout


def test_subscription_run_gets_no_key(tmp_path, confdir, sse_server, monkeypatch):
    """With --auth subscription nothing reads the key file, and a key in our own environment is not passed on."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T1", "--auth", "subscription", "--key-file", str(tmp_path / "no-such-file"))
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()
    assert manifest["auth_kind"] == "oauth" and manifest["claude_env_names"] == ENV_NAMES
    assert not [p for p in run.rglob("*") if p.is_file() and KEY.encode() in p.read_bytes()]

    refused = setup.run_case("T1", "--pass-env", "ANTHROPIC_API_KEY")
    assert refused.returncode == 2 and "the key comes from --key-file" in refused.stderr
    assert KEY not in refused.stderr


def test_auth_key_refuses_a_bad_key_file(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for make, complaint in [
        (lambda: tmp_path / "absent", "is missing or cannot be read"),
        (lambda: key_file(tmp_path, text=""), "is empty"),
        (lambda: key_file(tmp_path, text=" \n"), "is empty"),
        (lambda: key_file(tmp_path, mode=0o640), "is accessible to users other than its owner (mode 640)"),
        (lambda: key_file(tmp_path, mode=0o604), "is accessible to users other than its owner (mode 604)"),
        (lambda: key_file(tmp_path, text=KEY + "\n" + KEY + "\n"), "must hold one key and nothing else"),
    ]:
        done = setup.run_case("T1", "--auth", "key", "--key-file", str(make()))
        assert done.returncode == 2 and complaint in done.stderr, done.stderr
        assert KEY not in done.stdout and KEY not in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()


def test_auth_key_run_that_did_not_use_the_key_is_invalid(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    setup.cases_file.write_text(setup.cases_file.read_text().replace("?case=", "?ignore-key="))
    done = setup.run_case("T1", "--auth", "key", "--key-file", str(key_file(tmp_path)))
    assert done.returncode == 1
    assert "run is invalid: --auth key, but the recorded requests show auth kind oauth" in done.stderr
    _, manifest = setup.only_run()
    assert manifest["auth_kind"] == "oauth" and "run is invalid" in manifest["error"]


def test_subscription_run_that_used_a_key_is_invalid(tmp_path, confdir, sse_server):
    """The other direction: --auth subscription, but the requests went out with an API key."""
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    setup.cases_file.write_text(setup.cases_file.read_text().replace("?case=", "?force-key="))
    done = setup.run_case("T1", "--auth", "subscription")
    assert done.returncode == 1
    assert "run is invalid: --auth subscription, but the recorded requests show auth kind api_key" in done.stderr
    _, manifest = setup.only_run()
    assert manifest["auth_requested"] == "subscription" and manifest["auth_kind"] == "api_key"
    assert "run is invalid" in manifest["error"]


# ---- --auth and --model are always explicit ------------------------------------

def test_auth_has_no_default(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for args in (["T1"], ["T1-T2", "--model", "confirm-model"], ["--prompt", "x"]):
        done = setup.run_case(*args, auth=None)
        assert done.returncode == 2, done.stderr
        assert "--auth is required, there is no default" in done.stderr
        assert "--auth subscription " in done.stderr and "--auth key " in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()


def test_model_roles_resolve_and_reach_every_step(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T1-T2", "--model", "confirm-model")
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"model: {CONFIRM} (confirm-model)" in done.stdout
    run, manifest = setup.only_run()
    assert (manifest["model"], manifest["model_role"]) == (CONFIRM, "confirm-model")
    first, second = setup.seen_by_claude(run)
    for step in (first, second):
        at = step["argv"].index("--model")
        assert step["argv"][at + 1] == CONFIRM and step["argv"].count("--model") == 1
    # the resumed step names the model too
    assert "--resume" in second["argv"] and "--resume" not in first["argv"]
    for step in manifest["steps"]:
        assert step["argv"][step["argv"].index("--model") + 1] == CONFIRM


def test_model_must_be_a_role_or_a_full_id(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for alias in ("haiku", "sonnet", "opus", "claude-haiku", "Claude-Haiku-5-5", "sonnet[1m]", ""):
        done = setup.run_case("T1", "--model", alias)
        assert done.returncode == 2, alias
        assert (f"--model {alias}: neither a role of models.toml (dev-model, confirm-model, top-model) nor a full "
                f"model id") in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()

    run_case = load_tool("run_case")
    models = run_case.load_models(setup.models_file)
    assert models == {"dev-model": DEV, "confirm-model": CONFIRM, "top-model": TOP}
    for role, model in models.items():
        assert run_case.resolve_model(role, models) == (model, role)
    assert run_case.DEFAULT_MODEL_ROLE == "dev-model"
    for full in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-3-5-sonnet-20241022"):
        assert run_case.resolve_model(full, models) == (full, None)


def test_the_roles_dev_and_confirm_are_refused_and_the_new_ones_named(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for old, new in (("dev", "dev-model"), ("confirm", "confirm-model")):
        done = setup.run_case("T1", "--model", old)
        assert done.returncode == 2
        assert (f"run_case: --model {old}: the roles are called dev-model, confirm-model, top-model now; {old} is "
                f"{new}\n") == done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()


def test_the_top_model_is_taken_only_when_named(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T1", "--model", "top-model")
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"model: {TOP} (top-model)" in done.stdout
    _, manifest = setup.only_run()
    assert (manifest["model"], manifest["model_role"]) == (TOP, "top-model")


def test_models_file_must_hold_three_full_ids(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for text, complaint in [
        (MODELS.replace(DEV, "haiku"), "dev-model: must be a full model id, got 'haiku'"),
        (MODELS.replace("confirm-model", "confirm"), "confirm-model: must be a full model id, got None"),
        (f'dev-model = "{DEV}"\nconfirm-model = "{CONFIRM}"\n', "top-model: must be a full model id, got None"),
        ("dev-model = [", "models.toml: "),
    ]:
        setup.models_file.write_text(text)
        for args in (["T1"], ["--list"]):
            done = setup.run_case(*args)
            assert done.returncode == 2 and complaint in done.stderr, done.stderr
    setup.models_file.unlink()
    done = setup.run_case("T1")
    assert done.returncode == 2 and "models.toml: cannot be read" in done.stderr
    assert not setup.logs.exists()


def test_list_prints_the_real_cases_file_and_models():
    done = subprocess.run([sys.executable, str(TOOLS / "run_case"), "--list"], capture_output=True, text=True)
    assert done.returncode == 0
    for name in ("Category A", "A1", "A2", "A3", "A4", "A5", "A1-A2", "A1-A5", "Category C", "C1", "C5", "C1-C5",
                 "  fixture: C", "  claude args: --allowedTools "):
        assert name in done.stdout
    models = tomllib.loads((REPO / "models.toml").read_text())
    assert (f"Models (models.toml)\n  dev-model      {models['dev-model']}  (default)\n"
            f"  confirm-model  {models['confirm-model']}\n  top-model      {models['top-model']}\n") in done.stdout


# ---- fixture, claude_args, scratch listings, step limit ---------------------------

FIXTURE = '''\
[[files]]
path = "media/big.bin"
size = 150000

[[files]]
path = "notes/todo.txt"
size = 420

[[files]]
path = "empty.txt"
size = 0
'''
FIXTURE_FILES = [{"path": "empty.txt", "size": 0}, {"path": "media/big.bin", "size": 150000},
                 {"path": "notes/todo.txt", "size": 420}]
EXTRAS = 'title = "Test category"\nfixture = "small"\nclaude_args = ["--allowedTools", "Bash,Read"]'


def with_extras(setup, extras=EXTRAS, fixture=FIXTURE):
    setup.cases_file.write_text(setup.cases_file.read_text().replace('title = "Test category"', extras))
    if fixture is not None:
        (setup.fixtures_dir / "small.toml").write_text(fixture)


def listing(run, n):
    return json.loads((run / "scratch" / f"{n:02d}.json").read_text())


@pytest.mark.parametrize("keep", [False, True])
def test_fixture_is_made_before_the_first_step_and_listed_after_each(tmp_path, confdir, sse_server, keep):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    with_extras(setup)
    setup.cases_file.write_text(setup.cases_file.read_text().replace("?case=2", "?make-file=2"))
    done = setup.run_case("T1-T2", *(["--keep-scratch"] if keep else []))
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()

    fixture_file = setup.fixtures_dir / "small.toml"
    assert manifest["fixture"] == "small" and manifest["fixture_file"] == str(fixture_file)
    assert manifest["fixture_sha256"] == hashlib.sha256(fixture_file.read_bytes()).hexdigest()
    assert manifest["claude_args"] == ["--allowedTools", "Bash,Read"]

    first, second = setup.seen_by_claude(run)
    # the files were there when the first step started, with exactly their sizes
    assert first["files"] == [[f["path"], f["size"]] for f in FIXTURE_FILES]
    scratch = tmp_path / "scratch" / run.name
    left = sorted(str(path.relative_to(scratch)) for path in scratch.rglob("*"))
    if keep:
        # the fixture stays where the session left it
        assert (scratch / "media" / "big.bin").read_bytes() == b"x" * 150000
        assert (scratch / "notes" / "todo.txt").read_bytes() == b"x" * 420
        assert (scratch / "empty.txt").read_bytes() == b""
        assert (manifest["fixture_files_removed"], manifest["scratch_entries_left"]) == (None, 4)
    else:
        # removed after the last listing, with the directories it made; what the session made stays
        assert left == ["made", "made/by-claude.txt"]
        assert (manifest["fixture_files_removed"], manifest["scratch_entries_left"]) == (3, 1)

    assert listing(run, 0) == {"after": "fixture", "files": FIXTURE_FILES, "other": []}
    assert listing(run, 1) == {"after": "step 1", "files": FIXTURE_FILES, "other": []}
    made = {"path": "made/by-claude.txt", "size": 5}
    assert listing(run, 2) == {"after": "step 2", "files": sorted([*FIXTURE_FILES, made], key=lambda f: f["path"]),
                               "other": []}
    assert sorted(p.name for p in (run / "scratch").iterdir()) == ["00.json", "01.json", "02.json"]


def test_removing_the_fixture_leaves_what_the_session_made(tmp_path):
    run_case = load_tool("run_case")
    (tmp_path / "small.toml").write_text(FIXTURE)
    fixture = cases.load_fixture(tmp_path, "small")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    run_case.make_fixture(fixture, scratch)
    (scratch / "media" / "made-here.txt").write_text("by the session")
    (scratch / "notes" / "todo.txt").unlink()            # the session removed one fixture file itself
    (scratch / "empty.txt").unlink()
    (scratch / "empty.txt").symlink_to(scratch / "media" / "made-here.txt")   # ... and replaced another
    assert run_case.remove_fixture(fixture, scratch) == 1
    assert sorted(str(path.relative_to(scratch)) for path in scratch.rglob("*")) == [
        "empty.txt", "media", "media/made-here.txt"]


def test_claude_args_are_appended_to_every_step(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    with_extras(setup)
    done = setup.run_case("T1-T2", "--profile", "as-is")
    assert done.returncode == 0, done.stdout + done.stderr
    run, manifest = setup.only_run()
    first, second = setup.seen_by_claude(run)
    assert first["argv"][2:] == ["--output-format", "stream-json", "--verbose", "--model", DEV,
                                 "--allowedTools", "Bash,Read"]
    assert second["argv"][2:] == ["--output-format", "stream-json", "--verbose", "--model", DEV,
                                  "--resume", "sess-fake-1", "--allowedTools", "Bash,Read"]
    assert [step["argv"][-2:] for step in manifest["steps"]] == [["--allowedTools", "Bash,Read"]] * 2


def test_listing_names_symlinks_apart(tmp_path):
    run_case = load_tool("run_case")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f.txt").write_text("abc")
    (tmp_path / "link").symlink_to(tmp_path / "d" / "f.txt")
    assert run_case.scratch_listing(tmp_path) == {"files": [{"path": "d/f.txt", "size": 3}],
                                                  "other": [{"path": "link", "kind": "symlink"}]}


def gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    # a zombie that nobody has reaped yet is gone for our purpose
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()[0] == "Z"


def test_a_step_over_the_limit_is_stopped_and_the_run_is_invalid(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    setup.cases_file.write_text(setup.cases_file.read_text().replace("?case=1", "?hang=1"))
    started = time.monotonic()
    done = setup.run_case("T1-T2", "--step-timeout", "3")
    assert time.monotonic() - started < 60
    assert done.returncode == 1
    assert "run is invalid: step 1 did not end within 3 s and was stopped" in done.stderr
    run, manifest = setup.only_run()
    assert manifest["error"] == "run is invalid: step 1 did not end within 3 s and was stopped"
    assert manifest["step_timeout_seconds"] == 3
    # the second step never started
    assert [(s["n"], s["exit_code"], s["timed_out"]) for s in manifest["steps"]] == [(1, None, True)]
    (seen,) = setup.seen_by_claude(run)
    child = int((tmp_path / "scratch" / run.name / "child.pid").read_text())
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not (gone(seen["pid"]) and gone(child)):
        time.sleep(0.1)
    # the step and what it had started are both stopped
    assert gone(seen["pid"]) and gone(child)
    assert listing(run, 1)["after"] == "step 1"
    assert manifest["mitmdump_exit_code"] == 0


def test_nothing_starts_on_a_bad_fixture_or_reserved_flag(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    original = setup.cases_file.read_text()
    for extras, fixture, complaint in [
        (EXTRAS, None, "small.toml: fixture file cannot be read"),
        (EXTRAS, FIXTURE.replace('"empty.txt"', '"../empty.txt"'), "small.toml: files[2].path: must be a relative path"),
        (EXTRAS, FIXTURE + "\n[extra]\nx = 1\n", "small.toml: extra: unknown key"),
        (EXTRAS.replace('"--allowedTools", "Bash,Read"', '"--model", "claude-x-1-0"'), FIXTURE,
         "category.claude_args: --model is set by run_case itself"),
        (EXTRAS.replace('"--allowedTools", "Bash,Read"', '"--resume=abc"'), FIXTURE,
         "category.claude_args: --resume is set by run_case itself"),
        (EXTRAS.replace('"--allowedTools", "Bash,Read"', '"--safe-mode"'), FIXTURE,
         "category.claude_args: --safe-mode is set by run_case itself"),
    ]:
        setup.cases_file.write_text(original)
        (setup.fixtures_dir / "small.toml").unlink(missing_ok=True)
        with_extras(setup, extras, fixture)
        for args in (["T1"], ["--list"]):
            done = setup.run_case(*args)
            assert done.returncode == 2 and complaint in done.stderr, done.stderr
    setup.cases_file.write_text(original)
    done = setup.run_case("T1", "--step-timeout", "0")
    assert done.returncode == 2 and "--step-timeout takes a positive number of seconds" in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()
