from pathlib import Path

import pytest

from tamirhane.junit import ReportError, parse_junit

FIXTURES = Path(__file__).parent / "fixtures" / "junit"


def test_pytest_report():
    assert parse_junit(FIXTURES / "pytest.xml") == {
        "tests.test_calc::test_add": "pass",
        "tests.test_calc::test_mul": "fail",
        "tests.test_calc::test_param[w²-None]": "pass",
        "tests.test_calc::test_needs_fixture": "error",
        "tests.test_calc::test_skipped": "skip",
        "tests.test_calc::test_expected_failure": "skip",
        "tests.test_broken": "error",
    }


def test_node_report_uses_suite_path_and_numbers_repeated_names():
    assert parse_junit(FIXTURES / "node.xml") == {
        "Tabs > Tabs should pass example 1": "pass",
        "Tabs > Tabs should pass example 2": "pass",
        "Tabs > Tabs should pass example 1 #2": "pass",
        "Tabs > Tabs should pass example 2 #2": "fail",
        "marked unit > walkTokens > should wait for async `walkTokens` function": "pass",
        "marked unit > walkTokens > is skipped": "skip",
        "top level test": "pass",
    }


def test_same_report_always_gives_the_same_ids():
    first = list(parse_junit(FIXTURES / "node.xml"))
    assert first == list(parse_junit(FIXTURES / "node.xml"))


def test_report_without_tests_is_empty(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text('<?xml version="1.0"?><testsuites></testsuites>')
    assert parse_junit(report) == {}


@pytest.mark.parametrize(
    "content",
    [
        "",
        "<testsuites><testsuite name='x'><testcase name='a'",  # cut off mid-write
        "plain text, not xml",
        "<html><body>not a report</body></html>",
    ],
)
def test_broken_reports_raise(tmp_path, content):
    report = tmp_path / "junit.xml"
    report.write_text(content)
    with pytest.raises(ReportError):
        parse_junit(report)


def test_missing_report_raises(tmp_path):
    with pytest.raises(ReportError):
        parse_junit(tmp_path / "nope.xml")


def test_oversized_report_raises(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text("<testsuites>" + " " * 5000 + "</testsuites>")
    with pytest.raises(ReportError, match="large"):
        parse_junit(report, max_bytes=1000)


def test_entity_bombs_are_refused(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text(
        '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>'
        "<testsuites><testsuite name='&lol2;'/></testsuites>"
    )
    with pytest.raises(ReportError):
        parse_junit(report)


# --- failure texts ---------------------------------------------------------------------------------------

from tamirhane.junit import failure_details  # noqa: E402

FAILURES = """<testsuites>
  <testsuite name="pytest">
    <testcase classname="tests.test_a" name="test_ok"/>
    <testcase classname="tests.test_a" name="test_bad">
      <failure message="assert 1 == 2">def test_bad():
&gt;       assert 1 == 2
E       assert 1 == 2</failure>
    </testcase>
    <testcase classname="tests.test_a" name="test_boom"><error message="ZeroDivisionError">boom</error></testcase>
    <testcase classname="tests.test_a" name="test_bad"><failure message="second"/></testcase>
    <testcase classname="tests.test_a" name="test_skipped"><skipped message="not here"/></testcase>
  </testsuite>
</testsuites>"""


def test_failure_details_give_the_text_of_each_failed_test(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text(FAILURES)
    details = failure_details(report)
    assert list(details) == ["tests.test_a::test_bad", "tests.test_a::test_boom", "tests.test_a::test_bad #2"]
    assert details["tests.test_a::test_bad"] == "assert 1 == 2\ndef test_bad():\n>       assert 1 == 2\nE       assert 1 == 2"
    assert details["tests.test_a::test_boom"] == "ZeroDivisionError\nboom"
    assert details["tests.test_a::test_bad #2"] == "second"
    assert set(details) == {t for t, s in parse_junit(report).items() if s in ("fail", "error")}


def test_failure_details_are_capped(tmp_path):
    report = tmp_path / "junit.xml"
    cases = "".join(f'<testcase classname="t" name="n{i}"><failure message="m">{"x" * 5000}</failure></testcase>' for i in range(30))
    report.write_text(f"<testsuite>{cases}</testsuite>")
    details = failure_details(report, limit=3, chars=100)
    assert len(details) == 3 and all(len(text) <= 130 and "..." in text for text in details.values())


def test_failure_details_of_an_unreadable_report_are_empty(tmp_path):
    assert failure_details(tmp_path / "missing.xml") == {}
