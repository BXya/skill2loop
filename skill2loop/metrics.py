"""Per-skill metrics aggregation."""

from __future__ import annotations

from collections import Counter
from typing import Any


def aggregate_skill_metrics(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    if not episodes:
        return {
            "episode_count": 0,
            "acceptance_rate": 0,
            "first_pass_acceptance_rate": 0,
            "average_rounds_to_acceptance": 0,
            "average_feedback_count": 0,
            "repeat_feedback_rate": 0,
            "top_feedback_labels": [],
        }

    accepted = [item for item in episodes if item["status"] == "accepted"]
    first_pass = [
        item
        for item in accepted
        if int(item.get("rounds_to_acceptance", 0)) <= 1 and len(item.get("feedback", [])) == 0
    ]
    rounds = [int(item.get("rounds_to_acceptance", 0)) for item in episodes]
    feedback_counts = [len(item.get("feedback", [])) for item in episodes]
    labels = [
        label
        for item in episodes
        for feedback in item.get("feedback", [])
        for label in feedback.get("labels", [])
    ]
    label_counts = Counter(labels)
    repeated_labels = sum(count for count in label_counts.values() if count > 1)
    total_labels = sum(label_counts.values())

    return {
        "episode_count": len(episodes),
        "acceptance_rate": round(len(accepted) / len(episodes), 4),
        "first_pass_acceptance_rate": round(len(first_pass) / len(episodes), 4),
        "average_rounds_to_acceptance": round(sum(rounds) / len(rounds), 2),
        "average_feedback_count": round(sum(feedback_counts) / len(feedback_counts), 2),
        "repeat_feedback_rate": round(repeated_labels / total_labels, 4) if total_labels else 0,
        "top_feedback_labels": [
            {"label": label, "count": count} for label, count in label_counts.most_common(10)
        ],
    }
