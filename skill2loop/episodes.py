"""Episode extraction from session fixtures or transcript exports."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .taxonomy import classify_feedback


@dataclass
class TraceEvent:
    type: str
    step: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class StructuredFeedback:
    text: str
    labels: list[str]
    stage: str
    severity: int
    rationale: str
    assistant_context: str = ""


@dataclass
class Episode:
    run_id: str
    skill_name: str
    skill_version: str
    invocation_type: str
    task_summary: str
    status: str
    rounds_to_acceptance: int
    inputs: list[str]
    outputs: list[str]
    trace: list[TraceEvent]
    feedback: list[StructuredFeedback]
    created_at: str
    source_path: str

    @property
    def feedback_count(self) -> int:
        return len(self.feedback)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_session(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def episode_from_session(path: Path) -> Episode:
    session = load_session(path)
    transcript = session.get("transcript", [])
    skill_name = session["skill_name"]
    skill_version = session.get("skill_version", "unknown")
    run_id = session.get("run_id") or _stable_run_id(path, session)

    trace: list[TraceEvent] = []
    feedback: list[StructuredFeedback] = []
    last_assistant_context = ""

    for event in transcript:
        role = event.get("role")
        event_type = event.get("type", "message")
        text = event.get("text", "")
        step = event.get("step") or _infer_step(event_type, text)

        if role == "assistant" and event_type in {"decision", "candidate", "revision", "tool_summary"}:
            trace.append(
                TraceEvent(
                    type=event_type,
                    step=step,
                    content=text,
                    metadata=event.get("metadata", {}),
                )
            )
            last_assistant_context = _clip(text, 300)
        elif role == "user" and event_type == "feedback":
            labels = classify_feedback(text)
            for label in labels:
                feedback.append(
                    StructuredFeedback(
                        text=text,
                        labels=[label.label],
                        stage=label.stage,
                        severity=label.severity,
                        rationale=label.rationale,
                        assistant_context=last_assistant_context,
                    )
                )
            trace.append(
                TraceEvent(
                    type="user_feedback",
                    step=step,
                    content=text,
                    metadata={"labels": [label.label for label in labels]},
                )
            )

    return Episode(
        run_id=run_id,
        skill_name=skill_name,
        skill_version=skill_version,
        invocation_type=session.get("invocation_type", "explicit"),
        task_summary=session.get("task_summary", ""),
        status=session.get("status", "unknown"),
        rounds_to_acceptance=int(session.get("rounds_to_acceptance", 0)),
        inputs=session.get("inputs", []),
        outputs=session.get("outputs", []),
        trace=trace,
        feedback=feedback,
        created_at=session.get("created_at") or datetime.now(timezone.utc).isoformat(),
        source_path=str(path),
    )


def _stable_run_id(path: Path, session: dict[str, Any]) -> str:
    digest = hashlib.sha256()
    digest.update(str(path).encode("utf-8"))
    digest.update(json.dumps(session, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return "run_" + digest.hexdigest()[:12]


def _infer_step(event_type: str, text: str) -> str:
    if event_type == "candidate" or "帧" in text:
        return "frame_selection"
    if "标题" in text or "排版" in text:
        return "layout"
    return "unknown"


def _clip(text: str, limit: int) -> str:
    stripped = text.strip().replace("\n", " ")
    return stripped if len(stripped) <= limit else stripped[:limit] + "..."
