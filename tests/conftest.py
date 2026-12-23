"""Skip the tests marked ``needs_ipopt`` only when the IPOPT binary AMPL would
run cannot be executed on this machine (wrong CPU architecture), and say which
ones were skipped and why. Any other IPOPT problem leaves them to run and fail.
"""
from __future__ import annotations

import errno
import subprocess
import sys
from pathlib import Path

import pytest

_EBADARCH = 86  # macOS "Bad CPU type in executable"; Python's errno lacks the name


def ipopt_path() -> str:
    """The ``ipopt`` that AMPL itself resolves (amplpy modules come before PATH)."""
    from amplpy import AMPL

    ampl = AMPL()
    try:
        return ampl.get_output('shell "command -v ipopt";').strip()
    finally:
        ampl.close()


def _foreign_elf(path: str) -> bool:
    """Is ``path`` an ELF binary for another machine than this Python's?

    Linux answers ENOEXEC for that, but also for an empty or garbage file.
    """
    try:
        with open(path, "rb") as f, open(Path(sys.executable).resolve(), "rb") as own:
            head, mine = f.read(20), own.read(20)
    except OSError:
        return False
    return (len(head) == 20 and head[:4] == mine[:4] == b"\x7fELF"
            and head[18:20] != mine[18:20])


def unrunnable_reason(path: str) -> str | None:
    """Why ``path`` cannot be executed here, or None if the tests must run."""
    if not path:
        return None
    try:
        subprocess.run([path, "-v"], capture_output=True, timeout=60)
    except OSError as e:
        wrong_arch = ((sys.platform == "darwin" and e.errno == _EBADARCH)
                      or (e.errno == errno.ENOEXEC and _foreign_elf(path)))
        if wrong_arch:
            return f"ipopt cannot execute on this machine ({e.strerror}): {path}"
    return None


def pytest_configure(config):
    config.addinivalue_line("markers", "needs_ipopt: the test solves with IPOPT")


def pytest_collection_modifyitems(config, items):
    marked = [i for i in items if i.get_closest_marker("needs_ipopt")]
    if not marked:
        return
    reason = unrunnable_reason(ipopt_path())
    if reason:
        for item in marked:
            item.add_marker(pytest.mark.skip(reason=reason))


def pytest_terminal_summary(terminalreporter):
    skipped = terminalreporter.stats.get("skipped", [])
    if not skipped:
        return
    terminalreporter.write_sep("=", f"SKIPPED TESTS: {len(skipped)}")
    for report in skipped:
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else report.longrepr
        terminalreporter.write_line(f"{report.nodeid}\n    {reason}")
