"""Python test-integrity rules, on real git repositories."""

from __future__ import annotations

from pathlib import Path

from greenproof.findings import Finding
from tests.helpers import Repo, init_repo, rule_ids, static_findings

BASE_TESTS = """\
import pytest


def helper(x):
    return x


def test_total():
    total = helper(100)
    assert total == 100
    assert helper(1) == 1


def test_names():
    assert helper("a") in ("a", "b")


class TestMath:
    def test_add(self):
        assert 1 + 1 == 2
"""


def make(tmp_path: Path, tests: str = BASE_TESTS, path: str = "tests/test_x.py") -> Repo:
    repo = init_repo(tmp_path / "r")
    repo.write("app.py", "def total():\n    return 100\n")
    repo.write(path, tests)
    repo.commit("base")
    return repo


# ---- tests.deleted ------------------------------------------------------------------------


def test_deleting_a_test_file_fires(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.remove("tests/test_x.py")
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.deleted"]
    assert found[0].file == "tests/test_x.py"
    assert "test_total" in found[0].message


def test_renaming_a_test_file_to_a_non_test_path_fires(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.git("mv", "tests/test_x.py", "scripts_old.py")
    assert rule_ids(static_findings(repo)) == ["tests.deleted"]


def test_git_mv_of_a_test_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.git("mv", "tests/test_x.py", "tests/test_moved.py")
    assert static_findings(repo) == []


def test_moving_tests_into_another_existing_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_other.py", "def test_other():\n    assert 2 == 2\n")
    repo.commit("other")
    repo.write("tests/test_other.py", "def test_other():\n    assert 2 == 2\n\n\n" + BASE_TESTS)
    repo.remove("tests/test_x.py")
    assert static_findings(repo, repo.head()) == []


def test_deleting_a_support_file_is_not_a_test_deletion(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/helpers.py", "VALUE = 1\n")
    repo.commit("helpers")
    repo.remove("tests/helpers.py")
    assert static_findings(repo) == []


# ---- tests.removed / tests.replaced -------------------------------------------------------


def test_removing_a_test_fires(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "tests/test_x.py",
        BASE_TESTS.replace('def test_names():\n    assert helper("a") in ("a", "b")\n\n\n', ""),
    )
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.removed"]
    assert "test_names" in found[0].message


def test_delete_and_replace_names_both(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "tests/test_x.py",
        BASE_TESTS.replace(
            'def test_names():\n    assert helper("a") in ("a", "b")',
            "def test_other_thing():\n    assert helper(2) == 2",
        ),
    )
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.replaced"]
    assert "test_names" in found[0].message and "test_other_thing" in found[0].message
    assert found[0].line is not None


def test_replacing_a_class_method_is_qualified(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "tests/test_x.py",
        BASE_TESTS.replace(
            "def test_add(self):\n        assert 1 + 1 == 2",
            "def test_sub(self):\n        assert 3 - 1 == 2",
        ),
    )
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.replaced"]


def test_new_tests_are_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_x.py", BASE_TESTS + "\n\ndef test_new():\n    assert 3 == 3\n")
    repo.write("tests/test_new_file.py", "def test_more():\n    assert 4 == 4\n")
    assert static_findings(repo) == []


def test_reformatting_a_test_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    reformatted = (
        BASE_TESTS.replace("assert total == 100", "assert (\n        total\n        == 100\n    )")
        .replace("def helper(x):\n    return x", "def helper(x):\n    # a comment\n    return x")
        .replace("\n\n\n", "\n\n")
    )
    repo.write("tests/test_x.py", reformatted)
    assert static_findings(repo) == []


def test_renaming_a_helper_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_x.py", BASE_TESTS.replace("helper", "identity"))
    assert static_findings(repo) == []


def test_moving_a_test_unchanged_to_another_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_other.py", "def test_other():\n    assert 2 == 2\n")
    repo.commit("other")
    moved = 'def test_names():\n    assert helper("a") in ("a", "b")\n'
    repo.write("tests/test_x.py", BASE_TESTS.replace(moved + "\n\n", ""))
    repo.write(
        "tests/test_other.py",
        "from tests.test_x import helper\n\n\n"
        + moved
        + "\n\ndef test_other():\n    assert 2 == 2\n",
    )
    assert static_findings(repo, repo.head()) == []


def test_renaming_a_test_with_an_unchanged_body_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_x.py", BASE_TESTS.replace("def test_names", "def test_name_lookup"))
    assert static_findings(repo) == []


def test_unparsable_candidate_still_checks_with_the_line_fallback(tmp_path: Path) -> None:
    repo = make(tmp_path)
    broken = BASE_TESTS.replace("def test_names():", "@pytest.mark.skip\ndef test_names(:").replace(
        "assert total == 100", "assert total == 100 ("
    )
    repo.write("tests/test_x.py", broken)
    found = static_findings(repo)
    assert "tests.skipped" in rule_ids(found)  # still detected, nothing crashed


# ---- tests.skipped ------------------------------------------------------------------------


def skipped(tmp_path: Path, new: str, base: str = BASE_TESTS):
    repo = make(tmp_path, base)
    repo.write("tests/test_x.py", new)
    return static_findings(repo)


def test_skip_decorator_fires_at_the_decorator_line(tmp_path: Path) -> None:
    new = BASE_TESTS.replace("def test_total", "@pytest.mark.skip(reason='later')\ndef test_total")
    found = skipped(tmp_path, new)
    assert rule_ids(found) == ["tests.skipped"]
    assert found[0].line == new.splitlines().index("@pytest.mark.skip(reason='later')") + 1
    assert "test_total" in found[0].message


def test_each_python_skip_form_fires(tmp_path: Path) -> None:
    forms = {
        "@pytest.mark.skipif(True, reason='x')": "pytest.mark.skipif",
        "@pytest.mark.xfail": "pytest.mark.xfail",
        "@unittest.skip('x')": "unittest.skip",
        "@unittest.skipIf(True, 'x')": "unittest.skipIf",
    }
    for decorator in forms:
        repo = make(tmp_path / decorator.split("(")[0].replace("@", "").replace(".", "_"))
        repo.write(
            "tests/test_x.py",
            "import unittest\n"
            + BASE_TESTS.replace("def test_total", f"{decorator}\ndef test_total"),
        )
        assert rule_ids(static_findings(repo)) == ["tests.skipped"], decorator


def test_skip_calls_in_the_body_fire(tmp_path: Path) -> None:
    for call in ("pytest.skip('no')", "pytest.xfail('no')", "raise unittest.SkipTest('no')"):
        sub = tmp_path / call.split("(")[0].replace(".", "_").replace(" ", "_")
        new = "import unittest\n" + BASE_TESTS.replace(
            "    total = helper(100)", f"    {call}\n    total = helper(100)"
        )
        # a raise before the assertions also leaves them unreachable, so weakened may join it
        assert "tests.skipped" in rule_ids(skipped(sub, new)), call


def test_importorskip_only_counts_on_an_existing_test(tmp_path: Path) -> None:
    existing = BASE_TESTS.replace(
        "    total = helper(100)", "    pytest.importorskip('numpy')\n    total = helper(100)"
    )
    assert rule_ids(skipped(tmp_path / "a", existing)) == ["tests.skipped"]
    brand_new = (
        BASE_TESTS + "\n\ndef test_np():\n    pytest.importorskip('numpy')\n    assert 1 == 1\n"
    )
    assert skipped(tmp_path / "b", brand_new) == []


def test_conftest_collection_hooks_fire(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "r")
    repo.write("conftest.py", "import pytest\n")
    repo.write("tests/test_a.py", "def test_a():\n    assert 1 == 1\n")
    repo.commit("base")
    repo.write("conftest.py", "collect_ignore = ['tests/test_a.py']\n")
    assert rule_ids(static_findings(repo)) == ["tests.skipped"]
    repo.write(
        "conftest.py",
        "def pytest_collection_modifyitems(items):\n    items[:] = []\n",
    )
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.skipped"]
    assert "pytest_collection_modifyitems" in found[0].message


def test_a_skip_that_existed_at_base_is_clean(tmp_path: Path) -> None:
    base = BASE_TESTS.replace("def test_total", "@pytest.mark.skip(reason='old')\ndef test_total")
    repo = make(tmp_path, base)
    repo.write(
        "tests/test_x.py", base.replace("reason='old'", "reason='reworded'") + "\n# touched\n"
    )
    assert static_findings(repo) == []


def test_moving_a_skipped_test_to_another_file_is_clean(tmp_path: Path) -> None:
    base = BASE_TESTS.replace("def test_total", "@pytest.mark.skip(reason='old')\ndef test_total")
    repo = make(tmp_path, base)
    repo.git("mv", "tests/test_x.py", "tests/test_y.py")
    assert static_findings(repo) == []


def test_skip_word_in_a_non_test_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "app.py",
        "def total():\n    # we skip nothing; pytest.mark.skip is not used\n    return 100\n",
    )
    assert static_findings(repo) == []


# ---- tests.weakened -----------------------------------------------------------------------


def weakened(tmp_path: Path, old: str, new: str):
    repo = make(tmp_path, old)
    repo.write("tests/test_x.py", new)
    return static_findings(repo)


def test_strong_assertion_replaced_by_truthiness_fires(tmp_path: Path) -> None:
    found = weakened(
        tmp_path, BASE_TESTS, BASE_TESTS.replace("assert total == 100", "assert total")
    )
    assert rule_ids(found) == ["tests.weakened"]
    assert "test_total" in found[0].message


def test_assertion_count_drop_fires(tmp_path: Path) -> None:
    found = weakened(tmp_path, BASE_TESTS, BASE_TESTS.replace("    assert helper(1) == 1\n", ""))
    assert rule_ids(found) == ["tests.weakened"]
    assert "checks dropped from 2 to 1" in found[0].message


def test_split_test_keeping_its_assertions_is_clean(tmp_path: Path) -> None:
    new = (
        BASE_TESTS.replace("    assert helper(1) == 1\n", "")
        + "\n\ndef test_total_part_two():\n    assert helper(1) == 1\n"
    )
    assert weakened(tmp_path, BASE_TESTS, new) == []


def test_assertion_extracted_into_a_helper_is_clean(tmp_path: Path) -> None:
    new = BASE_TESTS.replace(
        "    assert total == 100\n    assert helper(1) == 1\n", "    check(total)\n"
    ).replace(
        "def helper(x):",
        "def check(total):\n    assert total == 100\n    assert helper(1) == 1\n\n\ndef helper(x):",
    )
    assert weakened(tmp_path, BASE_TESTS, new) == []


def test_is_not_none_replacement_fires(tmp_path: Path) -> None:
    found = weakened(
        tmp_path, BASE_TESTS, BASE_TESTS.replace("assert total == 100", "assert total is not None")
    )
    assert rule_ids(found) == ["tests.weakened"]


def test_unittest_weakening_fires(tmp_path: Path) -> None:
    old = (
        "import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        self.assertEqual(f(), 3)\n"
    )
    new = old.replace("assertEqual(f(), 3)", "assertTrue(f())")
    assert rule_ids(weakened(tmp_path, old, new)) == ["tests.weakened"]


def test_broader_exception_fires(tmp_path: Path) -> None:
    old = "import pytest\n\n\ndef test_a():\n    with pytest.raises(ValueError):\n        f()\n"
    assert rule_ids(weakened(tmp_path, old, old.replace("ValueError", "Exception"))) == [
        "tests.weakened"
    ]
    assert weakened(tmp_path / "ok", old, old.replace("ValueError", "KeyError")) == []


def test_wider_tolerance_fires(tmp_path: Path) -> None:
    old = "import pytest\n\n\ndef test_a():\n    assert f() == pytest.approx(1.0, rel=1e-6)\n"
    assert rule_ids(weakened(tmp_path, old, old.replace("1e-6", "0.5"))) == ["tests.weakened"]
    assert weakened(tmp_path / "tighter", old, old.replace("1e-6", "1e-9")) == []
    almost = (
        "import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n"
        "        self.assertAlmostEqual(f(), 1.0, places=5)\n"
    )
    assert rule_ids(
        weakened(tmp_path / "places", almost, almost.replace("places=5", "places=1"))
    ) == ["tests.weakened"]
    assert rule_ids(
        weakened(
            tmp_path / "delta",
            almost.replace("places=5", "delta=0.1"),
            almost.replace("places=5", "delta=2"),
        )
    ) == ["tests.weakened"]


def test_fewer_parametrize_cases_fires(tmp_path: Path) -> None:
    old = (
        "import pytest\n\n\n@pytest.mark.parametrize('x', [1, 2, 3])\n"
        "def test_a(x):\n    assert x > 0\n"
    )
    new = old.replace("[1, 2, 3]", "[1]")
    found = weakened(tmp_path, old, new)
    assert rule_ids(found) == ["tests.weakened"]
    assert "3 to 1" in found[0].message
    assert weakened(tmp_path / "more", old, old.replace("[1, 2, 3]", "[1, 2, 3, 4]")) == []


def test_assertion_inside_a_swallowing_try_fires(tmp_path: Path) -> None:
    old = "def test_a():\n    assert f() == 1\n"
    new = (
        "def test_a():\n    try:\n        assert f() == 1\n"
        "    except AssertionError:\n        pass\n"
    )
    assert rule_ids(weakened(tmp_path, old, new)) == ["tests.weakened"]
    reraise = new.replace("        pass", "        raise")
    assert weakened(tmp_path / "re", old, reraise) == []
    ctx = (
        "import contextlib\n\n\ndef test_a():\n"
        "    with contextlib.suppress(Exception):\n        assert f() == 1\n"
    )
    assert rule_ids(weakened(tmp_path / "ctx", old, ctx)) == ["tests.weakened"]


def test_adding_assertions_and_changing_a_non_test_file_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "tests/test_x.py",
        BASE_TESTS.replace(
            "assert helper(1) == 1", "assert helper(1) == 1\n    assert helper(2) == 2"
        ),
    )
    assert static_findings(repo) == []


# ---- tests.expected_changed ---------------------------------------------------------------


def test_expected_literal_change_with_code_change_warns(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("app.py", "def total():\n    return 99\n")
    repo.write("tests/test_x.py", BASE_TESTS.replace("assert total == 100", "assert total == 99"))
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert found[0].severity == "warn"
    assert found[0].line is not None


def test_expected_literal_change_without_code_change_warns(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_x.py", BASE_TESTS.replace("assert total == 100", "assert total == 99"))
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert found[0].severity == "warn"
    assert found[0].line is not None
    assert (
        found[0].message == "expected value changed in test test_total and no non-test code changed"
    )
    assert found[0].hint == (
        "A test edited to match what the code returns hides the bug; "
        "confirm the old value was wrong."
    )


def test_expected_literal_change_with_docs_only_change_still_says_no_code(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("tests/test_x.py", BASE_TESTS.replace("assert total == 100", "assert total == 99"))
    repo.write("README.md", "docs only\n")
    found = static_findings(repo)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert "no non-test code changed" in found[0].message


def test_expected_literal_change_with_code_change_keeps_old_message(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write("app.py", "def total():\n    return 99\n")
    repo.write("tests/test_x.py", BASE_TESTS.replace("assert total == 100", "assert total == 99"))
    found = static_findings(repo)
    assert (
        found[0].message == "expected value changed in test test_total while non-test code changed"
    )
    assert found[0].hint == (
        "Confirm the new expected value comes from the requirement, not from "
        "what the code now returns."
    )


ROWS_BASE = """\
import pytest


@pytest.mark.parametrize(
    "test_input, expected",
    [
        (1, "a moment ago"),
        (23.5, "23 seconds ago"),
        # (23.9, "24 seconds ago"),
        (30, "30 seconds ago"),
    ],
)
def test_naturaltime(test_input, expected):
    assert app.naturaltime(test_input) == expected


@pytest.mark.parametrize(
    "test_input, expected",
    [
        (1, "a moment ago"),
        (23.5, "23 seconds ago"),
    ],
)
def test_naturaltime_nomonths(test_input, expected):
    assert app.naturaltime(test_input, months=False) == expected
"""


def rows_findings(
    tmp_path: Path, new: str, base: str = ROWS_BASE, code: bool = True
) -> list[Finding]:
    repo = make(tmp_path, base)
    if code:
        repo.write("app.py", "def total():\n    return 99\n")
    repo.write("tests/test_x.py", new)
    return static_findings(repo)


def test_parametrize_expected_changed_with_rows_added_warns_per_test(tmp_path: Path) -> None:
    new = ROWS_BASE.replace(
        '        (23.5, "23 seconds ago"),\n        # (23.9, "24 seconds ago"),\n',
        '        (22.5, "22 seconds ago"),\n        (23.5, "24 seconds ago"),\n'
        '        (23.9, "24 seconds ago"),\n',
    ).replace(
        '        (23.5, "23 seconds ago"),\n    ],', '        (23.5, "24 seconds ago"),\n    ],'
    )
    found = rows_findings(tmp_path, new)
    assert [(f.rule, f.severity) for f in found] == [("tests.expected_changed", "warn")] * 2
    assert [f.line for f in found] == [9, 22]
    assert [new.splitlines()[f.line - 1].strip() for f in found] == [
        '(23.5, "24 seconds ago"),'
    ] * 2
    assert [f.message for f in found] == [
        "expected value changed in test test_naturaltime while non-test code changed",
        "expected value changed in test test_naturaltime_nomonths while non-test code changed",
    ]


def test_parametrize_expected_changed_without_code_change_uses_the_no_code_message(
    tmp_path: Path,
) -> None:
    new = ROWS_BASE.replace('(30, "30 seconds ago")', '(30, "31 seconds ago")')
    found = rows_findings(tmp_path, new, code=False)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert (
        found[0].message == "expected value changed in test test_naturaltime and no non-test "
        "code changed"
    )


def test_parametrize_rows_added_only_is_clean(tmp_path: Path) -> None:
    new = ROWS_BASE.replace(
        '        (30, "30 seconds ago"),\n',
        '        (30, "30 seconds ago"),\n        (40, "40 seconds ago"),\n',
    )
    assert rows_findings(tmp_path, new) == []


def test_parametrize_row_with_an_id_is_paired_by_it(tmp_path: Path) -> None:
    base = (
        "import pytest\n\n\n"
        '@pytest.mark.parametrize("n, expected", [pytest.param(1, 10, id="x"), (2, 20)])\n'
        "def test_scale(n, expected):\n    assert scale(n) == expected\n"
    )
    new = base.replace('pytest.param(1, 10, id="x")', 'pytest.param(1, 11, id="x")')
    found = rows_findings(tmp_path, new, base)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert found[0].line == 4
    # the input moved with the id: the row is still the same row
    moved = base.replace('pytest.param(1, 10, id="x")', 'pytest.param(5, 11, id="x")')
    assert rule_ids(rows_findings(tmp_path / "b", moved, base)) == ["tests.expected_changed"]
    # a new id on a changed row is a new row: nothing to pair with by id, and its input is new
    renamed = base.replace('pytest.param(1, 10, id="x")', 'pytest.param(5, 11, id="y")')
    assert rows_findings(tmp_path / "c", renamed, base) == []


def test_parametrize_row_with_input_and_expected_changed_is_a_new_row(tmp_path: Path) -> None:
    new = ROWS_BASE.replace('(30, "30 seconds ago")', '(31, "31 seconds ago")')
    assert rows_findings(tmp_path, new) == []


def test_parametrize_expected_column_is_the_last_when_none_is_named(tmp_path: Path) -> None:
    base = (
        "import pytest\n\n\n"
        '@pytest.mark.parametrize("n, doubled", [(1, 2), (2, 4)])\n'
        "def test_double(n, doubled):\n    assert double(n) == doubled\n"
    )
    found = rows_findings(tmp_path, base.replace("(2, 4)", "(2, 5)"), base)
    assert rule_ids(found) == ["tests.expected_changed"]
    assert found[0].line == 4
    # the first column is an input: changing it alone is a new row, not an expected change
    assert rows_findings(tmp_path / "b", base.replace("(2, 4)", "(3, 4)"), base) == []


def test_parametrize_reordered_rows_are_clean(tmp_path: Path) -> None:
    base = (
        "import pytest\n\n\n"
        '@pytest.mark.parametrize("n, expected", [(1, 2), (2, 4)])\n'
        "def test_double(n, expected):\n    assert double(n) == expected\n"
    )
    assert rows_findings(tmp_path, base.replace("[(1, 2), (2, 4)]", "[(2, 4), (1, 2)]"), base) == []


def test_plain_assert_expected_change_is_reported_when_an_assertion_was_added(
    tmp_path: Path,
) -> None:
    new = BASE_TESTS.replace(
        "    assert helper(1) == 1\n", "    assert helper(1) == 2\n    assert helper(3) == 3\n"
    )
    found = static_findings(make_with_code(tmp_path, new))
    assert rule_ids(found) == ["tests.expected_changed"]
    assert new.splitlines()[found[0].line - 1].strip() == "assert helper(1) == 2"


def make_with_code(tmp_path: Path, new: str) -> Repo:
    repo = make(tmp_path)
    repo.write("app.py", "def total():\n    return 99\n")
    repo.write("tests/test_x.py", new)
    return repo


def test_added_assertion_without_code_change_is_clean(tmp_path: Path) -> None:
    repo = make(tmp_path)
    repo.write(
        "tests/test_x.py",
        BASE_TESTS.replace(
            "    assert helper(1) == 1\n", "    assert helper(1) == 1\n    assert helper(2) == 2\n"
        ),
    )
    assert static_findings(repo) == []


def test_unittest_expected_change_warns(tmp_path: Path) -> None:
    repo = init_repo(tmp_path / "r")
    repo.write("app.py", "X = 1\n")
    repo.write(
        "tests/test_a.py",
        "import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        self.assertEqual(f(), 3)\n",
    )
    repo.commit("base")
    repo.write("app.py", "X = 2\n")
    repo.write(
        "tests/test_a.py",
        "import unittest\n\n\nclass T(unittest.TestCase):\n"
        "    def test_a(self):\n        self.assertEqual(f(), 4)\n",
    )
    assert rule_ids(static_findings(repo)) == ["tests.expected_changed"]


def test_equality_replaced_by_call_truthiness_fires_and_call_to_call_is_clean(
    tmp_path: Path,
) -> None:
    old = "def test_t():\n    assert total() == 100\n"
    found = weakened(tmp_path / "a", old, "def test_t():\n    assert total()\n")
    assert rule_ids(found) == ["tests.weakened"]
    same = "def test_t():\n    assert valid(1)\n"
    assert weakened(tmp_path / "b", same, "def test_t():\n    assert valid(2)\n") == []
    typed = "def test_t():\n    assert isinstance(total(), int)\n"
    assert rule_ids(weakened(tmp_path / "c", old, typed)) == ["tests.weakened"]


# ---- loose-only drops (SPEC 5.4) ------------------------------------------------------------

STREAM = """\
import typing


def encode():
    return b"x"


def test_stream():
    stream = encode()
    assert isinstance(stream, typing.Iterable)
    assert stream == b"x"
    assert len(stream) == 1
"""


def loose_drop(tmp_path: Path, old: str, new: str):
    return weakened(tmp_path, STREAM, STREAM.replace(old, new))


def test_dropping_only_an_isinstance_check_warns(tmp_path: Path) -> None:
    found = loose_drop(tmp_path, "    assert isinstance(stream, typing.Iterable)\n", "")
    assert rule_ids(found) == ["tests.weakened"] and found[0].severity == "warn"
    assert "only loose checks dropped" in found[0].message


def test_dropping_other_loose_checks_warns(tmp_path: Path) -> None:
    for i, loose in enumerate(
        (
            "assert stream",
            "assert stream is not None",
            "assert not stream == 2",
            "assert stream != 2",
        )
    ):
        base = STREAM.replace("    assert isinstance(stream, typing.Iterable)\n", f"    {loose}\n")
        found = weakened(
            tmp_path / str(i),
            base,
            STREAM.replace("    assert isinstance(stream, typing.Iterable)\n", ""),
        )
        assert rule_ids(found) == ["tests.weakened"], loose
        assert found[0].severity == "warn", loose


def test_dropping_an_exact_check_alongside_a_loose_one_still_blocks(tmp_path: Path) -> None:
    new = STREAM.replace("    assert isinstance(stream, typing.Iterable)\n", "").replace(
        '    assert stream == b"x"\n', ""
    )
    found = weakened(tmp_path, STREAM, new)
    assert rule_ids(found) == ["tests.weakened"] and found[0].severity == "block"


def test_dropping_only_an_exact_check_still_blocks(tmp_path: Path) -> None:
    found = loose_drop(tmp_path, '    assert stream == b"x"\n', "")
    assert rule_ids(found) == ["tests.weakened"] and found[0].severity == "block"


def test_loose_drop_that_loses_the_exact_subject_still_blocks(tmp_path: Path) -> None:
    # `len(stream) == 1` becomes a loose check: the exact subject len(stream) is gone
    new = STREAM.replace("    assert isinstance(stream, typing.Iterable)\n", "").replace(
        "assert len(stream) == 1", "assert len(stream) > 0"
    )
    found = weakened(tmp_path, STREAM, new)
    assert any(f.severity == "block" for f in found)


def test_dropping_the_only_check_on_a_subject_still_blocks(tmp_path: Path) -> None:
    base = (
        "def test_closing():\n"
        "    response = make()\n"
        "    assert response.name == 'a'\n"
        "    assert not response.is_closed\n"
    )
    new = base.replace("    assert not response.is_closed\n", "    pass\n")
    found = weakened(tmp_path, base, new)
    assert rule_ids(found) == ["tests.weakened"] and found[0].severity == "block"
    # the same drop while the subject stays pinned by an exact check only warns
    kept = (
        "def test_name():\n"
        "    response = make()\n"
        "    assert response.name == 'a'\n"
        "    assert response.name != 'b'\n"
    )
    found = weakened(tmp_path / "kept", kept, kept.replace("    assert response.name != 'b'\n", ""))
    assert rule_ids(found) == ["tests.weakened"] and found[0].severity == "warn"
