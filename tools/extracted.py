"""The JSON side of a run directory: manifest.json, extract/index.json and its files, verify.json.

From tools/extract on, these files are the interface between the stages
(docs/PLAN.md, "Pipeline"). Nothing here reads flows.mitm or imports mitmproxy.
"""

import json
from pathlib import Path

from streams import sha256

FORMAT_VERSION = 2
# The only recorded headers a replay carries (docs/PLAN.md, "Replay rules").
REPLAYED_HEADERS = ("content-type", "anthropic-version", "anthropic-beta")
# Where tools/replay stores what it sent: --autonomous and --verbatim. The second name of each pair
# is the one it used before 2026-12-04; such directories are still read, never written.
AUTONOMOUS_DIRS = ("replay_autonomous", "session")
VERBATIM_DIRS = ("replay_verbatim", "replay")


class ExtractError(Exception):
    pass


def load_manifest(run_dir: Path) -> dict | None:
    path = run_dir / "manifest.json"
    return json.loads(path.read_text()) if path.is_file() else None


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


def verify_problem(run_dir: Path, index_sha256: str) -> str | None:
    """Why the extract cannot be trusted, or None: verify passed, and on this very index.json."""
    path = run_dir / "verify.json"
    if not path.is_file():
        return f"{path} not found: run tools/verify first"
    try:
        result = json.loads(path.read_text())
        statuses = {check["id"]: check["status"] for check in result["checks"]}
    except (ValueError, KeyError, TypeError):
        return f"{path} is not readable: run tools/verify again"
    failed = [check for check, status in statuses.items() if status == "FAIL"]
    if failed:
        return f"verify did not pass on this recording: FAIL in {', '.join(failed)}"
    if not statuses or set(statuses.values()) - {"PASS", "SKIP"}:
        return f"{path} has no rows or a row that is neither PASS, FAIL nor SKIP: run tools/verify again"
    if result.get("index_sha256") != index_sha256:
        return "verify judged another extract/index.json than the one present: run tools/verify again"
    return None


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
