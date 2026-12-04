"""The first line of a tool that writes: where its output goes (docs/PLAN.md, "Replay rules")."""

from pathlib import Path


def announce(path: Path, kind: str) -> None:
    """Say `created dir <path>` or `created file <path>`, `updated` if the path is there already.
    To be called before the path is made, with the path as the user spelled the run directory."""
    print(f"{'updated' if path.exists() else 'created'} {kind} {path}", flush=True)
