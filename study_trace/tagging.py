"""Deterministic learning-tag inference used by report rendering.

The main log remains the source of user-provided facts.  This module only
fills absent descriptive tags in a report view, and callers can identify each
field that was inferred.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from . import storage


@dataclass(frozen=True)
class ResolvedLearningTags:
    """Stored tags plus transparent fallbacks derived from learning evidence."""

    category: str
    material_type: tuple[str, ...]
    action_type: tuple[str, ...]
    inferred_fields: frozenset[str]


def resolve_learning_tags(record: Mapping[str, Any]) -> ResolvedLearningTags:
    """Resolve report tags without changing ``record``.

    Explicit non-empty values win.  Missing values are classified from the
    recorded learning content and outcome evidence using stable keyword rules.
    No result is produced when there is insufficient evidence for a field.
    """
    if record.get("type") != "study":
        return ResolvedLearningTags("", (), (), frozenset())

    inferred_category, inferred_material, inferred_action = _infer_tags(_evidence(record))
    inferred_fields: set[str] = set()

    category = _text_value(record.get("category"))
    if not category and inferred_category:
        category = " | ".join(inferred_category)
        inferred_fields.add("category")

    material_type = _tag_values(record.get("material_type"))
    if not material_type and inferred_material:
        material_type = inferred_material
        inferred_fields.add("material_type")

    action_type = _tag_values(record.get("action_type"))
    if not action_type and inferred_action:
        action_type = inferred_action
        inferred_fields.add("action_type")

    return ResolvedLearningTags(
        category=category,
        material_type=material_type,
        action_type=action_type,
        inferred_fields=frozenset(inferred_fields),
    )


def with_inferred_learning_tags(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a report-only copy with any missing tags inferred."""
    result = dict(record)
    tags = resolve_learning_tags(record)
    if "category" in tags.inferred_fields:
        result["category"] = tags.category
    if "material_type" in tags.inferred_fields:
        result["material_type"] = list(tags.material_type)
    if "action_type" in tags.inferred_fields:
        result["action_type"] = list(tags.action_type)
    return result


def _evidence(record: Mapping[str, Any]) -> str:
    fields = ("content", "outcome_summary", "blocker", "notes")
    evidence_paths = record.get("evidence")
    path_text = " ".join(_tag_values(evidence_paths))
    return " ".join(
        [*(_text_value(record.get(field)) for field in fields), path_text]
    ).lower()


def _text_value(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _tag_values(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, list):
        return tuple(item.strip() for item in value if isinstance(item, str) and item.strip())
    return ()


def _infer_tags(evidence: str) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    if not evidence:
        return (), (), ()

    has = lambda *terms: any(term in evidence for term in terms)

    coding = has(
        "编码", "代码", "编写", "实现", "编译", "构建", "cmake", "makefile",
        "gcc", "socket", "tcp", "c++", "python", "c语言",
    )
    project = has("项目", "工程", "服务器", "服务端", "客户端", "实验", "lab", "demo")
    debugging = has("调试", "gdb", "asan", "valgrind", "strace", "watchpoint", "崩溃", "越界")
    theory = has(
        "原理", "概念", "机制", "协议", "文档", "手册", "readme", "规范", "源码阅读",
        "预处理", "汇编", "链接", "elf", "readelf",
    )
    problems = has("刷题", "题目", "leetcode", "牛客", "算法题", "做题")
    review = has("复习", "回顾")
    interview = has("面试", "简历", "自我介绍", "jd")
    reading = has("阅读", "文档", "手册", "readme", "源码阅读")
    video = has("视频", "观看", "课程")
    blog = has("博客", "文章")
    notes = has("笔记", "记录", "总结")
    ai_dialogue = has("chatgpt", "claude", "ai 对话", "ai协作", "与 ai")
    following = has("跟敲", "照着敲", "跟着写")
    independent = has("独立", "从零")

    categories: set[str] = set()
    if theory:
        categories.add("理论")
    if coding or debugging:
        categories.add("编码")
    if problems:
        categories.add("刷题")
    if review:
        categories.add("复习")
    if project:
        categories.add("项目")
    if interview:
        categories.add("面试准备")

    material: set[str] = set()
    if reading:
        material.add("教材/文档")
    if video:
        material.add("视频教程")
    if blog:
        material.add("博客/文章")
    if problems:
        material.add("刷题")
    if project:
        material.add("项目实战")
    elif coding or debugging or following:
        material.add("编码练习")
    if ai_dialogue:
        material.add("AI 对话学习")

    action: set[str] = set()
    if video:
        action.add("观看")
    if reading:
        action.add("阅读")
    if following:
        action.add("跟敲代码")
    if independent:
        action.add("独立编码")
    if problems:
        action.add("做题/练习")
    if debugging:
        action.add("调试/排查")
    if review:
        action.add("复习回顾")
    if project or (coding and not following):
        action.add("项目开发")
    if ai_dialogue:
        action.add("AI 对话")
    if notes:
        action.add("整理笔记")

    return (
        _ordered(categories, storage.CATEGORY_OPTIONS),
        _ordered(material, storage.MATERIAL_OPTIONS),
        _ordered(action, storage.ACTION_OPTIONS),
    )


def _ordered(values: set[str], options: list[str]) -> tuple[str, ...]:
    return tuple(option for option in options if option in values)
