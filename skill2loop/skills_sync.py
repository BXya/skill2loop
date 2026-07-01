"""Bridge external skills-sync data into skill2loop review flows."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

from .storage import SkillStore


DECISIONS = {"accept_commit", "needs_human_review", "reject", "ignore"}
RISK_LEVELS = {"low", "medium", "high"}

SKILL_MASTER_FIELDS = [
    "同步实例",
    "同步实例ID",
    "技能ID",
    "技能名称",
    "同步成员",
    "成员标识",
    "来源设备",
    "Agent类型",
    "来源系统",
    "层级",
    "同步状态",
    "是否存在",
    "本地路径",
    "源根目录",
    "当前版本哈希",
    "文件数",
    "排除文件数",
    "最近同步时间",
    "技能说明",
    "人工说明",
    "历史修改建议",
]


def read_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return data if isinstance(data, dict) else {}


def read_skills_sync_review(path: Path) -> dict[str, Any]:
    return read_json_file(path)


def read_skills_sync_state(path: Path) -> dict[str, Any]:
    return read_json_file(path.expanduser())


def read_skills_sync_config(path: Path | None) -> dict[str, Any]:
    if not path:
        return {}
    return read_json_file(path.expanduser())


def default_device_name() -> str:
    return socket.gethostname()


def skill_master_rows_from_state(
    state: dict[str, Any],
    *,
    member_name: str,
    member_key: str = "",
    device_name: str = "",
    config: dict[str, Any] | None = None,
    synced_at: str = "",
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Flatten skills-sync current.json into Lark/Feishu Base master rows.

    The skill name is intentionally not the primary identity. A team can have
    the same skill name in multiple agents and from multiple members, so the
    stable key is member + source system + skills-sync skill_id.
    """
    member_name = member_name.strip() or "未知成员"
    member_key = member_key.strip() or _member_key_from_name(member_name)
    device_name = device_name.strip() or default_device_name()
    synced_at = synced_at or state.get("updated_at") or state.get("created_at") or ""
    config = config or {}

    skills = state.get("skills", {})
    if not isinstance(skills, dict):
        return []

    rows: list[dict[str, Any]] = []
    for item in skills.values():
        if not isinstance(item, dict):
            continue
        rows.append(
            skill_master_row(
                item,
                member_name=member_name,
                member_key=member_key,
                device_name=device_name,
                config=config,
                synced_at=synced_at,
            )
        )
        if limit and len(rows) >= limit:
            break
    return rows


def skill_master_row(
    skill: dict[str, Any],
    *,
    member_name: str,
    member_key: str,
    device_name: str,
    config: dict[str, Any] | None = None,
    synced_at: str = "",
) -> dict[str, Any]:
    skill_id = str(skill.get("skill_id") or "")
    skill_name = str(skill.get("skill_name") or skill_id or "unknown")
    source_system = str(skill.get("source_system") or "")
    instance_id = f"{member_key}::{source_system}::{skill_id}"
    agent_type = agent_type_from_source(source_system)
    tier = infer_source_tier(skill, config or {})
    exists = bool(skill.get("exists", False))
    files = skill.get("files") if isinstance(skill.get("files"), dict) else {}
    excluded = skill.get("excluded") if isinstance(skill.get("excluded"), list) else []

    return {
        "同步实例": f"{member_name} / {agent_type} / {skill_name}",
        "同步实例ID": instance_id,
        "技能ID": skill_id,
        "技能名称": skill_name,
        "同步成员": member_name,
        "成员标识": member_key,
        "来源设备": device_name,
        "Agent类型": agent_type,
        "来源系统": source_system,
        "层级": tier,
        "同步状态": "正常" if exists else "缺失",
        "是否存在": exists,
        "本地路径": str(skill.get("skill_root") or ""),
        "源根目录": str(skill.get("source_root") or ""),
        "当前版本哈希": str(skill.get("tree_hash") or ""),
        "文件数": len(files),
        "排除文件数": len(excluded),
        "最近同步时间": _feishu_datetime(synced_at),
        "技能说明": read_skill_description(Path(str(skill.get("skill_root") or ""))),
        "人工说明": "",
        "历史修改建议": "",
    }


def agent_type_from_source(source_system: str) -> str:
    source = source_system.lower()
    if "codex-system" in source:
        return "Codex 系统"
    if "codex" in source:
        return "Codex"
    if "claude" in source:
        return "Claude"
    if "agent" in source:
        return "Agent"
    if "openai" in source:
        return "OpenAI"
    return "其他"


