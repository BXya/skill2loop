"""Feedback labels and attribution heuristics for skill evolution."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeedbackLabel:
    label: str
    stage: str
    severity: int
    rationale: str


LABEL_RULES: list[tuple[str, FeedbackLabel]] = [
    (
        "直接他妈写完稿子",
        FeedbackLabel(
            label="skipped_discovery_interview",
            stage="content_workflow",
            severity=3,
            rationale="User rejected the run because the agent produced a draft before doing the required discovery interview.",
        ),
    ),
    (
        "有跟我做interview吗",
        FeedbackLabel(
            label="skipped_discovery_interview",
            stage="content_workflow",
            severity=3,
            rationale="User expected an interview before drafting the script.",
        ),
    ),
    (
        "有跟我做 interview 吗",
        FeedbackLabel(
            label="skipped_discovery_interview",
            stage="content_workflow",
            severity=3,
            rationale="User expected an interview before drafting the script.",
        ),
    ),
    (
        "这个选题的大纲是什么",
        FeedbackLabel(
            label="skipped_outline_alignment",
            stage="content_workflow",
            severity=3,
            rationale="User expected topic angle and outline alignment before drafting.",
        ),
    ),
    (
        "脸太小",
        FeedbackLabel(
            label="face_too_small",
            stage="frame_selection",
            severity=3,
            rationale="User rejected a visual candidate because subject scale was too small.",
        ),
    ),
    (
        "人脸太小",
        FeedbackLabel(
            label="face_too_small",
            stage="frame_selection",
            severity=3,
            rationale="User rejected a visual candidate because face scale was too small.",
        ),
    ),
    (
        "背景太乱",
        FeedbackLabel(
            label="background_too_busy",
            stage="frame_selection",
            severity=3,
            rationale="User rejected a candidate because the background distracted from the subject.",
        ),
    ),
    (
        "太暗",
        FeedbackLabel(
            label="lighting_too_dark",
            stage="frame_selection",
            severity=2,
            rationale="User rejected a visual candidate due to insufficient lighting.",
        ),
    ),
    (
        "标题不醒目",
        FeedbackLabel(
            label="title_not_prominent",
            stage="layout",
            severity=2,
            rationale="User wanted stronger title hierarchy or contrast.",
        ),
    ),
    (
        "字太多",
        FeedbackLabel(
            label="too_much_text",
            stage="copy_layout",
            severity=2,
            rationale="User wanted lower text density.",
        ),
    ),
    (
        "闭眼",
        FeedbackLabel(
            label="bad_expression",
            stage="frame_selection",
            severity=3,
            rationale="User rejected a candidate because the subject expression was unusable.",
        ),
    ),
]

FEEDBACK_HINTS = [
    "不行",
    "不好",
    "不对",
    "不够",
    "太",
    "改",
    "再",
    "还是",
    "问题",
    "你有跟我",
    "What the fuck",
]

ACCEPTANCE_HINTS = [
    "可以了",
    "通过",
    "满意",
    "这版可以",
    "就这样",
]


def looks_like_acceptance(text: str) -> bool:
    """Return whether a user message likely accepts the current output."""

    return any(hint in text for hint in ACCEPTANCE_HINTS)


def looks_like_feedback(text: str) -> bool:
    """Return whether a user message is likely feedback on a prior attempt."""

    if looks_like_acceptance(text):
        return False
    if any(needle in text for needle, _ in LABEL_RULES):
        return True
    return any(hint in text for hint in FEEDBACK_HINTS)


def classify_feedback(text: str) -> list[FeedbackLabel]:
    """Map natural-language feedback to stable labels.

    This is deliberately simple for the MVP. Later versions can replace this
    with an LLM classifier, but keeping the first pass deterministic makes
    tests and regression behavior easy to inspect.
    """

    matches: list[FeedbackLabel] = []
    for needle, label in LABEL_RULES:
        if needle in text:
            matches.append(label)

    if not matches and text.strip():
        matches.append(
            FeedbackLabel(
                label="unclassified_feedback",
                stage="unknown",
                severity=1,
                rationale="Feedback was captured but not yet mapped to a known failure mode.",
            )
        )

    return matches


ATTRIBUTION_RULES: dict[str, list[str]] = {
    "face_too_small": ["Skill", "Harness", "Eval"],
    "background_too_busy": ["Skill", "Harness", "Eval"],
    "lighting_too_dark": ["Harness", "Skill", "Eval"],
    "title_not_prominent": ["Skill", "Assets", "Eval"],
    "too_much_text": ["Skill", "Eval"],
    "bad_expression": ["Agent", "Harness", "Eval"],
    "skipped_discovery_interview": ["Skill", "Harness", "Eval"],
    "skipped_outline_alignment": ["Skill", "Harness", "Eval"],
    "unclassified_feedback": ["Eval"],
}


def attribution_for_label(label: str) -> list[str]:
    return ATTRIBUTION_RULES.get(label, ["Eval"])


LABEL_DISPLAY: dict[str, str] = {
    "face_too_small": "人脸太小",
    "background_too_busy": "背景太杂",
    "lighting_too_dark": "光线太暗",
    "title_not_prominent": "标题不醒目",
    "too_much_text": "文字过多",
    "bad_expression": "表情不可用",
    "skipped_discovery_interview": "缺少前置访谈",
    "skipped_outline_alignment": "缺少大纲对齐",
    "unclassified_feedback": "未分类反馈",
}

STAGE_DISPLAY: dict[str, str] = {
    "frame_selection": "静帧选择",
    "layout": "版式排版",
    "copy_layout": "文案排版",
    "content_workflow": "内容工作流",
    "unknown": "未知阶段",
}

TARGET_DISPLAY: dict[str, str] = {
    "Skill": "技能",
    "Harness": "执行框架",
    "Eval": "评估",
    "Assets": "资产",
    "Agent": "Agent",
}

EPISODE_STATUS_DISPLAY: dict[str, str] = {
    "accepted": "已接受",
    "captured": "已捕获",
    "failed": "失败",
    "rejected": "已拒绝",
    "unknown": "未知",
}


def display_label(label: str) -> str:
    return LABEL_DISPLAY.get(label, label)


def display_stage(stage: str) -> str:
    return STAGE_DISPLAY.get(stage, stage or "未知阶段")


def display_target(target: str) -> str:
    return TARGET_DISPLAY.get(target, target)


def display_episode_status(status: str) -> str:
    return EPISODE_STATUS_DISPLAY.get(status, status or "未知")
