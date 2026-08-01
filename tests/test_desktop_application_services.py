from __future__ import annotations


class _Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


def test_desktop_timer_actions_delegate_to_application_service(monkeypatch):
    from study_trace.application import timer as service
    from study_trace.dashboard import Dashboard

    calls = []
    monkeypatch.setattr(
        service,
        "start_current_timer",
        lambda **kwargs: calls.append(("start", kwargs)),
    )
    monkeypatch.setattr(service, "pause_timer", lambda: calls.append(("pause", {})))
    monkeypatch.setattr(service, "resume_timer", lambda: calls.append(("resume", {})))
    monkeypatch.setattr(service, "stop_timer", lambda: calls.append(("stop", {})))

    dashboard = Dashboard()
    dashboard.card = {
        "id": "task-1",
        "current_checkpoint": {"id": "cp-1"},
    }
    dashboard.stop_at = _Value("22:10")

    dashboard.start_timer()
    dashboard.pause_timer()
    dashboard.resume_timer()
    dashboard.stop_timer()

    assert calls == [
        (
            "start",
            {
                "stop_at": "22:10",
                "task_override": "task-1",
                "expected_checkpoint": "cp-1",
            },
        ),
        ("pause", {}),
        ("resume", {}),
        ("stop", {}),
    ]
