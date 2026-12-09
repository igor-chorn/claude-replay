"""What the replay tools stored in a run directory, read back: the attempts of tools/replay_verbatim
and the sessions of tools/replay_autonomous, each response analysed.

One reader for the tools that look at stored replays: tools/compare_replay judges them, tools/show
prints them. Nothing here reads the dump or imports mitmproxy.
"""

import json
from pathlib import Path

from extracted import AUTONOMOUS_DIRS, VERBATIM_DIRS
from streams import analyse_response, sha256


def stored_files(run_dir: Path, names: tuple[str, str], pattern: str) -> list[Path]:
    """The files of that pattern under the directory a replay tool writes now and under the one
    written before 2026-12-04, the older first."""
    return [path for name in reversed(names) for path in sorted((run_dir / name).glob(pattern))]


def load_attempts(run_dir: Path) -> tuple[list[dict], list[str]]:
    """Every stored attempt with its response analysed, ordered by record and attempt."""
    attempts, problems, seen = [], [], set()
    for path in stored_files(run_dir, VERBATIM_DIRS, "*/*/attempt.json"):
        where = path.parent.relative_to(run_dir)
        try:
            meta = json.loads(path.read_text())
            changes = meta.get("adaptation_changes") or []
            entry = {"record": meta["record"], "attempt": meta["attempt"], "mutation": meta["mutation"],
                     "adaptation": meta.get("adaptation"), "adaptation_steps": [change["step"] for change in changes],
                     "forced": bool(meta.get("forced")), "verify": meta.get("verify"),
                     "body_sha256": meta["request"]["body_sha256"], "status": None, "analysis": None,
                     "errors": [], "transport_error": meta.get("error"),
                     "age": meta.get("recording_age_seconds"), "header_names": set(), "dir": path.parent}
            response = meta["response"]
        except (ValueError, KeyError, TypeError):
            problems.append(f"{where}: attempt.json is not readable")
            continue
        if (entry["record"], entry["attempt"]) in seen:
            problems.append(f"{where}: attempt {entry['attempt']} of record {entry['record']} is stored twice")
            continue
        seen.add((entry["record"], entry["attempt"]))
        read_response(path, response, entry)
        attempts.append(entry)
    return sorted(attempts, key=lambda entry: (entry["record"], entry["attempt"])), problems


def read_response(meta_path: Path, response: dict | None, entry: dict) -> None:
    """Fill status, header names, raw body and analysis of a stored response into `entry`."""
    if response is None:
        return
    entry["status"] = response["status"]
    entry["header_names"] = {name.lower() for name, _ in response["headers"]}
    body_path = meta_path.parent / response["body_file"]
    raw = body_path.read_bytes() if body_path.is_file() else None
    if raw is None or sha256(raw) != response["body_sha256"]:
        entry["errors"].append(f"response.body is missing or does not match the sha256 in {meta_path.name}")
    else:
        headers = {name.lower(): value for name, value in response["headers"]}
        entry["raw"] = raw
        entry["analysis"] = analyse_response(response["status"], headers.get("content-type", ""),
                                             headers.get("content-encoding", ""), raw)


def load_sessions(run_dir: Path) -> tuple[list[dict], list[str]]:
    """Every stored session with its requests and their responses analysed, in order."""
    found, problems = [], []
    for path in stored_files(run_dir, AUTONOMOUS_DIRS, "*/session.json"):
        where = path.parent.relative_to(run_dir)
        try:
            summary = json.loads(path.read_text())
            one = {"session": summary["session"], "mutation": summary["mutation"],
                   "adaptation": summary.get("adaptation"), "forced": bool(summary.get("forced")),
                   "verify": summary.get("verify"), "summary": summary, "requests": [], "dir": path.parent}
        except (ValueError, KeyError, TypeError):
            problems.append(f"{where}: session.json is not readable")
            continue
        if any(other["session"] == one["session"] for other in found):
            problems.append(f"{where}: session {one['session']} is stored twice")
            continue
        for request_path in sorted(path.parent.glob("*/request.json")):
            try:
                meta = json.loads(request_path.read_text())
                changes = meta.get("adaptation_changes") or []
                entry = {"request": meta["number"], "record": meta["place"]["record"], "step": meta["place"]["step"],
                         "kind": meta["place"]["kind"], "sent": meta["sent"], "repeat_of": meta.get("repeat_of"),
                         "mutation": meta["mutation"], "adaptation": meta.get("adaptation"),
                         "adaptation_steps": [change["step"] for change in changes],
                         "body_sha256": meta["request"]["body_sha256"],
                         "undamaged_body_sha256": meta["request"]["undamaged_body_sha256"],
                         "check_problems": meta["check"]["problems"],
                         "own_equal_recorded": meta["check"].get("own_answers_equal_to_a_recorded_answer", 0),
                         "status": None, "analysis": None, "errors": [], "transport_error": meta.get("error"),
                         "age": meta.get("recording_age_seconds"), "header_names": set(),
                         "dir": request_path.parent}
                response = meta["response"]
            except (ValueError, KeyError, TypeError):
                problems.append(f"{request_path.parent.relative_to(run_dir)}: request.json is not readable")
                continue
            read_response(request_path, response, entry)
            one["requests"].append(entry)
        found.append(one)
    return sorted(found, key=lambda one: one["session"]), problems
