"""GUI data-collection tests that do not require a Tk display."""

from study_trace.gui import StudyForm


class _Value:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value


def _form_with_duration(duration, *, source, auto_value):
    form = StudyForm()
    form.entry_duration = _Value(duration)
    form.entry_content = _Value("TCP echo verification")
    form.block_vars = {}
    form.mastery_var = _Value()
    form.material_vars = {}
    form.action_vars = {}
    form.entry_sleep = _Value()
    form._duration_source = source
    form._assistant_duration_value = auto_value
    form._exercise_stats = {"correct": 12, "total": 15}
    form.category_vars = {}
    form._plan_name_to_id = {}
    form.plan_var = _Value()
    form.entry_stuck = _Value()
    form.entry_next = _Value()
    form.status_var = _Value()
    form.entry_status_done = _Value()
    form.entry_status_green = _Value()
    form.entry_status_blocked = _Value()
    form.entry_status_next = _Value()
    form.entry_status_must = _Value()
    form.entry_status_should = _Value()
    form.entry_status_could = _Value()
    form.entry_v7_task_ref = _Value()
    form.entry_estimate = _Value()
    form.must_status_var = _Value()
    form.entry_variance_reason = _Value()
    form.task_mode_var = _Value()
    form.support_level_var = _Value()
    form.entry_notes = _Value()
    return form


def test_collect_study_data_keeps_untouched_assistant_duration_source():
    record = _form_with_duration(
        "1.5", source="study-assistant", auto_value="1.5"
    )._collect_study_data()

    assert record["duration_source"] == "study-assistant"


def test_collect_study_data_clears_assistant_source_after_duration_edit():
    form = _form_with_duration(
        "2", source="study-assistant", auto_value="1.5"
    )

    record = form._collect_study_data()

    assert record["duration_source"] is None
    assert form._duration_source is None


def test_collect_study_data_does_not_persist_aggregate_exercise_snapshot():
    record = _form_with_duration(
        "1.5", source="study-assistant", auto_value="1.5"
    )._collect_study_data()

    assert record["exercise_correct"] is None
    assert record["exercise_total"] is None
