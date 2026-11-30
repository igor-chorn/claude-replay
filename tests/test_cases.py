import pytest

import cases
from conftest import REPO

GOOD = '''\
[category]
id = "T"
title = "Test category"

[cases.T1]
prompt = "first prompt"
looks_at = "first"

[cases.T2]
prompt = "second prompt"
looks_at = "second"

[scenarios.T1-T2]
cases = ["T1", "T2"]
'''
OTHER = GOOD.replace('"T"', '"U"').replace("T1", "U1").replace("T2", "U2")


def load(tmp_path, **files):
    for name, text in files.items():
        (tmp_path / f"{name}.toml").write_text(text)
    return cases.load(tmp_path)


def test_real_cases_file_loads():
    catalog = cases.load(REPO / "cases")
    assert list(catalog.cases) == ["A1", "A2", "A3", "A4", "A5"]
    assert {name: s.cases for name, s in catalog.scenarios.items()} == {
        "A1-A2": ["A1", "A2"],
        "A1-A5": ["A1", "A2", "A3", "A4", "A5"],
    }
    category, scenario, members = catalog.resolve("A1")
    assert (category.id, scenario, [c.prompt for c in members]) == ("A", None, ["Say hello."])
    category, scenario, members = catalog.resolve("A1-A2")
    assert (scenario, [c.id for c in members]) == ("A1-A2", ["A1", "A2"])
    with pytest.raises(cases.CasesError, match="A9: no such case or scenario"):
        catalog.resolve("A9")


def test_scenario_may_use_cases_of_another_category(tmp_path):
    mixed = OTHER.replace('cases = ["U1", "U2"]', 'cases = ["T1", "U2"]')
    catalog = load(tmp_path, T=GOOD, U=mixed)
    category, scenario, members = catalog.resolve("U1-U2")
    assert (category.id, [c.prompt for c in members]) == ("U", ["first prompt", "second prompt"])


@pytest.mark.parametrize("old, new, key", [
    # only the known keys
    ('[cases.T1]', '[extra]\nx = 1\n\n[cases.T1]', "extra"),
    ('title = "Test category"', 'title = "Test category"\nowner = "x"', "category.owner"),
    ('looks_at = "first"', 'looks_at = "first"\nnote = "x"', "cases.T1.note"),
    ('cases = ["T1", "T2"]', 'cases = ["T1", "T2"]\ntitle = "x"', "scenarios.T1-T2.title"),
    ('title = "Test category"\n', '', "category.title"),
    ('looks_at = "first"\n', '', "cases.T1.looks_at"),
    # case id = category id + positive integer, in the file of that category
    ('[cases.T2]', '[cases.T0]', "cases.T0"),
    ('[cases.T2]', '[cases.X2]', "cases.X2"),
    ('[cases.T2]', '[cases.T2a]', "cases.T2a"),
    ('id = "T"', 'id = "X"', "category.id"),
    # prompt: non-empty string without surrounding whitespace
    ('prompt = "first prompt"', 'prompt = ""', "cases.T1.prompt"),
    ('prompt = "first prompt"', 'prompt = " first prompt"', "cases.T1.prompt"),
    ('prompt = "first prompt"', 'prompt = "first prompt\\n"', "cases.T1.prompt"),
    ('prompt = "first prompt"', 'prompt = 5', "cases.T1.prompt"),
    ('prompt = "first prompt"\n', '', "cases.T1.prompt"),
    # scenario: at least two cases, all of them known
    ('cases = ["T1", "T2"]', 'cases = ["T1"]', "scenarios.T1-T2.cases"),
    ('cases = ["T1", "T2"]', 'cases = ["T1", "T9"]', "scenarios.T1-T2.cases"),
    ('cases = ["T1", "T2"]', 'cases = "T1"', "scenarios.T1-T2.cases"),
    # a scenario name never equals a case id
    ('[scenarios.T1-T2]', '[scenarios.T1]', "scenarios.T1"),
])
def test_each_rule_names_file_and_key(tmp_path, old, new, key):
    assert old in GOOD
    with pytest.raises(cases.CasesError) as error:
        load(tmp_path, T=GOOD.replace(old, new))
    assert str(error.value).startswith(f"{tmp_path / 'T.toml'}: {key}:")


def test_names_are_unique_across_files(tmp_path):
    clash = OTHER.replace("[scenarios.U1-U2]", "[scenarios.T1-T2]")
    with pytest.raises(cases.CasesError) as error:
        load(tmp_path, T=GOOD, U=clash)
    assert str(error.value).startswith(f"{tmp_path / 'U.toml'}: scenarios.T1-T2:")

    # the same case id twice in one file is already invalid TOML
    with pytest.raises(cases.CasesError) as error:
        load(tmp_path, T=GOOD + '\n[cases.T1]\nprompt = "again"\nlooks_at = "x"\n')
    assert str(error.value).startswith(f"{tmp_path / 'T.toml'}:")


def test_listing_names_everything(tmp_path):
    text = cases.listing(load(tmp_path, T=GOOD, U=OTHER))
    for name in ("Category T", "Category U", "T1", "T2", "U1", "U2", "T1-T2", "U1-U2", "first", "second"):
        assert name in text
    assert "first prompt" not in text