def infer_source_tier(skill: dict[str, Any], config: dict[str, Any]) -> str:
    roots = config.get("sourceRoots", [])
    if not isinstance(roots, list):
        return _tier_zh("unknown")
    skill_root = Path(str(skill.get("skill_root") or "")).expanduser()
    source_system = str(skill.get("source_system") or "")
    matches: list[tuple[int, str]] = []
    for root in roots:
        if not isinstance(root, dict):
            continue
        if root.get("sourceSystem") != source_system:
            continue
        raw_path = str(root.get("path") or "")
        if not raw_path:
            continue
        root_path = Path(raw_path).expanduser()
        if _is_relative_to(skill_root, root_path):
            matches.append((len(str(root_path)), _tier_zh(str(root.get("tier") or "unknown"))))
    if not matches:
        return _tier_zh("unknown")
    return sorted(matches, reverse=True)[0][1]


def read_skill_description(skill_root: Path) -> str:
    skill_md = skill_root / "SKILL.md"
    if not skill_md.exists():
        return ""
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                stripped = line.strip()
                if stripped.startswith("description:"):
                    return stripped.split(":", 1)[1].strip().strip('"')
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:240]
    return ""


def skills_sync_review_row(review: dict[str, Any]) -> dict[str, Any]:
    """Flatten a skills-sync review packet into one Base-friendly row."""
    event = review.get("event", {})
    risk = review.get("risk", {})
    counts = risk.get("counts", {})
    paths = review.get("paths", {})
    skill_name = event.get("skill_name") or event.get("skill_id") or "unknown"

    return {
        "变更审核": f"{skill_name} / {review.get('review_id', '')}",
        "审核ID": review.get("review_id", ""),
        "变更ID": review.get("change_id", ""),
        "技能名称": skill_name,
        "来源系统": event.get("source_system", ""),
        "状态": "待审核",
        "批准": False,
        "处理决定": "需要人工审核",
        "风险等级": _risk_level_zh(infer_risk_level(review)),
        "变更文件统计": _count_summary(counts),
        "阻塞信号": _risk_summary(risk.get("blocking", [])),
        "风险发现": _risk_summary(risk.get("findings", [])),
        "提交标题": f"更新技能 {skill_name}",
        "提交正文": "",
        "变更技能ID": event.get("skill_id", ""),
        "技能路径": event.get("skill_root", ""),
        "Diff路径": paths.get("diff_patch", ""),
        "审核JSON路径": paths.get("review_json", ""),
        "决策JSON路径": paths.get("decision_json", ""),
        "决策备注": "",
    }


def infer_risk_level(review: dict[str, Any]) -> str:
    risk = review.get("risk", {})
    if risk.get("blocking"):
        return "high"
    counts = risk.get("counts", {})
    if risk.get("findings") or int(counts.get("deleted", 0) or 0) or int(counts.get("files", 0) or 0) > 10:
        return "medium"
    return "low"


