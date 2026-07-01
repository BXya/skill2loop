"""Generate attribution and optimization proposals from episode evidence."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from .clustering import (
    actions_summary,
    attribution_summary,
    cluster_feedback,
    cluster_summary,
    confidence_summary,
    examples_summary,
    meaningful_feedback_items,
    needs_human_classification,
    stages_summary,
)
from .taxonomy import attribution_for_label, display_label, display_target


def build_proposal(skill_name: str, episodes: list[dict[str, Any]], metrics: dict[str, Any]) -> dict[str, Any]:
    feedback_items = meaningful_feedback_items(episodes, skill_name=skill_name)
    problem_clusters = cluster_feedback(feedback_items)
    label_counts = Counter(
        label
        for item in feedback_items
        for label in item.labels
        if label != "unclassified_feedback"
    )
    attribution_counts: dict[str, int] = defaultdict(int)
    for label, count in label_counts.items():
        for target in attribution_for_label(label):
            attribution_counts[target] += count
    for cluster in problem_clusters:
        target = str(cluster.get("target") or "Eval")
        attribution_counts[target] += int(cluster.get("count") or 1)

    top_labels = [{"label": label, "count": count} for label, count in label_counts.most_common(5)]
    recommendations = _recommendations_from_clusters(problem_clusters)
    observation_only = not feedback_items

    return {
        "skill_name": skill_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "观察中" if observation_only else "待审核",
        "observation_only": observation_only,
        "evidence": {
            "episode_count": len(episodes),
            "metrics": metrics,
            "top_feedback_labels": top_labels,
            "meaningful_feedback_count": len(feedback_items),
            "problem_clusters": problem_clusters,
            "problem_summary": cluster_summary(problem_clusters),
            "representative_feedback": examples_summary(problem_clusters),
            "affected_stages": stages_summary(problem_clusters),
            "action_summary": actions_summary(problem_clusters),
            "attribution_summary": attribution_summary(problem_clusters),
            "confidence": confidence_summary(problem_clusters),
            "needs_human_classification": needs_human_classification(problem_clusters),
        },
        "attribution": [
            {"target": target, "weight": count}
            for target, count in sorted(attribution_counts.items(), key=lambda item: item[1], reverse=True)
        ],
        "recommendations": recommendations,
        "expected_metric_impact": _expected_impact(label_counts, metrics),
        "merge_policy": "manual_review_required",
    }


def proposal_markdown(proposal: dict[str, Any]) -> str:
    lines = [
        f"# {proposal['skill_name']} 优化建议",
        "",
        "## 证据",
        "",
        f"- 执行记录数：{proposal['evidence']['episode_count']}",
        f"- 接受率：{proposal['evidence']['metrics'].get('acceptance_rate')}",
        f"- 平均接受轮次：{proposal['evidence']['metrics'].get('average_rounds_to_acceptance')}",
        f"- 重复反馈率：{proposal['evidence']['metrics'].get('repeat_feedback_rate')}",
        f"- 有效反馈数：{proposal['evidence'].get('meaningful_feedback_count', 0)}",
        "",
        "## 问题归纳",
        "",
    ]
    clusters = proposal["evidence"].get("problem_clusters", [])
    if clusters:
        for item in clusters:
            lines.append(f"- {item['title']} x{item['count']}：{item['impact']}")
            for example in item.get("examples", [])[:2]:
                lines.append(f"  - 典型反馈：{example}")
    else:
        lines.append("- 暂无有效反馈，先观察，不生成修改动作。")

    labels = proposal["evidence"].get("top_feedback_labels", [])
    if labels:
        lines.extend(["", "## 已识别标签", ""])
        for item in labels:
            lines.append(f"- {display_label(item['label'])}: {item['count']}")

    lines.extend(["", "## 归因", ""])
    for item in proposal["attribution"]:
        lines.append(f"- {display_target(item['target'])}: {item['weight']}")

    lines.extend(["", "## 修改建议", ""])
    if proposal["recommendations"]:
        for item in proposal["recommendations"]:
            lines.append(f"- [{display_target(item['target'])}] {item['action']}")
    else:
        lines.append("- 暂无优化建议。")

    lines.extend(["", "## 合并策略", "", "必须人工审核后再执行修改。", ""])
    return "\n".join(lines)


def _recommendations_from_clusters(clusters: list[dict[str, Any]]) -> list[dict[str, str]]:
    recs: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for cluster in clusters:
        target = str(cluster.get("target") or "Eval")
        action = str(cluster.get("optimization_plan") or "")
        if not action:
            continue
        key = (target, action)
        if key in seen:
            continue
        seen.add(key)
        recs.append(
            {
                "target": target,
                "action": action,
                "problem": str(cluster.get("problem") or cluster.get("title") or ""),
                "evidence": " / ".join(str(example) for example in cluster.get("examples", [])[:2]),
                "stage": str(cluster.get("stage") or "unknown"),
                "confidence": str(cluster.get("confidence") or "低"),
                "needs_human_classification": str(bool(cluster.get("needs_human_classification"))),
                "attribution": str(cluster.get("attribution") or ""),
            }
        )
    return recs


def _expected_impact(label_counts: Counter[str], metrics: dict[str, Any]) -> dict[str, Any]:
    if not label_counts:
        return {"confidence": "低", "reason": "还没有可用的已分类反馈。"}
    return {
        "confidence": "中",
        "primary_metric": "rounds_to_acceptance",
        "expected_change": "减少重复反馈，降低平均接受轮次。",
        "baseline_average_rounds": metrics.get("average_rounds_to_acceptance"),
    }
