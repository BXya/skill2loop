"""Lightweight per-review feedback clustering.

This module intentionally avoids a persistent taxonomy. It groups only the
feedback found in the current review packet so the human board can show useful
problem summaries without making every skill maintain a heavy label registry.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

from .taxonomy import display_stage, display_target


@dataclass(frozen=True)
class FeedbackItem:
    text: str
    episode_id: str
    skill_name: str
    labels: tuple[str, ...]
    stage: str
    severity: int
    assistant_context: str = ""


@dataclass(frozen=True)
class ProblemCluster:
    id: str
    title: str
    count: int
    stage: str
    impact: str
    examples: tuple[str, ...]
    assistant_contexts: tuple[str, ...]
    suggested_actions: tuple[str, ...]
    problem_brief: str
    problem: str
    optimization_plan: str
    target: str
    attribution: str
    confidence: str
    needs_human_classification: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "count": self.count,
            "stage": self.stage,
            "stage_display": display_stage(self.stage),
            "impact": self.impact,
            "examples": list(self.examples),
            "assistant_contexts": list(self.assistant_contexts),
            "suggested_actions": list(self.suggested_actions),
            "problem_brief": self.problem_brief,
            "problem": self.problem,
            "optimization_plan": self.optimization_plan,
            "target": self.target,
            "target_display": display_target(self.target),
            "attribution": self.attribution,
            "confidence": self.confidence,
            "needs_human_classification": self.needs_human_classification,
        }


NOISE_PREFIXES = (
    "<skill>",
    "<codex_internal_context",
    "# Files mentioned by the user:",
    "# AGENTS.md instructions",
    "<environment_context>",
    "<permissions instructions>",
    "<app-context>",
    "<turn_aborted>",
)

NOISE_CONTAINS = (
    "SKILL.md</path>",
    "filesystem><workspace_roots",
    "Another language model started to solve this problem",
)

NEW_TASK_HINTS = (
    "帮我",
    "给我",
    "你去",
    "你看下",
    "你直接",
    "调用",
    "用之前",
    "用 [$",
    "用 $",
    "刚授权了",
    "推上 github",
    "把目前准备好的",
    "同步到",
    "上传到",
    "转换成",
    "做出来",
    "再来做",
    "封装成skill",
    "发我一下",
)

NEGATIVE_HINTS = (
    "不好",
    "不对",
    "不够",
    "不行",
    "错",
    "问题",
    "失望",
    "偷懒",
    "乱写",
    "太",
    "别",
    "不要",
    "应该",
    "需要",
    "缺",
    "没有",
    "不是",
    "what the fuck",
    "他妈",
)

CLUSTER_RULES: list[tuple[str, tuple[str, ...], str, str, str, tuple[str, ...]]] = [
    (
        "切入点 / 用户痛点没有找准",
        ("切入点", "用户痛点", "痛点", "场景", "hook", "开头"),
        "content_workflow",
        "Skill",
        "输出方向和用户真实要表达的问题错位，导致后续成稿即使继续改也会偏。",
        (
            "在技能开头增加“先确认用户痛点/真实场景/反例”的前置步骤，确认后再写正文。",
            "把这次用户给出的痛点或开头原话沉淀为下次同类任务的 brief 样例。",
        ),
    ),
    (
        "概念定义或论证框架讲偏",
        ("概念", "误解", "prompt", "loop engineering", "addy osmani", "不是一个无限循环", "反馈系统", "业务闭环", "讲偏"),
        "content_workflow",
        "Skill",
        "核心概念和论证框架没有先对齐，导致内容容易变成泛科普或讲到用户不认同的方向。",
        (
            "写作前先列出核心概念的定义边界、不要讲的误解、和用户认可的论证路径。",
            "引用外部概念时先比较差异，再决定是否沿用、改写或明确声明是自己的扩展用法。",
        ),
    ),
    (
        "调研和素材挖掘不足",
        ("deep research", "调研", "素材", "dig", "找", "搜", "引用", "案例", "出处"),
        "content_workflow",
        "Harness",
        "Agent 没有充分利用已有资料或外部调研，导致内容浅、例子弱、证据不足。",
        (
            "在执行框架里加入调研完成条件：列出已查来源、可用素材、缺口，再进入产出。",
            "技能中明确要求优先检索用户已有素材库和指定技能，而不是只凭上下文续写。",
        ),
    ),
    (
        "表达加戏或语言风格不符合用户",
        ("加戏", "谁问你", "语言", "说话", "自嗨", "别", "不要这么", "措辞", "表达"),
        "content_workflow",
        "Skill",
        "内容表达偏离用户口吻或擅自加入不必要的论述，增加返工。",
        (
            "在技能中增加“不得擅自扩写用户未要求的对比/价值判断”的风格约束。",
            "生成前先提取用户给出的原话和禁用表达，作为本轮写作口吻检查项。",
        ),
    ),
    (
        "例子和业务场景不贴近",
        ("例子", "案例", "类目", "手机补光灯", "摩托", "车顶架", "业务", "跨境"),
        "content_workflow",
        "Skill",
        "案例选择不贴近用户熟悉的业务语境，降低内容说服力。",
        (
            "把用户指定的业务类目加入 brief，并要求所有抽象概念至少落到一个熟悉案例。",
            "下次候选案例先让用户确认，再展开成完整稿件。",
        ),
    ),
    (
        "流程顺序或人工审核节点缺失",
        ("审核", "先让我", "确认", "不要直接", "先做", "手动", "流程", "下一步", "直接写"),
        "content_workflow",
        "Harness",
        "Agent 跳过了用户期望的确认节点或顺序，导致产物不是当前阶段该交付的东西。",
        (
            "在执行框架中加入阶段门：未获得用户确认前，只输出候选方案/brief，不写入外部系统。",
            "技能开头明确当前阶段的允许产物和禁止动作。",
        ),
    ),
    (
        "平台格式或发布约束不合规",
        ("章节", "hashtag", "标题", "正文", "封面标题", "字符", "分钟数", "平台", "格式", "草稿箱"),
        "publishing",
        "Skill",
        "没有遵守发布平台的长度、章节、标题/正文/封面联动规则。",
        (
            "把平台约束整理成发布前检查清单，并在写入前逐项校验。",
            "标题、正文、hashtag、封面标题需要作为同一个发布包一起生成和检查。",
        ),
    ),
    (
        "选帧构图和主体方向不符合偏好",
        ("侧向", "左侧", "右侧", "构图", "脸", "人脸", "头", "仰角", "闭眼", "眨眼", "表情"),
        "frame_selection",
        "Harness",
        "候选封面帧没有满足主体朝向、表情、角度等视觉筛选偏好。",
        (
            "在选帧阶段增加朝向、表情、头部角度的显式筛查和候选淘汰理由。",
            "候选图列表按视觉偏好排序，并显示为什么入选/淘汰。",
        ),
    ),
    (
        "候选数量不足或探索不充分",
        ("太少", "备选", "再找", "多找", "几张", "25 张", "候选"),
        "frame_selection",
        "Harness",
        "候选空间太小，用户只能继续要求补找素材，拉长循环轮次。",
        (
            "把最低候选数量参数化，并在不足时自动继续抽帧。",
            "先给足够数量的候选缩略图，再进入精修或排版。",
        ),
    ),
    (
        "封面排版可读性不足",
        ("文字太小", "字号", "排版", "3:4", "竖版", "标题不醒目", "字太多", "bullet"),
        "layout",
        "Skill",
        "版式没有满足阅读尺寸、比例适配或标题层级要求。",
        (
            "增加不同比例导出前的字号和层级检查，尤其是 3:4 竖版。",
            "封面文案先压缩，再做排版，避免用缩小字号解决信息过载。",
        ),
    ),
    (
        "同步、去重或时间口径错误",
        ("同步", "duplicate", "重复", "时间", "本地", "写入", "抓下来", "数据库"),
        "sync",
        "Harness",
        "数据同步的来源、去重或时间字段口径错误，会污染后续复盘和看板。",
        (
            "在同步脚本中固定使用源数据真实时间，并加入同步主键去重。",
            "写入前输出 dry-run 摘要，让用户确认将新增/更新哪些记录。",
        ),
    ),
]


def meaningful_feedback_items(episodes: list[dict[str, Any]], skill_name: str | None = None) -> list[FeedbackItem]:
    items: list[FeedbackItem] = []
    seen: set[tuple[str, str]] = set()
    effective_skill = skill_name or _first_skill_name(episodes)
    for episode in episodes:
        episode_id = str(episode.get("run_id") or "")
        episode_skill_name = str(episode.get("skill_name") or "")
        for feedback in episode.get("feedback", []):
            text = _clean_text(str(feedback.get("text") or ""))
            if not is_meaningful_feedback(text):
                continue
            if not _matches_skill_context(effective_skill, text):
                continue
            key = (episode_id, text)
            if key in seen:
                continue
            seen.add(key)
            items.append(
                FeedbackItem(
                    text=text,
                    episode_id=episode_id,
                    skill_name=episode_skill_name,
                    labels=tuple(str(label) for label in feedback.get("labels", [])),
                    stage=str(feedback.get("stage") or "unknown"),
                    severity=int(feedback.get("severity") or 1),
                    assistant_context=_clean_text(str(feedback.get("assistant_context") or "")),
                )
            )
    return items


def is_meaningful_feedback(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    lower = stripped.lower()
    if _has_strong_feedback_signal(stripped):
        return True
    if any(stripped.startswith(prefix) for prefix in NOISE_PREFIXES):
        return False
    if any(marker in lower for marker in (item.lower() for item in NOISE_CONTAINS)):
        return False
    if _looks_like_file_listing(stripped):
        return False
    if _looks_like_pure_question(stripped):
        return False
    if _looks_like_pure_new_task(stripped):
        return False
    if _looks_like_pasted_material_instruction(stripped):
        return False
    return _has_negative_hint(stripped)


def cluster_feedback(items: list[FeedbackItem], *, max_clusters: int = 5) -> list[dict[str, Any]]:
    grouped: dict[str, list[FeedbackItem]] = defaultdict(list)
    for item in items:
        grouped[_rule_key(item.text)].append(item)

    clusters: list[ProblemCluster] = []
    for raw_key, grouped_items in grouped.items():
        title, stage, target, impact, actions = _cluster_definition(raw_key, grouped_items)
        examples = tuple(_representative_examples(grouped_items, limit=3))
        contexts = tuple(_representative_contexts(grouped_items, limit=2))
        problem_brief = _plain_problem(title)
        problem = _boss_problem(title, grouped_items)
        optimization_plan = _boss_optimization_plan(title, actions)
        needs_human = any("unclassified_feedback" in item.labels for item in grouped_items)
        confidence = _confidence(raw_key, grouped_items)
        clusters.append(
            ProblemCluster(
                id=_cluster_id(title),
                title=title,
                count=len(grouped_items),
                stage=stage,
                impact=impact,
                examples=examples,
                assistant_contexts=contexts,
                suggested_actions=actions,
                problem_brief=problem_brief,
                problem=problem,
                optimization_plan=optimization_plan,
                target=target,
                attribution=_attribution_text(target, raw_key, needs_human),
                confidence=confidence,
                needs_human_classification=needs_human,
            )
        )

    clusters.sort(key=lambda item: (item.count, _stage_priority(item.stage), item.title), reverse=True)
    selected = clusters[:max_clusters]

    if len(clusters) > max_clusters:
        overflow = clusters[max_clusters:]
        merged_items = []
        for cluster in overflow:
            for example in cluster.examples:
                merged_items.append(
                    FeedbackItem(
                        text=example,
                        episode_id="overflow",
                        skill_name="",
                        labels=("unclassified_feedback",),
                        stage=cluster.stage,
                        severity=1,
                    )
                )
        if merged_items:
            selected.append(
                ProblemCluster(
                    id="other-feedback",
                    title="其他零散反馈",
                    count=sum(cluster.count for cluster in overflow),
                    stage="unknown",
                    impact="这些反馈尚未形成稳定模式，但需要在人工审核时保留原文。",
                    examples=tuple(_representative_examples(merged_items, limit=3)),
                    assistant_contexts=(),
                    suggested_actions=(),
                    problem_brief=_plain_problem("其他零散反馈"),
                    problem=_boss_problem("其他零散反馈", merged_items),
                    optimization_plan="",
                    target="Eval",
                    attribution="证据还不够集中，先沉淀为评估样本候选。",
                    confidence="低",
                    needs_human_classification=True,
                )
            )

    return [cluster.to_dict() for cluster in selected]


def cluster_summary(clusters: list[dict[str, Any]]) -> str:
    return "；".join(f"{cluster['title']} x{cluster['count']}" for cluster in clusters)


def examples_summary(clusters: list[dict[str, Any]], *, max_chars: int = 1200) -> str:
    parts: list[str] = []
    for cluster in clusters:
        examples = " / ".join(f"“{example}”" for example in cluster.get("examples", [])[:2])
        if examples:
            parts.append(f"{cluster['title']}：{examples}")
    return _clip_join(parts, max_chars=max_chars)


def actions_summary(clusters: list[dict[str, Any]], *, max_actions: int = 4) -> str:
    actions: list[str] = []
    for cluster in clusters:
        plan = str(cluster.get("optimization_plan") or "")
        if plan:
            actions.append(f"{cluster['title']}：{plan}")
            if len(actions) >= max_actions:
                return "；".join(actions)
    return "；".join(actions)


def stages_summary(clusters: list[dict[str, Any]]) -> str:
    stages = []
    for cluster in clusters:
        value = cluster.get("stage_display") or display_stage(str(cluster.get("stage") or "unknown"))
        if value not in stages:
            stages.append(value)
    return "；".join(stages)


def attribution_summary(clusters: list[dict[str, Any]]) -> str:
    counts = Counter(str(cluster.get("target_display") or display_target(str(cluster.get("target") or ""))) for cluster in clusters)
    return "；".join(f"{target} x{count}" for target, count in counts.most_common())


def confidence_summary(clusters: list[dict[str, Any]]) -> str:
    if not clusters:
        return "低"
    order = {"高": 3, "中": 2, "低": 1}
    score = round(sum(order.get(str(cluster.get("confidence")), 1) for cluster in clusters) / len(clusters))
    return {3: "高", 2: "中", 1: "低"}.get(score, "低")


def needs_human_classification(clusters: list[dict[str, Any]]) -> bool:
    return any(bool(cluster.get("needs_human_classification")) for cluster in clusters)


def _rule_key(text: str) -> str:
    lower = text.lower()
    matches: list[tuple[str, int]] = []
    for title, keywords, *_ in CLUSTER_RULES:
        if title == "同步、去重或时间口径错误" and not _has_sync_failure_signal(lower):
            continue
        score = sum(1 for keyword in keywords if keyword.lower() in lower)
        if title == "切入点 / 用户痛点没有找准" and ("切入点" in text or "开头" in text):
            score += 3
        if title == "概念定义或论证框架讲偏" and ("loop engineering" in lower or "prompt" in lower):
            score += 2
        if score:
            matches.append((title, score))
    if matches:
        matches.sort(key=lambda item: item[1], reverse=True)
        return matches[0][0]
    return "未归类但可读反馈"


def _cluster_definition(
    raw_key: str, items: list[FeedbackItem]
) -> tuple[str, str, str, str, tuple[str, ...]]:
    for title, _keywords, stage, target, impact, actions in CLUSTER_RULES:
        if title == raw_key:
            return title, stage, target, impact, actions

    title = _infer_title_from_texts([item.text for item in items])
    stage = _dominant_stage(items)
    target = "Eval" if stage == "unknown" else "Skill"
    impact = "用户给出了明确纠正，但当前系统还没有稳定分类；需要先保留原文并人工确认修改方向。"
    actions: tuple[str, ...] = ()
    return title, stage, target, impact, actions


def _boss_problem(title: str, items: list[FeedbackItem]) -> str:
    feedback = _short_feedback_quote(items)
    problem = _plain_problem(title)
    if feedback:
        count = f"已出现 {len(items)} 次。" if len(items) > 1 else ""
        return f"{problem}{count}证据：你说“{feedback}”。"
    return problem


def _boss_optimization_plan(title: str, actions: tuple[str, ...]) -> str:
    plans = {
        "切入点 / 用户痛点没有找准": "改写作前置步骤：先确认用户痛点和开头场景，确认后再成稿。",
        "概念定义或论证框架讲偏": "加成稿前检查：先列概念边界、常见误解和主论证线。",
        "调研和素材挖掘不足": "加调研门槛：列出已查资料、可用素材和缺口，缺口没补齐不成稿。",
        "表达加戏或语言风格不符合用户": "加口吻检查：记录禁用表达，输出前删掉擅自加戏的句子。",
        "例子和业务场景不贴近": "改 brief：写明业务类目；每个抽象点配一个你熟悉的案例。",
        "流程顺序或人工审核节点缺失": "加阶段门：未确认前只给候选，不写外部系统，不出终稿。",
        "平台格式或发布约束不合规": "加发布前校验：检查章节数、时间点、标题/正文长度和封面标题。",
        "选帧构图和主体方向不符合偏好": "改选帧流程：先筛朝向、表情和仰角；候选图附入选/淘汰理由。",
        "候选数量不足或探索不充分": "加候选数量下限：不足就继续抽帧，不直接进入精修。",
        "封面排版可读性不足": "加导出检查：按比例检查字号和标题层级，重点看 3:4 竖版。",
        "同步、去重或时间口径错误": "改同步流程：用源数据真实时间和同步主键；写入前先给 dry-run 摘要。",
    }
    if title in plans:
        return plans[title]
    if actions:
        return _clip(actions[0], 90)
    return ""


def _plain_problem(title: str) -> str:
    problems = {
        "切入点 / 用户痛点没有找准": "内容开头没打中真实痛点。",
        "概念定义或论证框架讲偏": "核心概念没先对齐，稿子容易讲偏。",
        "调研和素材挖掘不足": "素材不够，内容显得浅。",
        "表达加戏或语言风格不符合用户": "口吻不贴你，还会擅自加戏。",
        "例子和业务场景不贴近": "案例离你的业务太远。",
        "流程顺序或人工审核节点缺失": "跳过了你要的确认或审核节点。",
        "平台格式或发布约束不合规": "平台规则没校验，章节、标题或正文容易出错。",
        "选帧构图和主体方向不符合偏好": "封面候选没按朝向、表情、仰角筛干净。",
        "候选数量不足或探索不充分": "候选太少，素材探索不够。",
        "封面排版可读性不足": "字号和标题层级没按封面比例检查。",
        "同步、去重或时间口径错误": "同步时间口径或去重逻辑不稳。",
        "其他零散反馈": "反馈还太散，暂不直接改 skill。",
    }
    return problems.get(title, "用户给了明确纠正，但还没形成稳定可执行的问题。")


def _short_feedback_quote(items: list[FeedbackItem]) -> str:
    candidates = [_clean_feedback_quote(item.text) for item in items if item.text]
    if not candidates:
        return ""
    best = min(candidates, key=len)
    return _clip(best, 90)


def _clean_feedback_quote(text: str) -> str:
    text = re.sub(r"\[\$?([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"/Users/[^\s，。；：、)）]+", "", text)
    return _clean_text(text)


def _infer_title_from_texts(texts: list[str]) -> str:
    joined = " ".join(texts)
    if "不是" in joined or "没有" in joined:
        return "输出没有满足用户明确要求"
    if "太" in joined:
        return "产物尺度或程度不符合偏好"
    if "应该" in joined or "需要" in joined:
        return "缺少用户期望的约束或步骤"
    return "未归类但可读反馈"


def _dominant_stage(items: list[FeedbackItem]) -> str:
    counts = Counter(item.stage for item in items if item.stage and item.stage != "unknown")
    if counts:
        return counts.most_common(1)[0][0]
    return "unknown"


def _representative_examples(items: list[FeedbackItem], *, limit: int) -> list[str]:
    unique: list[str] = []
    for item in sorted(items, key=lambda value: (-len(value.text), value.text)):
        clipped = _clip(item.text, 180)
        if clipped not in unique:
            unique.append(clipped)
        if len(unique) >= limit:
            break
    return unique


def _representative_contexts(items: list[FeedbackItem], *, limit: int) -> list[str]:
    unique: list[str] = []
    for item in items:
        if not item.assistant_context:
            continue
        clipped = _clip(item.assistant_context, 180)
        if clipped not in unique:
            unique.append(clipped)
        if len(unique) >= limit:
            break
    return unique


def _confidence(raw_key: str, items: list[FeedbackItem]) -> str:
    if raw_key != "未归类但可读反馈" and len(items) >= 2:
        return "高"
    if raw_key != "未归类但可读反馈":
        return "中"
    return "低"


def _attribution_text(target: str, raw_key: str, needs_human: bool) -> str:
    if needs_human:
        return f"先按{display_target(target)}处理；因为包含未分类反馈，需要人工确认后再正式改规则。"
    return f"主要归因到{display_target(target)}：{raw_key}。"


def _stage_priority(stage: str) -> int:
    priority = {
        "content_workflow": 5,
        "frame_selection": 4,
        "publishing": 3,
        "layout": 2,
        "sync": 1,
        "unknown": 0,
    }
    return priority.get(stage, 0)


def _cluster_id(title: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", title).strip("-")
    return slug[:48] or "cluster"


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _looks_like_file_listing(text: str) -> bool:
    if text.startswith("# Files mentioned by the user:"):
        return True
    path_hits = len(re.findall(r"/Users/|\.jpg|\.png|\.md|\.mov|\.mp4", text, flags=re.IGNORECASE))
    return path_hits >= 3 and not _has_negative_hint(text)


def _looks_like_pure_new_task(text: str) -> bool:
    lower = text.lower()
    if _has_negative_hint(text) and not _mostly_planning_or_request(text):
        return False
    if text.startswith(("用 [$", "用 $", "刚授权了", "推上 github")):
        return True
    if not any(hint in text for hint in NEW_TASK_HINTS):
        return False
    return len(text) < 260 or text.count("。") <= 2


def _looks_like_pure_question(text: str) -> bool:
    lower = text.lower()
    if _has_strong_feedback_signal(text):
        return False
    question_marks = text.count("？") + text.count("?")
    if question_marks == 0:
        return False
    if _mostly_planning_or_request(text):
        return True
    if _has_negative_hint(text):
        return False
    if question_marks >= 2:
        return True
    return len(text) < 180 and any(token in text for token in ("吗", "是不是", "能不能", "是否"))


def _looks_like_pasted_material_instruction(text: str) -> bool:
    if _has_strong_feedback_signal(text):
        return False
    material_markers = (
        "基于我上面这个",
        "基于上面这个",
        "基于我上面",
        "基于上面",
        "可以用「",
        "可以用\"",
        "可以用“",
    )
    if any(marker in text for marker in material_markers):
        return True
    return text.startswith(("第一点，", "第二点，", "第三点，")) and "举" in text and "例子" in text


def _mostly_planning_or_request(text: str) -> bool:
    if _has_strong_feedback_signal(text):
        return False
    planning_markers = (
        "能不能实现",
        "是不是",
        "现在这个 skill",
        "自动同步",
        "网页端",
        "手动触发",
        "如果一个用户",
        "会触发",
        "自动触发",
        "封装成一个skill",
        "下载这个 skill",
        "initialization",
        "onboard",
        "该装的环境",
    )
    if sum(1 for marker in planning_markers if marker in text) >= 2:
        return True
    question_marks = text.count("？") + text.count("?")
    return question_marks >= 2 and len(text) < 420


def _has_negative_hint(text: str) -> bool:
    lower = text.lower()
    for hint in NEGATIVE_HINTS:
        normalized_hint = hint.lower()
        if normalized_hint == "别":
            text_without_false_hits = lower.replace("分别", "").replace("个别", "")
            if normalized_hint in text_without_false_hits:
                return True
            continue
        if normalized_hint in lower:
            return True
    return False


def _has_strong_feedback_signal(text: str) -> bool:
    return any(
        token in text
        for token in (
            "有跟我做interview吗",
            "有跟我做 interview 吗",
            "直接他妈写完稿子",
            "最好找我",
            "现在都是",
            "你这里有很多",
            "眨眼的肯定要去掉",
            "太让我失望了",
            "你也太他妈偷懒了",
            "完全是他妈乱写",
            "为什么又犯这个错误",
        )
    )


def _first_skill_name(episodes: list[dict[str, Any]]) -> str:
    for episode in episodes:
        name = str(episode.get("skill_name") or "")
        if name:
            return name
    return ""


def _matches_skill_context(skill_name: str, text: str) -> bool:
    if not skill_name:
        return True
    if _is_content_skill(skill_name):
        if _has_engineering_sync_failure(text.lower()):
            return False
    return True


def _is_content_skill(skill_name: str) -> bool:
    return any(
        token in skill_name
        for token in (
            "script",
            "content",
            "writing",
            "hook",
            "title",
            "social",
            "post",
            "article",
            "publish-materials",
        )
    )


def _has_content_signal(text: str) -> bool:
    return any(
        token in text
        for token in (
            "文案",
            "口播",
            "稿",
            "标题",
            "开头",
            "切入点",
            "用户痛点",
            "素材",
            "逻辑",
            "例子",
            "案例",
            "表达",
            "概念",
            "loop engineering",
            "prompt",
        )
    )


def _has_engineering_sync_failure(lower: str) -> bool:
    return any(
        token in lower
        for token in (
            "session 时间",
            "webchat",
            "chatgpt",
            "duplicate",
            "/resume",
            "cdp",
            "repo",
            "github",
            "readme",
            "数据库",
            "本地时间",
            "录入时间",
            "当地时间",
            "时间是哪里的时间",
            "自动同步",
            "手动触发",
            "下载这个 skill",
            "initialization",
            "onboard",
        )
    )


def _has_sync_failure_signal(lower: str) -> bool:
    if "同步" not in lower and "duplicate" not in lower:
        return False
    return any(
        token in lower
        for token in (
            "时间是错",
            "时间线",
            "时间的问题",
            "录入时间",
            "本地时间",
            "duplicate",
            "重复",
            "去重",
            "删了",
            "数据库",
            "写入",
        )
    )


def _clip(text: str, limit: int) -> str:
    text = _clean_text(text)
    return text if len(text) <= limit else text[:limit] + "..."


def _clip_join(parts: list[str], *, max_chars: int) -> str:
    output = ""
    for part in parts:
        candidate = part if not output else output + "；" + part
        if len(candidate) > max_chars:
            break
        output = candidate
    return output
