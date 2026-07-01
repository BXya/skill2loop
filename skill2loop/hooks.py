"""Hook payload adapters for skill2loop."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .episodes import Episode
from .transcripts import episode_from_jsonl_transcript


class HookPayloadError(ValueError):
    pass


def episode_from_hook_payload(path: Path) -> Episode:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return episode_from_hook_payload_dict(payload, source_path=path)


def episode_from_hook_payload_dict(payload: dict[str, Any], *, source_path: Path | None = None) -> Episode:
    transcript_path = _first_present(payload, "transcript_path", "transcriptPath")
    if not transcript_path:
        raise HookPayloadError("Hook payload must include transcript_path.")

    transcript = Path(transcript_path)
    skill_name = _skill_name(payload) or infer_skill_name_from_transcript(transcript)
    if not skill_name:
        source_hint = f" in {source_path}" if source_path else ""
        raise HookPayloadError(
            "Hook payload must include skill_name or a transcript with a detectable skill reference"
            f"{source_hint}."
        )

    skill_path = _first_present(payload, "skill_path", "skillPath") or infer_skill_path_from_transcript(transcript, skill_name)
    return episode_from_jsonl_transcript(
        transcript,
        skill_name=skill_name,
        skill_version=_first_present(payload, "skill_version", "skillVersion") or "unknown",
        skill_path=skill_path,
        session_id=_first_present(payload, "session_id", "sessionId"),
        invocation_type=_first_present(payload, "invocation_type", "invocationType") or "hook",
        status=payload.get("status", "captured"),
        rounds_to_acceptance=payload.get("rounds_to_acceptance"),
        task_summary=payload.get("task_summary"),
        inputs=payload.get("inputs") or [],
        outputs=payload.get("outputs") or [],
    )


def infer_skill_name_from_transcript(path: Path) -> str | None:
    references = _skill_references_from_transcript(path)
    if not references:
        return None
    return references[-1]["name"]


def infer_skill_path_from_transcript(path: Path, skill_name: str | None = None) -> str | None:
    references = _skill_references_from_transcript(path)
    if skill_name:
        for reference in reversed(references):
            if reference["name"] == skill_name and reference.get("path"):
                return reference["path"]
    for reference in reversed(references):
        if reference.get("path"):
            return reference["path"]
    return None


def _skill_references_from_transcript(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []

    references: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = _row_text(row)
            for reference in _skill_references_from_text(text):
                key = (reference["name"], reference.get("path", ""))
                if key not in seen:
                    seen.add(key)
                    references.append(reference)
    return references


def _row_text(row: dict[str, Any]) -> str:
    payload = row.get("payload", {})
    if not isinstance(payload, dict):
        return ""
    parts: list[str] = []
    message = payload.get("message")
    if isinstance(message, str):
        parts.append(message)
    content = payload.get("content")
    if isinstance(content, str):
        parts.append(content)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                for key in ("text", "input_text", "output_text"):
                    value = item.get(key)
                    if isinstance(value, str):
                        parts.append(value)
    arguments = payload.get("arguments")
    if isinstance(arguments, str):
        parts.append(arguments)
    return "\n".join(parts)


def _skill_references_from_text(text: str) -> list[dict[str, str]]:
    references: list[dict[str, str]] = []
    patterns = [
        re.compile(r"\$([A-Za-z0-9_.:-]+)"),
        re.compile(r"(?:用|调用|使用)\s+([a-z0-9]+(?:-[a-z0-9]+)+)"),
        re.compile(r"(?:用|调用|使用)\s+\$?([A-Za-z0-9_.:-]+)\s*(?:这个\s*)?skill", re.IGNORECASE),
        re.compile(r"/(?:Users|home)/[^\s\]\)\"']+/skills/([^/\s\]\)\"']+)/SKILL\.md"),
        re.compile(r"([A-Za-z0-9_.:-]+)[/\\]SKILL\.md"),
    ]
    for pattern in patterns[:3]:
        for match in pattern.finditer(text):
            name = _clean_skill_name(match.group(1))
            if name:
                references.append({"name": name, "path": ""})
    for pattern in patterns[3:]:
        for match in pattern.finditer(text):
            name = _clean_skill_name(match.group(1))
            if name:
                path = match.group(0) if "SKILL.md" in match.group(0) else ""
                references.append({"name": name, "path": path})
    return references


def _clean_skill_name(value: str) -> str:
    return value.strip().strip("`'\"，。；：,:;.!?)）]")


def _skill_name(payload: dict[str, Any]) -> str | None:
    direct = _first_present(payload, "skill_name", "skillName")
    if direct:
        return direct
    skill = payload.get("skill")
    if isinstance(skill, dict):
        name = skill.get("name")
        if isinstance(name, str) and name:
            return name
    return None


def _first_present(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None
