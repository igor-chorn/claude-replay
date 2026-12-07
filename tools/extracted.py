"""The JSON side of a run directory: manifest.json, extract/index.json and its files, verify.json.

From tools/extract on, these files are the interface between the stages
(docs/PLAN.md, "Pipeline"). Nothing here reads flows.mitm or imports mitmproxy.
"""

import json
from pathlib import Path

from streams import sha256

# 4: the events of a stream are in NNN.response.sse.jsonl (it was NNN.response.events.jsonl)
FORMAT_VERSION = 4
# The only recorded headers a replay carries (docs/PLAN.md, "Replay rules").
REPLAYED_HEADERS = ("content-type", "anthropic-version", "anthropic-beta")
# Where tools/replay_autonomous and tools/replay_verbatim store what they sent. The second name of
# each pair is the one in use before 2026-12-04; such directories are still read, never written.
AUTONOMOUS_DIRS = ("replay_autonomous", "session")
VERBATIM_DIRS = ("replay_verbatim", "replay")
# Where tools/run_case stores what claude -p printed in each step; "steps" in recordings made
# before 2026-12-07, still read, never written.
CLI_OUTPUT_DIRS = ("cli_output", "steps")
# model_role of a manifest written before 2026-12-07 -> the role it names now
OLD_MODEL_ROLES = {"dev": "dev-model", "confirm": "confirm-model"}


class ExtractError(Exception):
    pass


class RunDirError(Exception):
    pass


def load_manifest(run_dir: Path) -> dict | None:
    path = run_dir / "manifest.json"
    return json.loads(path.read_text()) if path.is_file() else None


def model_role(manifest: dict | None) -> str | None:
    """The model role a manifest names, in today's spelling."""
    role = (manifest or {}).get("model_role")
    return OLD_MODEL_ROLES.get(role, role)


def cli_output_dir(run_dir: Path) -> Path | None:
    """The directory that holds the CLI output of the steps, None if the run has none."""
    found = [run_dir / name for name in CLI_OUTPUT_DIRS if (run_dir / name).is_dir()]
    if len(found) > 1:
        raise RunDirError(f"{run_dir} holds both {CLI_OUTPUT_DIRS[0]}/ and {CLI_OUTPUT_DIRS[1]}/: the CLI output "
                          f"of a run is in one of them")
    return found[0] if found else None


def load_index(run_dir: Path) -> tuple[dict, str]:
    """extract/index.json and the sha256 of its bytes; ExtractError if absent or of another format."""
    path = run_dir / "extract" / "index.json"
    try:
        raw = path.read_bytes()
    except OSError:
        raise ExtractError(f"{path} not found: run tools/extract first") from None
    try:
        index = json.loads(raw)
    except ValueError:
        raise ExtractError(f"{path} is not valid JSON: run tools/extract again") from None
    version = index.get("format_version") if isinstance(index, dict) else None
    if version != FORMAT_VERSION:
        older = version is None or (type(version) is int and version < FORMAT_VERSION)
        raise ExtractError(f"{path} has format_version {version!r}, this tool reads {FORMAT_VERSION}"
                           + (": run tools/extract again" if older else ""))
    return index, sha256(raw)


# what --force of the replay tools and tools/compare_replay overrides: these states of verify, nothing else
FORCEABLE = ("missing", "failed", "out of date")


def verify_state(run_dir: Path, index_sha256: str) -> dict:
    """What tools/verify says about the extract that is present. "state" is "passed" (no FAIL, and
    on this very index.json), "missing" (no verify.json), "failed" (with "failed_rows"), "out of
    date" (it judged another index.json) or "unreadable" (with "why")."""
    path = run_dir / "verify.json"
    if not path.is_file():
        return {"state": "missing"}
    try:
        result = json.loads(path.read_text())
        statuses = {check["id"]: check["status"] for check in result["checks"]}
    except (ValueError, KeyError, TypeError):
        return {"state": "unreadable", "why": f"{path} is not readable: run tools/verify again"}
    failed = [check for check, status in statuses.items() if status == "FAIL"]
    if failed:
        return {"state": "failed", "failed_rows": failed}
    if not statuses or set(statuses.values()) - {"PASS", "SKIP"}:
        return {"state": "unreadable",
                "why": f"{path} has no rows or a row that is neither PASS, FAIL nor SKIP: run tools/verify again"}
    if result.get("index_sha256") != index_sha256:
        return {"state": "out of date"}
    return {"state": "passed"}


def verify_text(state: dict) -> str:
    """One clause that says why verify does not stand behind the extract."""
    return {"missing": "verify has not been run on this recording",
            "failed": f"verify failed on this recording (FAIL in {', '.join(state.get('failed_rows', []))})",
            "out of date": "verify is out of date: it judged another extract/index.json than the one present",
            "unreadable": state.get("why", "")}[state["state"]]


def not_verified(state: dict, tool: str, verb: str, anyway: str) -> str:
    """The refusal of a tool that needs a verified extract; for a state --force overrides it names the flag."""
    way_out = f" Run {tool} --force to {anyway} anyway." if state["state"] in FORCEABLE else ""
    return f"cannot {verb}: {verify_text(state)}.{way_out}"


def read_extract_file(run_dir: Path, entry: dict, name: str, sha_key: str) -> bytes:
    """A file of one record, checked against the sha256 that index.json holds for it."""
    file_name, expected = entry["files"].get(name), entry.get(sha_key)
    if not file_name or not expected:
        raise ExtractError(f"record {entry['record']} has no {name} file in the extract")
    try:
        data = (run_dir / "extract" / file_name).read_bytes()
    except OSError:
        raise ExtractError(f"extract/{file_name} is missing") from None
    if sha256(data) != expected:
        raise ExtractError(f"extract/{file_name} does not match the sha256 in index.json")
    return data


def main_chains(index: dict) -> list[dict]:
    return [chain for chain in index["chains"] if chain["request_class"] == "main" and chain["agent_id"] is None]
