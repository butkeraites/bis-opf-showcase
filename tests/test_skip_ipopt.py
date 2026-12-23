"""What may be skipped: only an IPOPT built for another CPU."""
from __future__ import annotations

import errno

import pytest

from tests import conftest


def _exec_raises(monkeypatch, platform, number):
    def run(*args, **kwargs):
        raise OSError(number, "boom")

    monkeypatch.setattr(conftest.subprocess, "run", run)
    monkeypatch.setattr(conftest.sys, "platform", platform)


def test_wrong_cpu_on_macos_is_skipped(monkeypatch):
    _exec_raises(monkeypatch, "darwin", 86)
    assert conftest.unrunnable_reason("/x/ipopt")


@pytest.mark.parametrize("content", [b"", b"garbage", b"echo no shebang\n"])
def test_broken_file_is_not_skipped(tmp_path, content):
    fake = tmp_path / "ipopt"
    fake.write_bytes(content)
    fake.chmod(0o755)
    assert conftest.unrunnable_reason(str(fake)) is None


@pytest.mark.parametrize("number", [errno.EACCES, errno.ENOENT])
def test_other_errors_are_not_skipped(monkeypatch, number):
    _exec_raises(monkeypatch, "darwin", number)
    assert conftest.unrunnable_reason("/x/ipopt") is None