def decision_from_review_row(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a human-edited Base row back to skills-sync decision.json."""
    explicit_decision = str(row.get("Decision") or row.get("处理决定") or "").strip()
    status = str(row.get("Status") or row.get("状态") or "").strip().lower()
    approve = bool(row.get("Approve") or row.get("批准"))

    if approve or status in {"approved", "已批准"}:
        decision = "accept_commit"
    elif status in {"rejected", "已拒绝"}:
        decision = "reject"
    elif status in {"needs discussion", "needs human review", "需要讨论", "待审核"}:
        decision = "needs_human_review"
    elif status in {"ignored", "已忽略"}:
        decision = "ignore"
    elif explicit_decision in DECISIONS:
        decision = explicit_decision
    elif explicit_decision in {"接受提交", "批准提交"}:
        decision = "accept_commit"
    elif explicit_decision in {"需要人工审核", "需要讨论"}:
        decision = "needs_human_review"
    elif explicit_decision in {"拒绝"}:
        decision = "reject"
    elif explicit_decision in {"忽略"}:
        decision = "ignore"
    else:
        decision = "needs_human_review"

    risk_level = _risk_level_en(str(row.get("Risk Level") or row.get("风险等级") or "medium").strip())
    if risk_level not in RISK_LEVELS:
        risk_level = "medium"

    changed_skill_ids = [
        item.strip()
        for item in str(row.get("Changed Skill IDs") or row.get("变更技能ID") or "").split(",")
        if item.strip()
    ]
    findings = [
        item.strip()
        for item in str(row.get("Risk Findings") or row.get("风险发现") or row.get("Decision Note") or row.get("决策备注") or "").split(";")
        if item.strip() and item.strip().lower() != "none"
    ]

    return {
        "decision": decision,
        "risk_level": risk_level,
        "commit_title": str(row.get("Commit Title") or row.get("提交标题") or f"更新技能 {row.get('Skill') or row.get('技能名称') or 'unknown'}").strip(),
        "commit_body": str(row.get("Commit Body") or row.get("提交正文") or row.get("Decision Note") or row.get("决策备注") or "").strip(),
        "findings": findings,
        "changed_skill_ids": changed_skill_ids,
    }


def write_decision_json(decision: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(output_path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(decision, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    tmp.replace(output_path)
    return output_path


def ingest_skills_sync_review(
    store: SkillStore,
    review: dict[str, Any],
    decision: dict[str, Any] | None = None,
    result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row = skills_sync_review_row(review)
    skill_name = row["技能名称"]
    review_id = row["审核ID"]
    base_dir = f"sync-reviews/{review_id}"
    decision_value = str((decision or {}).get("decision") or "needs_human_review").strip()
    approved = bool(row["批准"]) or decision_value == "accept_commit"
    status = "已批准" if approved else ("已拒绝" if decision_value == "reject" else row["状态"])

    saved_review = store.save_json(skill_name, f"{base_dir}/review.json", review)
    saved_decision = store.save_json(skill_name, f"{base_dir}/decision.json", decision or {})
    saved_result = store.save_json(skill_name, f"{base_dir}/result.json", result or {})
    summary = {
        "review_id": review_id,
        "change_id": row["变更ID"],
        "skill_name": skill_name,
        "source": row["来源系统"],
        "decision": decision_value,
        "risk_level": _risk_level_en(row["风险等级"]),
        "status": status,
        "approve": approved,
        "commit_hash": (result or {}).get("commit_hash", ""),
        "committed": bool((result or {}).get("committed", False)),
        "reason": (result or {}).get("reason", ""),
        "blocking_signal_count": len(review.get("risk", {}).get("blocking", [])),
        "finding_count": len(review.get("risk", {}).get("findings", [])),
        "created_at": review.get("created_at", ""),
    }
    saved_summary = store.save_json(skill_name, f"{base_dir}/summary.json", summary)
    store.save_sync_review(
        {
            "review_id": review_id,
            "skill_name": skill_name,
            "source_system": row["来源系统"],
            "change_id": row["变更ID"],
            "decision": summary["decision"],
            "risk_level": summary["risk_level"],
            "status": summary["status"],
            "approved": bool(summary["approve"]),
            "committed": summary["committed"],
            "commit_hash": summary["commit_hash"],
            "created_at": summary["created_at"] or review.get("event", {}).get("detected_at", ""),
            "review_path": str(saved_review),
            "decision_path": str(saved_decision),
            "result_path": str(saved_result),
            "summary_path": str(saved_summary),
            "summary": summary,
        }
    )

    return {
        "skill": skill_name,
        "review_id": review_id,
        "saved": {
            "review": str(saved_review),
            "decision": str(saved_decision),
            "result": str(saved_result),
            "summary": str(saved_summary),
        },
        "summary": summary,
    }


def review_decision_path(review: dict[str, Any], fallback_review_path: Path | None = None) -> Path:
    raw = review.get("paths", {}).get("decision_json")
    if raw:
        return Path(raw)
    if fallback_review_path:
        return fallback_review_path.parent / "decision.json"
    raise ValueError("skills-sync review packet does not include paths.decision_json")


def _count_summary(counts: dict[str, Any]) -> str:
    return (
        f"新增 {counts.get('added', 0)}；"
        f"修改 {counts.get('modified', 0)}；"
        f"删除 {counts.get('deleted', 0)}；"
        f"文件数 {counts.get('files', 0)}"
    )


def _risk_summary(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "无"
    parts = []
    for row in rows[:5]:
        path = row.get("path", "")
        message = row.get("message", "")
        kind = _risk_type_zh(str(row.get("type", "risk")))
        parts.append(" ".join(item for item in (kind, path, message) if item))
    extra = len(rows) - len(parts)
    if extra > 0:
        parts.append(f"另有 {extra} 条")
    return "；".join(parts)


def _member_key_from_name(member_name: str) -> str:
    return (
        member_name.strip()
        .lower()
        .replace(" ", "-")
        .replace("/", "-")
        .replace("::", "-")
    ) or "unknown-member"


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _feishu_datetime(value: str) -> str:
    if not value:
        return ""
    return value.replace("T", " ").replace("Z", "")[:19]


def _risk_level_zh(value: str) -> str:
    return {"low": "低", "medium": "中", "high": "高"}.get(value, value)


def _risk_level_en(value: str) -> str:
    lowered = value.lower()
    return {"低": "low", "中": "medium", "高": "high"}.get(value, lowered)


def _risk_type_zh(value: str) -> str:
    return {
        "risk": "风险",
        "blocking": "阻塞",
        "finding": "发现",
        "warning": "警告",
    }.get(value.lower(), value)


def _tier_zh(value: str) -> str:
    normalized = value.strip().lower()
    return {
        "live": "线上",
        "bundled": "内置",
        "unknown": "未知",
        "线上": "线上",
        "内置": "内置",
        "未知": "未知",
    }.get(normalized, "未知")
