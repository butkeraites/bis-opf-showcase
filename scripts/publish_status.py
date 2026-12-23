"""Run ``make check`` and publish its result as the ``make-check`` commit status
on HEAD. Run it through ``make status``.

It refuses (and publishes nothing) when the tree is dirty, when HEAD is not on
GitHub, or when either of those changes while the check runs. The description
holds only fixed words and test counts, never text from the repository.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = "butkeraites/bis-opf-showcase"
CONTEXT = "make-check"
ROOT = Path(__file__).resolve().parent.parent


class Refused(Exception):
    """Nothing may be published."""


def run(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=ROOT, text=True, **kwargs)


def clean_head() -> str:
    """HEAD's sha, only if the working tree matches it."""
    status = run("git", "status", "--porcelain", "--untracked-files=all",
                 capture_output=True, check=True)
    if status.stdout.strip():
        raise Refused("the tree is dirty; commit or remove the changes first")
    return run("git", "rev-parse", "--verify", "HEAD",
               capture_output=True, check=True).stdout.strip()


def require_on_github(sha: str) -> None:
    found = run("gh", "api", f"repos/{REPO}/commits/{sha}", "--silent", capture_output=True)
    if found.returncode != 0:
        raise Refused(f"commit {sha} is not on GitHub (push it first): {found.stderr.strip()}")


def check_env(report: Path) -> dict:
    """The environment for ``make check``, without what could soften it:
    inherited make flags (``-i``, ``-n``) or pytest options (``-k``)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "PYTEST_ADDOPTS")}
    env["PYTEST_ADDOPTS"] = f"--junitxml='{report}'"
    return env


def counts(report: Path) -> dict | None:
    """passed / failed / skipped from pytest's JUnit report, None if there is none."""
    try:
        suites = list(ET.parse(report).getroot().iter("testsuite"))
    except (OSError, ET.ParseError):
        return None
    total = {k: sum(int(s.get(k, 0)) for s in suites)
             for k in ("tests", "failures", "errors", "skipped")}
    failed = total["failures"] + total["errors"]
    return {"passed": total["tests"] - failed - total["skipped"],
            "failed": failed, "skipped": total["skipped"]}


def verdict(returncode: int, n: dict | None) -> tuple[str, str]:
    """(state, description). Success needs a zero exit and a report that agrees."""
    ok = returncode == 0 and n is not None and n["failed"] == 0 and n["passed"] > 0
    head = "make check ok" if ok else "make check falhou"
    tail = ("sem contagem de testes" if n is None else
            f"{n['passed']} passaram, {n['failed']} falharam, {n['skipped']} pulados")
    return ("success" if ok else "failure"), f"{head}: {tail}"


def main() -> int:
    try:
        sha = clean_head()
        require_on_github(sha)
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "pytest.xml"
            # SECRETS_BASE is fixed here so a published result always scans the same range
            code = run("make", "check", "SECRETS_BASE=origin/main",
                       env=check_env(report)).returncode
            n = counts(report)
        if clean_head() != sha:
            raise Refused("HEAD moved while make check was running")
    except Refused as e:
        print(f"make status: nothing published: {e}", file=sys.stderr)
        return 1

    state, description = verdict(code, n)
    posted = run("gh", "api", f"repos/{REPO}/statuses/{sha}", "--silent",
                 "-f", f"state={state}", "-f", f"context={CONTEXT}",
                 "-f", f"description={description}")
    if posted.returncode != 0:
        print("make status: GitHub refused the status", file=sys.stderr)
        return 1
    print(f"make status: {CONTEXT}={state} on {sha}: {description}")
    return 0 if state == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
