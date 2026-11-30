"""Cases and scenarios from cases/<category>.toml.

Category = a kind of interaction (A, B, ...). Case = one prompt (A1, A2, ...).
Scenario = several cases run as one session (A1-A5).

All files of the directory are loaded and validated together; the first
violation raises CasesError naming the file and the key.
"""

import hashlib
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TOP_KEYS = {"category", "cases", "scenarios"}
CATEGORY_KEYS = {"id", "title"}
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
    cases: list[str] = field(default_factory=list)
    scenarios: list[str] = field(default_factory=list)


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


def load(directory: Path) -> Catalog:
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

        info = _table(data["category"], path, "category", CATEGORY_KEYS, CATEGORY_KEYS)
        cat_id = _text(info["id"], path, "category.id")
        _text(info["title"], path, "category.title")
        if not re.fullmatch(r"[A-Z]+", cat_id):
            raise CasesError(f"{path}: category.id: must be capital letters, got {cat_id!r}")
        if cat_id != path.stem:
            raise CasesError(f"{path}: category.id: {cat_id!r} does not match the file name")
        category = Category(cat_id, info["title"], path, hashlib.sha256(raw).hexdigest())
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
        for member in scenario.cases:
            if member not in catalog.cases:
                raise CasesError(f"{scenario.file}: {key}.cases: unknown case {member!r}")
    return catalog


def listing(catalog: Catalog) -> str:
    lines = []
    for category in catalog.categories.values():
        lines.append(f"Category {category.id} — {category.title} ({category.file.name})")
        lines.append("  cases:")
        lines += [f"    {c:<6} {catalog.cases[c].looks_at}" for c in category.cases]
        lines.append("  scenarios:")
        lines += [f"    {s:<6} {' '.join(catalog.scenarios[s].cases)}" for s in category.scenarios]
    return "\n".join(lines)
