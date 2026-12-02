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
    assert [c for c in catalog.cases if c.startswith("A")] == ["A1", "A2", "A3", "A4", "A5"]
    assert {name: s.cases for name, s in catalog.scenarios.items() if name.startswith("A")} == {
        "A1-A2": ["A1", "A2"],
        "A1-A5": ["A1", "A2", "A3", "A4", "A5"],
    }
    assert (catalog.categories["A"].fixture, catalog.categories["A"].claude_args) == (None, [])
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


# ---- category-level fixture and claude_args ---------------------------------------

WITH_EXTRAS = GOOD.replace('title = "Test category"',
                           'title = "Test category"\nfixture = "small"\nclaude_args = ["--allowedTools", "Bash,Read"]')
RESERVED = {"-p", "--model", "--resume", "--safe-mode", "--output-format", "--verbose"}
FIXTURE = '''\
[[files]]
path = "a/b/big.bin"
size = 70000

[[files]]
path = "empty.txt"
size = 0
'''


def test_real_category_c_names_a_fixture_and_claude_args():
    catalog = cases.load(REPO / "cases")
    category, scenario, members = catalog.resolve("C1-C5")
    assert (category.id, scenario, [c.id for c in members]) == ("C", "C1-C5", ["C1", "C2", "C3", "C4", "C5"])
    assert category.fixture == "C" and category.claude_args[0] == "--allowedTools"
    fixture = cases.load_fixture(REPO / "fixtures", category.fixture)
    assert len(fixture.files) == 16 and len({size for _, size in fixture.files}) == 16
    assert all(not path.startswith("/") and ".." not in path.split("/") for path, _ in fixture.files)


def test_category_may_name_a_fixture_and_claude_args(tmp_path):
    catalog = load(tmp_path, T=WITH_EXTRAS)
    category = catalog.categories["T"]
    assert (category.fixture, category.claude_args) == ("small", ["--allowedTools", "Bash,Read"])
    text = cases.listing(catalog)
    assert "  fixture: small" in text and "  claude args: --allowedTools Bash,Read" in text


@pytest.mark.parametrize("line, key", [
    ('fixture = ""', "category.fixture"),
    ('fixture = "../other"', "category.fixture"),
    ('fixture = "a/b"', "category.fixture"),
    ('fixture = 3', "category.fixture"),
    ('claude_args = "--allowedTools Bash"', "category.claude_args"),
    ('claude_args = ["--allowedTools", 3]', "category.claude_args"),
    ('claude_args = ["--allowedTools", ""]', "category.claude_args"),
])
def test_fixture_and_claude_args_must_be_well_formed(tmp_path, line, key):
    with pytest.raises(cases.CasesError) as error:
        load(tmp_path, T=GOOD.replace('title = "Test category"', 'title = "Test category"\n' + line))
    assert str(error.value).startswith(f"{tmp_path / 'T.toml'}: {key}:")


@pytest.mark.parametrize("flag", ["-p", "--model", "--model=claude-x-1", "--resume", "--safe-mode", "--output-format",
                                  "--verbose"])
def test_a_flag_that_run_case_sets_is_refused_in_claude_args(tmp_path, flag):
    text = GOOD.replace('title = "Test category"', f'title = "Test category"\nclaude_args = ["--allowedTools", "Bash", "{flag}"]')
    (tmp_path / "T.toml").write_text(text)
    with pytest.raises(cases.CasesError) as error:
        cases.load(tmp_path, RESERVED)
    assert str(error.value) == (f"{tmp_path / 'T.toml'}: category.claude_args: {flag.split('=')[0]} is set by "
                                f"run_case itself and cannot be given here")
    # the flags come from the caller: without them the file loads
    assert cases.load(tmp_path).categories["T"].claude_args[-1] == flag


def test_scenario_across_categories_needs_the_same_fixture_and_claude_args(tmp_path):
    mixed = OTHER.replace('cases = ["U1", "U2"]', 'cases = ["T1", "U2"]')
    same = mixed.replace('title = "Test category"',
                         'title = "Test category"\nfixture = "small"\nclaude_args = ["--allowedTools", "Bash,Read"]')
    assert load(tmp_path, T=WITH_EXTRAS, U=same).resolve("U1-U2")[0].id == "U"
    for other in (mixed,
                  same.replace('fixture = "small"', 'fixture = "large"'),
                  same.replace('"Bash,Read"', '"Bash"')):
        with pytest.raises(cases.CasesError) as error:
            load(tmp_path, T=WITH_EXTRAS, U=other)
        assert str(error.value) == (f"{tmp_path / 'U.toml'}: scenarios.U1-U2.cases: case T1 is of category T, whose "
                                    f"fixture or claude_args differ from those of category U")


def fixture_file(tmp_path, text=FIXTURE):
    (tmp_path / "small.toml").write_text(text)
    return cases.load_fixture(tmp_path, "small")


def test_fixture_lists_paths_and_sizes(tmp_path):
    fixture = fixture_file(tmp_path)
    assert fixture.files == [("a/b/big.bin", 70000), ("empty.txt", 0)]
    assert (fixture.name, fixture.file) == ("small", tmp_path / "small.toml") and len(fixture.sha256) == 64


@pytest.mark.parametrize("old, new, key", [
    ('path = "empty.txt"', 'path = "/etc/empty.txt"', "files[1].path"),
    ('path = "empty.txt"', 'path = "../empty.txt"', "files[1].path"),
    ('path = "empty.txt"', 'path = "a/../empty.txt"', "files[1].path"),
    ('path = "empty.txt"', 'path = "a//empty.txt"', "files[1].path"),
    ('path = "empty.txt"', 'path = "./empty.txt"', "files[1].path"),
    ('path = "empty.txt"', 'path = "dir/"', "files[1].path"),
    ('path = "empty.txt"', 'path = ""', "files[1].path"),
    ('path = "empty.txt"', 'path = "a/b/big.bin"', "files[1].path"),
    ('path = "empty.txt"', 'path = "a/b"', "files[1].path"),
    ('path = "empty.txt"', 'path = "a/b/big.bin/inside"', "files[1].path"),
    ('size = 0', 'size = -1', "files[1].size"),
    ('size = 0', 'size = "0"', "files[1].size"),
    ('size = 0', 'size = 1.5', "files[1].size"),
    ('size = 0', 'size = true', "files[1].size"),
    ('size = 0\n', '', "files[1].size"),
    ('size = 0', 'size = 0\nmode = "600"', "files[1].mode"),
    ('[[files]]\npath = "a/b/big.bin"', 'title = "x"\n\n[[files]]\npath = "a/b/big.bin"', "title"),
])
def test_each_fixture_rule_names_file_and_key(tmp_path, old, new, key):
    assert old in FIXTURE
    with pytest.raises(cases.CasesError) as error:
        fixture_file(tmp_path, FIXTURE.replace(old, new))
    assert str(error.value).startswith(f"{tmp_path / 'small.toml'}: {key}:")


def test_fixture_file_must_exist_and_list_files(tmp_path):
    with pytest.raises(cases.CasesError, match="small.toml: fixture file cannot be read"):
        cases.load_fixture(tmp_path, "small")
    for text in ("", "files = []", 'files = "x"'):
        with pytest.raises(cases.CasesError, match="small.toml: files: must be a non-empty list of tables"):
            fixture_file(tmp_path, text)
