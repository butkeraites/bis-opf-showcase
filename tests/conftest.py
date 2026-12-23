"""Skip the tests marked ``needs_ipopt`` only when the IPOPT binary AMPL would
run cannot be executed on this machine (wrong CPU architecture), and say which
ones were skipped and why. Any other IPOPT problem leaves them to run and fail.
"""
from __future__ import annotations

import errno
import subprocess

import pytest

# macOS EBADARCH ("Bad CPU type in executable") and the portable "exec format error"
_WRONG_ARCH = {getattr(errno, "EBADARCH", 86), errno.ENOEXEC}


def ipopt_path() -> str:
    """The ``ipopt`` that AMPL itself resolves (amplpy modules come before PATH)."""
    from amplpy import AMPL

    ampl = AMPL()
    try:
        return ampl.get_output('shell "command -v ipopt";').strip()
    finally:
        ampl.close()


def unrunnable_reason(path: str) -> str | None:
    """Why ``path`` cannot be executed here, or None if the tests must run."""
    if not path:
        return None
    try:
        subprocess.run([path, "-v"], capture_output=True, timeout=60)
    except OSError as e:
        if e.errno in _WRONG_ARCH:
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
