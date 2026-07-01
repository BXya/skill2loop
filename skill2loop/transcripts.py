"""Parse Codex/Claude-style JSONL transcripts into skill episodes."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .episodes import Episode, StructuredFeedback, TraceEvent
from .clustering import is_meaningful_feedback
from .taxonomy import classify_feedback, looks_like_acceptance, looks_like_feedback


def episode_from_jsonl_transcript(
    path: Path,
    *,
    skill_name: str,
    skill_version: str = "unknown",
    skill_path: str | None = None,
    session_id: str | None = None,
    invocation_type: str = "hook",
    status: str = "captured",
    rounds_to_acceptance: int | None = None,
    task_summary: str | None = None,
    inputs: list[str] | None = None,
    outputs: list[str] | None = None,
) -> Episode:
    transcript = list(_iter_jsonl(path))
    session_meta = _first_payload(transcript, "session_meta")
    run_id = session_id or session_meta.get("id") or _stable_run_id(path, skill_name)
    created_at = session_meta.get("timestamp") or datetime.now(timezone.utc).isoformat()
    version = skill_version
    if version == "unknown" and skill_path:
        version = _skill_version_from_path(Path(skill_path))

    trace: list[TraceEvent] = []
    feedback: list[StructuredFeedback] = []
    user_messages: list[str] = []
    seen_messages: set[tuple[str, str]] = set()
    assistant_seen = False
    accepted = status == "accepted"
    last_assistant_context = ""

    for row in transcript:
        payload = row.get("payload", {})
        item = _normalize_item(row.get("type"), payload)
        if item is None:
            continue

        role, item_type, text, metadata = item
        if not text:
            continue
        if _is_noise_message(text):
            continue

        dedupe_key = (role, text)
        if role in {"user", "assistant"} and dedupe_key in seen_messages:
            continue
        seen_messages.add(dedupe_key)

        if role == "user":
            user_messages.append(text)
            if assistant_seen and looks_like_acceptance(text):
                accepted = True
                trace.append(
                    TraceEvent(
                        type="user_acceptance",
                        step=_infer_step(text),
                        content=_clip(text),
                        metadata={},
                    )
                )
                continue
            if assistant_seen and looks_like_feedback(text):
                if not is_meaningful_feedback(text):
                    continue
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
                        step=_infer_step(text),
                        content=_clip(text),
                        metadata={"labels": [label.label for label in labels]},
                    )
                )
        elif role == "assistant":
            assistant_seen = True
            last_assistant_context = _clip(text, 300)
            trace.append(
                TraceEvent(
                    type="decision",
                    step=_infer_step(text),
                    content=_clip(text),
                    metadata=metadata,
                )
            )
        elif role == "tool":
            trace.append(
                TraceEvent(
                    type=item_type,
                    step=metadata.get("tool_name", "tool"),
                    content=_clip(text),
                    metadata=metadata,
                )
            )

    summary = task_summary or _summarize_task(user_messages)
    inferred_rounds = rounds_to_acceptance
    if inferred_rounds is None:
        inferred_rounds = max(1, len({item.text for item in feedback}) + 1) if feedback else 1

    final_status = "accepted" if accepted else status

    return Episode(
        run_id=str(run_id),
        skill_name=skill_name,
        skill_version=version,
        invocation_type=invocation_type,
        task_summary=summary,
        status=final_status,
        rounds_to_acceptance=int(inferred_rounds),
        inputs=inputs or [],
        outputs=outputs or [],
        trace=trace,
        feedback=feedback,
        created_at=created_at,
        source_path=str(path),
    )


def _iter_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def _first_payload(rows: list[dict[str, Any]], row_type: str) -> dict[str, Any]:
    for row in rows:
        if row.get("type") == row_type:
            payload = row.get("payload", {})
            return payload if isinstance(payload, dict) else {}
    return {}


def _normalize_item(
    row_type: str | None, payload: dict[str, Any]
) -> tuple[str, str, str, dict[str, Any]] | None:
    payload_type = payload.get("type")

    if row_type == "event_msg" and payload_type == "user_message":
        return ("user", "message", _clip(_string(payload.get("message"))), {})

    if row_type == "event_msg" and payload_type == "agent_message":
        return ("assistant", "message", _clip(_string(payload.get("message"))), {"source": "event_msg"})

    if row_type == "response_item" and payload_type == "message":
        role = payload.get("role")
        if role not in {"user", "assistant"}:
            return None
        return (role, "message", _content_to_text(payload.get("content")), {"source": "response_item"})

    if row_type == "response_item" and payload_type == "function_call":
        tool_name = _string(payload.get("name")) or "tool"
        args = _string(payload.get("arguments"))
        return (
            "tool",
            "tool_call",
            f"{tool_name} {args}".strip(),
            {"tool_name": tool_name, "call_id": payload.get("call_id")},
        )

    if row_type == "response_item" and payload_type == "function_call_output":
        return (
            "tool",
            "tool_output",
            _string(payload.get("output")),
            {"call_id": payload.get("call_id")},
        )

    return None


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return _clip(content)
    if not isinstance(content, list):
        return ""

    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        text = item.get("text") or item.get("input_text") or item.get("output_text")
        if isinstance(text, str):
            parts.append(text)
    return _clip("\n".join(parts))


def _string(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _clip(text: str, limit: int = 1200) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + "..."


def _summarize_task(user_messages: list[str]) -> str:
    for message in user_messages:
        if _is_noise_message(message):
            continue
        return _clip(message.replace("\n", " "), 300)
    return ""


def _infer_step(text: str) -> str:
    if any(token in text for token in ["帧", "封面", "脸", "背景", "光线", "闭眼"]):
        return "frame_selection"
    if any(token in text for token in ["标题", "排版", "字号", "bullet", "字体"]):
        return "layout"
    if any(token in text for token in ["测试", "验证", "eval", "metric"]):
        return "evaluation"
    if any(token in text for token in ["interview", "采访", "选题", "大纲", "素材", "切入", "写稿", "稿子"]):
        return "content_workflow"
    return "unknown"


def _is_noise_message(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    noise_prefixes = (
        "# Files mentioned by the user:",
        "# AGENTS.md instructions",
        "<skill>",
        "<environment_context>",
        "<turn_aborted>",
        "<permissions instructions>",
        "<app-context>",
    )
    return any(stripped.startswith(prefix) for prefix in noise_prefixes)


def _stable_run_id(path: Path, skill_name: str) -> str:
    digest = hashlib.sha256()
    digest.update(str(path).encode("utf-8"))
    digest.update(skill_name.encode("utf-8"))
    return "run_" + digest.hexdigest()[:12]


def _skill_version_from_path(path: Path) -> str:
    if path.is_dir():
        skill_file = path / "SKILL.md"
    else:
        skill_file = path
    if not skill_file.exists():
        return "unknown"
    digest = hashlib.sha256(skill_file.read_bytes()).hexdigest()
    return f"sha256:{digest[:16]}"
