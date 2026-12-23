"""The status publisher: what it refuses, and when it may say success."""
from __future__ import annotations

import subprocess

import pytest

from scripts import publish_status as ps


def _fake_run(calls, *, dirty="", on_github=True, check_code=0):
    def run(*args, **kwargs):
        calls.append(args)
        out, code = "", 0
        if args[:2] == ("git", "status"):
            out = dirty
        elif args[:2] == ("git", "rev-parse"):
            out = "abc123\n"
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
