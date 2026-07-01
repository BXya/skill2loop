"""Build human-review packets from skill2loop store data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .evals import eval_seeds_from_episodes
from .metrics import aggregate_skill_metrics
from .proposals import build_proposal
from .storage import SkillStore
from .taxonomy import display_episode_status, display_label, display_stage, display_target


def build_review_packet(store: SkillStore, skill_name: str) -> dict[str, Any]:
    episodes = store.load_episodes(skill_name)
    metrics = aggregate_skill_metrics(episodes)
    eval_seeds = eval_seeds_from_episodes(episodes)
    proposal = build_proposal(skill_name, episodes, metrics)

    return {
        "skill_name": skill_name,
        "proposal": _proposal_row(proposal),
        "actions": _action_rows(proposal),
        "eval_seeds": _eval_seed_rows(eval_seeds),
        "episodes": _episode_rows(episodes),
        "raw": {
            "metrics": metrics,
            "proposal": proposal,
        },
    }


def save_review_packet(store: SkillStore, skill_name: str) -> Path:
    packet = build_review_packet(store, skill_name)
    return store.save_json(skill_name, "review/review_packet.json", packet)


def save_review_markdown(store: SkillStore, skill_name: str, out: Path | None = None) -> Path:
    packet = build_review_packet(store, skill_name)
    path = out or store.skill_dir(skill_name) / "review" / "review.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(review_packet_markdown(packet), encoding="utf-8")
    return path


def review_packet_markdown(packet: dict[str, Any]) -> str:
    proposal = packet["proposal"]
    lines = [
        f"# {packet['skill_name']} Review",
        "",
        "## Summary",
        "",
        f"- Status: {proposal.get('状态')}",
        f"- Metrics: {proposal.get('核心指标')}",
        f"- Problems: {proposal.get('问题')}",
        f"- Plans: {proposal.get('优化方案')}",
        "",
        "## Actions",
        "",
    ]
    actions = packet.get("actions", [])
    if actions:
        for index, action in enumerate(actions, start=1):
            lines.extend(
                [
                    f"### {index}. {action.get('修改动作')}",
                    "",
                    f"- Target: {action.get('优化对象')}",
                    f"- Problem: {action.get('问题')}",
                    f"- Plan: {action.get('优化方案')}",
                    f"- Evidence: {action.get('典型反馈原文') or action.get('证据摘要')}",
                    f"- Confidence: {action.get('置信度')}",
                    "",
                    "Decision: [ ] approve  [ ] reject  [ ] discuss",
                    "",
                ]
            )
    else:
        lines.extend(["No concrete actions yet.", ""])

    evals = packet.get("eval_seeds", [])
    lines.extend(["## Eval Seeds", ""])
    if evals:
        for index, seed in enumerate(evals, start=1):
            lines.extend(
                [
                    f"### {index}. {seed.get('评估样本')}",
                    "",
                    f"- Feedback: {seed.get('人工反馈')}",
                    f"- Expected: {seed.get('期望行为')}",
                    f"- Checks: {seed.get('检查项')}",
                    "",
                    "Decision: [ ] approve  [ ] reject  [ ] discuss",
                    "",
                ]
            )
    else:
        lines.extend(["No eval seeds yet.", ""])
    return "\n".join(lines)


def _proposal_row(proposal: dict[str, Any]) -> dict[str, Any]:
    metrics = proposal["evidence"]["metrics"]
    evidence = proposal["evidence"]
    clusters = evidence.get("problem_clusters", [])
    recommendations = proposal["recommendations"]
    observation_only = bool(proposal.get("observation_only"))
    return {
        "优化建议": f"{proposal['skill_name']} / {proposal['created_at'][:19]}",
        "技能名称": proposal["skill_name"],
        "状态": "观察中" if observation_only else "待审核",
        "批准": False,
        "决策备注": "",
        "核心指标": (
            f"平均接受轮次={metrics.get('average_rounds_to_acceptance')}; "
            f"重复反馈率={metrics.get('repeat_feedback_rate')}"
        ),
        "证据摘要": evidence.get("problem_summary") or "暂无有效反馈，先观察。",
        "建议摘要": (
            "；".join(f"{display_target(item['target'])}：{item['action']}" for item in recommendations[:3])
            if recommendations
            else "暂无优化建议。"
        ),
        "问题": _proposal_problem_summary(clusters) or "暂无有效反馈。",
        "优化方案": _proposal_plan_summary(clusters) or "暂无优化建议。",
        "问题归纳": evidence.get("problem_summary") or "暂无有效反馈",
        "典型反馈原文": evidence.get("representative_feedback") or "",
        "影响阶段": evidence.get("affected_stages") or "",
        "建议动作": evidence.get("action_summary") or "暂无优化建议",
        "归因说明": evidence.get("attribution_summary") or "",
        "置信度": evidence.get("confidence") or "低",
        "是否需要人工分类": bool(evidence.get("needs_human_classification")),
        "本地路径": "",
    }


def _action_rows(proposal: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    clusters = proposal["evidence"].get("problem_clusters", [])
    for cluster_index, cluster in enumerate(clusters, start=1):
        plan = str(cluster.get("optimization_plan") or "")
        if not plan:
            continue
        rows.append(
            {
                "修改动作": f"{proposal['skill_name']} 问题{cluster_index}",
                "技能名称": proposal["skill_name"],
                "优化对象": display_target(str(cluster.get("target") or "Eval")),
                "状态": "待审核",
                "批准": False,
                "问题": cluster.get("problem") or cluster.get("title") or "",
                "优化方案": plan,
                "动作摘要": plan,
                "证据摘要": f"{cluster.get('title')} x{cluster.get('count')}",
                "预期影响": cluster.get("impact") or proposal["expected_metric_impact"].get("expected_change", ""),
                "问题归纳": cluster.get("title") or "",
                "典型反馈原文": " / ".join(f"“{example}”" for example in cluster.get("examples", [])[:3]),
                "影响阶段": cluster.get("stage_display") or display_stage(str(cluster.get("stage") or "unknown")),
                "归因说明": cluster.get("attribution") or "",
                "置信度": cluster.get("confidence") or "低",
                "是否需要人工分类": bool(cluster.get("needs_human_classification")),
            }
        )
    return rows


def _proposal_problem_summary(clusters: list[dict[str, Any]]) -> str:
    problems = [
        _short_cluster_problem(cluster)
        for cluster in clusters
        if cluster.get("optimization_plan") and (cluster.get("problem_brief") or cluster.get("problem") or cluster.get("title"))
    ]
    return "；".join(problems[:3])


def _proposal_plan_summary(clusters: list[dict[str, Any]]) -> str:
    plans = [str(cluster.get("optimization_plan") or "") for cluster in clusters if cluster.get("optimization_plan")]
    return "；".join(plans[:3])


def _short_cluster_problem(cluster: dict[str, Any]) -> str:
    title = str(cluster.get("problem_brief") or cluster.get("title") or "问题").rstrip("。")
    count = int(cluster.get("count") or 0)
    return f"{title}（{count}次反馈）" if count else title


def _eval_seed_rows(eval_seeds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for seed in eval_seeds:
        rows.append(
            {
                "评估样本": seed["id"],
                "技能名称": seed["skill"],
                "失败标签": display_label(seed["failure_label"]),
                "阶段": display_stage(seed["stage"]),
                "状态": "待审核",
                "批准": False,
                "人工反馈": seed["human_feedback"],
                "上一轮输出摘要": seed.get("assistant_context", ""),
                "期望行为": seed["expected_behavior"],
                "检查项": "；".join(seed["checks"]),
            }
        )
    return rows


def _episode_rows(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for episode in episodes:
        labels = [
            label
            for feedback in episode.get("feedback", [])
            for label in feedback.get("labels", [])
        ]
        raw_feedback = [
            feedback.get("text", "")
            for feedback in episode.get("feedback", [])
            if feedback.get("text")
        ]
        rows.append(
            {
                "执行记录": episode["run_id"],
                "技能名称": episode["skill_name"],
                "执行状态": display_episode_status(episode["status"]),
                "接受轮次": episode["rounds_to_acceptance"],
                "反馈次数": len(episode.get("feedback", [])),
                "反馈标签": ", ".join(display_label(label) for label in labels),
                "典型反馈原文": " / ".join(raw_feedback[:3]),
                "任务摘要": episode.get("task_summary", ""),
                "来源路径": episode.get("source_path", ""),
            }
        )
    return rows


def _label_summary(proposal: dict[str, Any]) -> str:
    labels = proposal["evidence"]["top_feedback_labels"]
    return _label_items_summary(labels) or "暂无反馈标签"


def _label_items_summary(labels: list[dict[str, Any]]) -> str:
    return "；".join(f"{display_label(item['label'])} x{item['count']}" for item in labels)


def read_review_packet(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
