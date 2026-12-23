"""The status publisher: what it refuses, and when it may say success."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import publish_status as ps


def _fake_run(calls, *, dirty="", on_github=True, check_code=0, heads=("abc123",)):
    heads = list(heads)

    def run(*args, **kwargs):
        calls.append(args)
        out, code = "", 0
        if args[:2] == ("git", "status"):
            out = dirty
        elif args[:2] == ("git", "rev-parse"):
            out = (heads.pop(0) if len(heads) > 1 else heads[0]) + "\n"
        elif args[0] == "gh" and "/commits/" in args[2]:
            code = 0 if on_github else 1
        elif args[0] == "make":
            code = check_code
        return subprocess.CompletedProcess(args, code, stdout=out, stderr="")

    return run


def _posted(calls):
    return [a for a in calls if a[0] == "gh" and "/statuses/" in a[2]]


@pytest.mark.parametrize("kwargs", [{"dirty": " M README.md\n"}, {"on_github": False}])
def test_refuses_to_publish(monkeypatch, kwargs):
    calls = []
    monkeypatch.setattr(ps, "run", _fake_run(calls, **kwargs))
    assert ps.main() == 1
    assert not _posted(calls)


def test_failed_check_is_published_as_failure(monkeypatch):
    calls = []
    monkeypatch.setattr(ps, "run", _fake_run(calls, check_code=2))
    monkeypatch.setattr(ps, "counts", lambda report: {"passed": 9, "failed": 0, "skipped": 0})
    assert ps.main() == 1
    assert "state=failure" in _posted(calls)[0]


@pytest.mark.parametrize("code,n", [
    (0, None),
    (0, {"passed": 0, "failed": 0, "skipped": 3}),
    (0, {"passed": 3, "failed": 1, "skipped": 0}),
    (2, {"passed": 3, "failed": 0, "skipped": 0}),
])
def test_never_success_without_evidence(code, n):
    assert ps.verdict(code, n)[0] == "failure"


def test_refuses_when_head_moves_during_the_check(monkeypatch):
    calls = []
    monkeypatch.setattr(ps, "run", _fake_run(calls, heads=("abc123", "def456")))
    assert ps.main() == 1
    assert not _posted(calls)


def test_check_runs_on_a_clean_checkout_of_the_commit(monkeypatch):
    calls = []
    monkeypatch.setattr(ps, "run", _fake_run(calls))
    ps.main()
    add = next(a for a in calls if a[:3] == ("git", "worktree", "add"))
    make = next(a for a in calls if a[0] == "make")
    assert add[-1] == "abc123"
    assert make[1:3] == ("-C", add[-2])


def test_check_env_drops_what_could_soften_the_check(monkeypatch):
    for name in ps._DROPPED:
        monkeypatch.setenv(name, "x")
    env = ps.check_env(Path("r.xml"))
    assert env.pop("PYTEST_ADDOPTS") == "--junitxml='r.xml'"
    assert not set(ps._DROPPED) & set(env)
    assert {"GITLEAKS", "GITLEAKS_CONFIG"} <= set(ps._DROPPED)


def test_counts(tmp_path):
    report = tmp_path / "r.xml"
    assert ps.counts(report) is None
    report.write_text('<testsuites><testsuite tests="6" failures="1" errors="1" '
                      'skipped="1"/></testsuites>')
    assert ps.counts(report) == {"passed": 3, "failed": 2, "skipped": 1}
