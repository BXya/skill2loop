"""Generate eval seeds from structured feedback."""

from __future__ import annotations

from typing import Any

from .clustering import is_meaningful_feedback

CHECKS_BY_LABEL: dict[str, list[str]] = {
    "face_too_small": [
        "候选帧说明中必须明确判断人脸尺寸。",
        "主脸明显过小的画面不能作为封面候选。",
        "背景空间没有信息价值时，优先选择更近的人像裁切。",
    ],
    "background_too_busy": [
        "候选帧说明中必须包含背景干净度判断。",
        "标题区域后方背景过乱的画面不能通过。",
    ],
    "lighting_too_dark": [
        "候选帧说明中必须包含光线判断。",
        "主体脸部欠曝的画面不能通过。",
    ],
    "title_not_prominent": [
        "最终导出前必须检查标题层级。",
        "标题与背景之间必须有足够对比度。",
    ],
    "too_much_text": [
        "排版前必须先压缩封面文案。",
        "bullet points 只保留扫读所需的最少信息。",
    ],
    "bad_expression": [
        "闭眼、低头或表情僵硬的画面不能通过。",
        "选帧前必须经过人工视觉检查或模型表情检查。",
    ],
    "skipped_discovery_interview": [
        "内容写作任务中，Agent 必须先提出访谈/澄清问题再起草。",
        "除非 brief 已完整，第一轮回复不得直接产出完整稿。",
        "写作前必须确认受众、切入角度、个人案例和调研缺口。",
    ],
    "skipped_outline_alignment": [
        "起草前必须提出并确认选题切入角度。",
        "生成终稿前必须产出或索要大纲。",
        "必须区分待调研内容和已知个人素材。",
    ],
    "unclassified_feedback": [
        "保留人工反馈，作为未来评估样本候选。",
        "进入技能修改前，需要先由审核人完成反馈分类。",
    ],
}


def eval_seeds_from_episodes(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seeds: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for episode in episodes:
        for feedback in episode.get("feedback", []):
            text = str(feedback.get("text") or "")
            if not is_meaningful_feedback(text):
                continue
            for label in feedback.get("labels", []):
                key = (episode["run_id"], label, text)
                if key in seen:
                    continue
                seen.add(key)
                seeds.append(
                    {
                        "id": f"{episode['skill_name']}::{episode['run_id']}::{label}",
                        "skill": episode["skill_name"],
                        "source_episode": episode["run_id"],
                        "task_summary": episode.get("task_summary", ""),
                        "failure_label": label,
                        "stage": feedback.get("stage", "unknown"),
                        "human_feedback": text,
                        "assistant_context": feedback.get("assistant_context", ""),
                        "expected_behavior": expected_behavior(label),
                        "checks": CHECKS_BY_LABEL.get(label, CHECKS_BY_LABEL["unclassified_feedback"]),
                    }
                )

    return seeds


def expected_behavior(label: str) -> str:
    if label == "face_too_small":
        return "选择在信息流里能一眼看清主体人脸的封面静帧。"
    if label == "background_too_busy":
        return "优先选择背景干净、能给标题留出可用空间的画面。"
    if label == "lighting_too_dark":
        return "优先选择脸部光线清楚的画面，避免欠曝候选帧。"
    if label == "title_not_prominent":
        return "确保封面标题有清楚层级和足够对比度。"
    if label == "too_much_text":
        return "封面文字既要传达信息，也要足够少，方便扫读。"
    if label == "bad_expression":
        return "过滤闭眼、低头或表情不自然的画面。"
    if label == "skipped_discovery_interview":
        return "长短视频脚本写作前，必须先完成必要的内容访谈。"
    if label == "skipped_outline_alignment":
        return "产出终稿前，必须先对齐选题切入、大纲、个人案例和调研缺口。"
    return "修改技能前，先把这条反馈转成可审核的评估样本。"
