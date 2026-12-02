import hashlib
import json
import os
import subprocess
import sys
import tomllib

from mitmproxy import io as mitm_io

from conftest import CAPTURE_OPTIONS, MITMDUMP, REPO, SSE_EVENTS, TOOLS, free_port, load_tool

ENV_NAMES = ["HOME", "HTTPS_PROXY", "HTTP_PROXY", "NODE_EXTRA_CA_CERTS", "PATH", "PWD", "SHLVL"]

# Stand-in for the claude binary: the prompt is the URL to call. It reports its
# environment and arguments on stderr and talks to the local test server
# through the proxy it was given, like the real CLI would.
FAKE_CLAUDE = r'''#!{python}
import http.client, json, os, sys
from urllib.parse import urlsplit
if "--version" in sys.argv:
    print("0.0.0 (Fake Claude)")
    sys.exit(0)
print(json.dumps({{"env": sorted(os.environ), "argv": sys.argv[1:], "cwd": os.getcwd()}}), file=sys.stderr)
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
DEV, CONFIRM = "claude-testdev-1-0", "claude-testconfirm-2-0"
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
        self.models_file = tmp_path / "models.toml"
        self.models_file.write_text(f'dev = "{DEV}"\nconfirm = "{CONFIRM}"\n')

    def run_case(self, *args, scratch_root=None, auth="subscription"):
        """run_case with --auth subscription unless the arguments name another or auth is None."""
        if auth and "--auth" not in args:
            args = ("--auth", auth, *args)
        return subprocess.run(
            [sys.executable, str(TOOLS / "run_case"), "--port", str(free_port()), "--logs-dir", str(self.logs),
             "--scratch-root", str(scratch_root or self.tmp_path / "scratch"), "--confdir", str(self.confdir),
             "--cases-dir", str(self.cases_dir), "--claude-bin", str(self.fake), "--mitmdump-bin", str(MITMDUMP),
             "--models-file", str(self.models_file), *args],
            capture_output=True, text=True, timeout=120, env=os.environ | {"LEAK_CANARY": "1", "CLAUDECODE": "1"},
        )

    def only_run(self):
        (run,) = self.logs.iterdir()
        return run, json.loads((run / "manifest.json").read_text())

    def seen_by_claude(self, run):
        return [json.loads(p.read_text()) for p in sorted(run.glob("steps/*/stderr.txt"))]


def test_scenario_runs_its_cases_in_one_session(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    urls = [f"{setup.base}/v1/messages?case={n}" for n in (1, 2)]
    done = setup.run_case("T1-T2", "--model", "claude-test-9-9", "--profile", "as-is")
    assert done.returncode == 0, done.stdout + done.stderr

    run, manifest = setup.only_run()
    assert run.name.endswith("Z-T1-T2")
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

    stdout = (run / "steps" / "01" / "stdout.jsonl").read_text().splitlines()
    assert json.loads(stdout[-1])["result"] == str(len(b"".join(SSE_EVENTS)))
    assert manifest["scratch_entries_left"] == 0 and not (tmp_path / "scratch" / run.name).exists()
    assert sorted(p.name for p in run.iterdir()) == ["flows.mitm", "manifest.json", "mitmdump.log", "steps"]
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
    # the model is named in every invocation, the default being the dev role of models.toml
    assert seen["argv"][5:] == [*profiles["clean"]["flags"], "--model", DEV]
    assert (manifest["model"], manifest["model_role"]) == (DEV, "dev")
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
    for args in (["T1"], ["T1-T2", "--model", "confirm"], ["--prompt", "x"]):
        done = setup.run_case(*args, auth=None)
        assert done.returncode == 2, done.stderr
        assert "--auth is required, there is no default" in done.stderr
        assert "--auth subscription " in done.stderr and "--auth key " in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()


def test_model_roles_resolve_and_reach_every_step(tmp_path, confdir, sse_server):
    setup = Setup(tmp_path, confdir, f"http://127.0.0.1:{sse_server.server_port}")
    done = setup.run_case("T1-T2", "--model", "confirm")
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"model: {CONFIRM} (confirm)" in done.stdout
    run, manifest = setup.only_run()
    assert (manifest["model"], manifest["model_role"]) == (CONFIRM, "confirm")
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
        assert f"--model {alias}: neither a role of models.toml (dev, confirm) nor a full model id" in done.stderr
    assert not setup.logs.exists() and not (tmp_path / "scratch").exists()

    run_case = load_tool("run_case")
    models = {"dev": DEV, "confirm": CONFIRM}
    assert run_case.resolve_model("dev", models) == (DEV, "dev")
    assert run_case.resolve_model("confirm", models) == (CONFIRM, "confirm")
    for full in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-3-5-sonnet-20241022"):
        assert run_case.resolve_model(full, models) == (full, None)


def test_models_file_must_hold_two_full_ids(tmp_path, confdir):
    setup = Setup(tmp_path, confdir)
    for text, complaint in [
        ('dev = "haiku"\nconfirm = "claude-sonnet-5-5"\n', "dev: must be a full model id, got 'haiku'"),
        ('dev = "claude-haiku-5-5"\n', "confirm: must be a full model id, got None"),
        ("dev = [", "models.toml: "),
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
    for name in ("Category A", "A1", "A2", "A3", "A4", "A5", "A1-A2", "A1-A5"):
        assert name in done.stdout
    models = tomllib.loads((REPO / "models.toml").read_text())
    assert f"Models (models.toml)\n  dev      {models['dev']}  (default)\n  confirm  {models['confirm']}\n" \
        in done.stdout
