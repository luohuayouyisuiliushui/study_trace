from __future__ import annotations

import datetime as dt

import pytest

from study_trace import session_timer, storage


def test_timer_mutations_use_the_shared_storage_lock(monkeypatch):
    events = []
    original_acquire = storage._acquire_write_lock
    original_release = storage._release_write_lock

    def acquire():
        handle = original_acquire()
        events.append(("acquire", handle))
        return handle

    def release(handle):
        events.append(("release", handle))
        original_release(handle)

    monkeypatch.setattr(storage, "_acquire_write_lock", acquire)
    monkeypatch.setattr(storage, "_release_write_lock", release)

    start = dt.datetime(2026, 8, 1, 20, 0, tzinfo=dt.timezone.utc)
    session_timer.start("task-1", "cp-1", now=start)
    session_timer.pause(now=start + dt.timedelta(minutes=5))
    session_timer.resume(now=start + dt.timedelta(minutes=10))
    session_timer.stop(now=start + dt.timedelta(minutes=15))

    assert [name for name, _handle in events] == [
        "acquire",
        "release",
        "acquire",
        "release",
        "acquire",
        "release",
        "acquire",
        "release",
    ]
    for index in range(0, len(events), 2):
        assert events[index][1] is events[index + 1][1]


def test_timer_releases_shared_lock_when_transition_is_invalid(monkeypatch):
    events = []
    original_acquire = storage._acquire_write_lock
    original_release = storage._release_write_lock

    def acquire():
        handle = original_acquire()
        events.append(("acquire", handle))
        return handle

    def release(handle):
        events.append(("release", handle))
        original_release(handle)

    monkeypatch.setattr(storage, "_acquire_write_lock", acquire)
    monkeypatch.setattr(storage, "_release_write_lock", release)

    with pytest.raises(session_timer.TimerError, match="只有运行中的计时器可以暂停"):
        session_timer.pause()

    assert [name for name, _handle in events] == ["acquire", "release"]
    assert events[0][1] is events[1][1]
