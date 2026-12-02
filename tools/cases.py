"""Cases and scenarios from cases/<category>.toml.

Category = a kind of interaction (A, B, ...). Case = one prompt (A1, A2, ...).
Scenario = several cases run as one session (A1-A5).

A category may name a fixture (fixtures/<name>.toml: files to create in the
scratch directory before the first step) and extra claude flags (claude_args);
both apply to every run of a case or scenario of that category.

All files of the directory are loaded and validated together; the first
violation raises CasesError naming the file and the key.
"""

import hashlib
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TOP_KEYS = {"category", "cases", "scenarios"}
CATEGORY_KEYS = {"id", "title", "fixture", "claude_args"}
CATEGORY_REQUIRED = {"id", "title"}
FIXTURE_TOP_KEYS = {"files"}
FIXTURE_FILE_KEYS = {"path", "size"}
CASE_KEYS = {"prompt", "looks_at"}
SCENARIO_KEYS = {"cases"}


class CasesError(Exception):
    pass


@dataclass
class Case:
    id: str
    category: str
    prompt: str
    looks_at: str
    file: Path


@dataclass
class Scenario:
    name: str
    category: str
    cases: list[str]
    file: Path


@dataclass
class Category:
    id: str
    title: str
    file: Path
    sha256: str
    fixture: str | None = None
    claude_args: list[str] = field(default_factory=list)
    cases: list[str] = field(default_factory=list)
    scenarios: list[str] = field(default_factory=list)


@dataclass
class Fixture:
    name: str
    file: Path
    sha256: str
    files: list[tuple[str, int]]


@dataclass
class Catalog:
    categories: dict[str, Category] = field(default_factory=dict)
    cases: dict[str, Case] = field(default_factory=dict)
    scenarios: dict[str, Scenario] = field(default_factory=dict)

    def resolve(self, name: str) -> tuple[Category, str | None, list[Case]]:
        """(category, scenario name or None, cases in order) for a case id or a scenario name."""
        if name in self.cases:
            case = self.cases[name]
            return self.categories[case.category], None, [case]
        if name in self.scenarios:
            scenario = self.scenarios[name]
            return self.categories[scenario.category], name, [self.cases[c] for c in scenario.cases]
        raise CasesError(f"{name}: no such case or scenario (see --list)")


def _table(value, path: Path, key: str, allowed: set[str], required: set[str]) -> dict:
    if not isinstance(value, dict):
        raise CasesError(f"{path}: {key}: must be a table")
    for name in value:
        if name not in allowed:
            raise CasesError(f"{path}: {key}.{name}: unknown key")
    for name in sorted(required - set(value)):
        raise CasesError(f"{path}: {key}.{name}: missing")
    return value


