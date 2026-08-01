from freezegun import freeze_time

from study_trace.analyze import get_report
from study_trace.tagging import resolve_learning_tags, with_inferred_learning_tags


def _untagged_record():
    return {
        "type": "study",
        "date": "2026-07-24",
        "content": "阅读 epoll 文档，用 gdb 调试 TCP 服务器并用 CMake 构建",
        "category": "",
        "material_type": [],
        "action_type": [],
        "outcome_summary": "服务端构建通过，调试笔记已记录",
    }


def test_resolve_learning_tags_infers_missing_fields_from_content():
    tags = resolve_learning_tags(_untagged_record())

    assert tags.category == "理论 | 编码 | 项目"
    assert tags.material_type == ("教材/文档", "项目实战")
    assert tags.action_type == ("阅读", "调试/排查", "项目开发", "整理笔记")
    assert tags.inferred_fields == {"category", "material_type", "action_type"}


def test_explicit_tags_remain_authoritative():
    record = _untagged_record() | {
        "category": "复习",
        "material_type": ["视频教程"],
        "action_type": ["观看"],
    }

    tags = resolve_learning_tags(record)

    assert tags.category == "复习"
    assert tags.material_type == ("视频教程",)
    assert tags.action_type == ("观看",)
    assert not tags.inferred_fields
    assert with_inferred_learning_tags(record) == record


@freeze_time("2026-07-24")
def test_report_displays_and_aggregates_inferred_tags_without_mutating_records():
    record = _untagged_record()

    report = get_report([record])

    assert "**类别**: 理论 | 编码 | 项目（推断）" in report
    assert "**学习材料**: 教材/文档 | 项目实战（推断）" in report
    assert "**学习动作**: 阅读 | 调试/排查 | 项目开发 | 整理笔记（推断）" in report
    assert "## 学习分类分布（含内容推断）" in report
    assert "- 项目: █ 1次" in report
    assert "## 学习材料分布（含内容推断）" in report
    assert "## 学习动作分布（含内容推断）" in report
    assert record["category"] == ""
    assert record["material_type"] == []
    assert record["action_type"] == []