def _text(value, path: Path, key: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise CasesError(f"{path}: {key}: must be a non-empty string without leading or trailing whitespace")
    return value


def load_fixture(directory: Path, name: str) -> Fixture:
    """fixtures/<name>.toml: the files to create in the scratch directory, as (relative path, size)."""
    path = directory / f"{name}.toml"
    try:
        raw = path.read_bytes()
    except OSError:
        raise CasesError(f"{path}: fixture file cannot be read") from None
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise CasesError(f"{path}: {e}") from None
    for key in data:
        if key not in FIXTURE_TOP_KEYS:
            raise CasesError(f"{path}: {key}: unknown key")
    entries = data.get("files")
    if not isinstance(entries, list) or not entries:
        raise CasesError(f"{path}: files: must be a non-empty list of tables")
    files: list[tuple[str, int]] = []
    for n, entry in enumerate(entries):
        key = f"files[{n}]"
        entry = _table(entry, path, key, FIXTURE_FILE_KEYS, FIXTURE_FILE_KEYS)
        name_in, size = _text(entry["path"], path, f"{key}.path"), entry["size"]
        parts = name_in.split("/")
        if name_in.startswith("/") or "\\" in name_in or any(part in ("", ".", "..") for part in parts):
            raise CasesError(f"{path}: {key}.path: must be a relative path without '..', got {name_in!r}")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise CasesError(f"{path}: {key}.size: must be a number of bytes, zero or more")
        for other, _ in files:
            if other == name_in or other.startswith(name_in + "/") or name_in.startswith(other + "/"):
                raise CasesError(f"{path}: {key}.path: {name_in!r} is, or lies under, the file {other!r}")
        files.append((name_in, size))
    return Fixture(name, path, hashlib.sha256(raw).hexdigest(), files)


def load(directory: Path, reserved_flags: frozenset[str] | set[str] = frozenset()) -> Catalog:
    """Every cases file of the directory. `reserved_flags` are the claude flags the caller sets itself:
    a category may not name them in claude_args."""
    catalog = Catalog()
    paths = sorted(directory.glob("*.toml"))
    if not paths:
        raise CasesError(f"{directory}: no *.toml files")
    for path in paths:
        raw = path.read_bytes()
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise CasesError(f"{path}: {e}") from None
        for name in data:
            if name not in TOP_KEYS:
                raise CasesError(f"{path}: {name}: unknown key")
        if "category" not in data:
            raise CasesError(f"{path}: category: missing")

        info = _table(data["category"], path, "category", CATEGORY_KEYS, CATEGORY_REQUIRED)
        cat_id = _text(info["id"], path, "category.id")
        _text(info["title"], path, "category.title")
        if not re.fullmatch(r"[A-Z]+", cat_id):
            raise CasesError(f"{path}: category.id: must be capital letters, got {cat_id!r}")
        if cat_id != path.stem:
            raise CasesError(f"{path}: category.id: {cat_id!r} does not match the file name")
        category = Category(cat_id, info["title"], path, hashlib.sha256(raw).hexdigest())
        if "fixture" in info:
            category.fixture = _text(info["fixture"], path, "category.fixture")
            if not re.fullmatch(r"[A-Za-z0-9_-]+", category.fixture):
                raise CasesError(f"{path}: category.fixture: a fixture is named by letters, digits, '-' and '_'")
        if "claude_args" in info:
            args = info["claude_args"]
            if not isinstance(args, list) or not all(isinstance(a, str) and a for a in args):
                raise CasesError(f"{path}: category.claude_args: must be a list of non-empty strings")
            for arg in args:
                if arg.split("=", 1)[0] in reserved_flags:
                    raise CasesError(f"{path}: category.claude_args: {arg.split('=', 1)[0]} is set by run_case "
                                     f"itself and cannot be given here")
            category.claude_args = list(args)
        catalog.categories[cat_id] = category

        cases = data.get("cases", {})
        if not isinstance(cases, dict):
            raise CasesError(f"{path}: cases: must be a table")
        for case_id, entry in cases.items():
            key = f"cases.{case_id}"
            if not re.fullmatch(re.escape(cat_id) + r"[1-9][0-9]*", case_id):
                raise CasesError(f"{path}: {key}: a case id is {cat_id!r} followed by a positive integer")
            entry = _table(entry, path, key, CASE_KEYS, CASE_KEYS)
            catalog.cases[case_id] = Case(case_id, cat_id, _text(entry["prompt"], path, f"{key}.prompt"),
                                          _text(entry["looks_at"], path, f"{key}.looks_at"), path)
            category.cases.append(case_id)

        scenarios = data.get("scenarios", {})
        if not isinstance(scenarios, dict):
            raise CasesError(f"{path}: scenarios: must be a table")
        for name, entry in scenarios.items():
            key = f"scenarios.{name}"
            entry = _table(entry, path, key, SCENARIO_KEYS, SCENARIO_KEYS)
            members = entry["cases"]
            if not isinstance(members, list) or not all(isinstance(m, str) for m in members):
                raise CasesError(f"{path}: {key}.cases: must be a list of case ids")
            if len(members) < 2:
                raise CasesError(f"{path}: {key}.cases: a scenario lists at least two cases")
            if name in catalog.scenarios:
                raise CasesError(f"{path}: {key}: scenario name already used in {catalog.scenarios[name].file}")
            catalog.scenarios[name] = Scenario(name, cat_id, members, path)
            category.scenarios.append(name)

    # cross-file rules, once every file is in
    for scenario in catalog.scenarios.values():
        key = f"scenarios.{scenario.name}"
        if scenario.name in catalog.cases:
            raise CasesError(f"{scenario.file}: {key}: a scenario name must not equal a case id")
        own = catalog.categories[scenario.category]
        for member in scenario.cases:
            if member not in catalog.cases:
                raise CasesError(f"{scenario.file}: {key}.cases: unknown case {member!r}")
            other = catalog.categories[catalog.cases[member].category]
            if (other.fixture, other.claude_args) != (own.fixture, own.claude_args):
                raise CasesError(f"{scenario.file}: {key}.cases: case {member} is of category {other.id}, whose "
                                 f"fixture or claude_args differ from those of category {own.id}")
    return catalog


def listing(catalog: Catalog) -> str:
    lines = []
    for category in catalog.categories.values():
        lines.append(f"Category {category.id} — {category.title} ({category.file.name})")
        if category.fixture:
            lines.append(f"  fixture: {category.fixture}")
        if category.claude_args:
            lines.append(f"  claude args: {' '.join(category.claude_args)}")
        lines.append("  cases:")
        lines += [f"    {c:<6} {catalog.cases[c].looks_at}" for c in category.cases]
        lines.append("  scenarios:")
        lines += [f"    {s:<6} {' '.join(catalog.scenarios[s].cases)}" for s in category.scenarios]
    return "\n".join(lines)
