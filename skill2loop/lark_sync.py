"""Sync skill2loop review packets to Feishu/Lark Base."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .skills_sync import SKILL_MASTER_FIELDS


SYNC_KEY_FIELD = "同步主键"


@dataclass(frozen=True)
class LarkBaseConfig:
    base_token: str
    proposals_table: str
    actions_table: str
    evals_table: str
    episodes_table: str
    skills_table: str = ""
    member_key: str = ""
    agent_type: str = "Codex"
    link_field: str = "关联技能"


def sync_review_packet(packet: dict[str, Any], config: LarkBaseConfig) -> dict[str, Any]:
    ensure_review_fields(config)
    skill_link = _skill_link_cell_for_packet(packet, config)
    proposal_rows = _sync_rows(
        [packet["proposal"]],
        packet,
        config,
        namespace="优化建议",
        row_key_field="技能名称",
    )
    action_rows = _sync_rows(
        packet["actions"],
        packet,
        config,
        namespace="修改动作",
        row_key_field="修改动作",
    )
    eval_rows = _sync_rows(
        packet["eval_seeds"],
        packet,
        config,
        namespace="评估样本",
        row_key_field="评估样本",
    )
    episode_rows = _sync_rows(
        packet["episodes"],
        packet,
        config,
        namespace="执行记录",
        row_key_field="执行记录",
    )
    results = {
        "proposals": _upsert_rows_by_key(
            config.base_token,
            config.proposals_table,
            _rows_with_skill_link(proposal_rows, config.link_field, skill_link),
            SYNC_KEY_FIELD,
            preserve_on_update=(
                ("批准", "决策备注")
                if str(packet.get("proposal", {}).get("状态") or "") == "观察中"
                else ("状态", "批准", "决策备注")
            ),
        ),
        "actions": _upsert_rows_by_key(
            config.base_token,
            config.actions_table,
            _rows_with_skill_link(action_rows, config.link_field, skill_link),
            SYNC_KEY_FIELD,
            preserve_on_update=("状态", "批准"),
            prune_prefix=_sync_prefix(config, "修改动作", str(packet.get("skill_name") or "")),
        ),
        "eval_seeds": _upsert_rows_by_key(
            config.base_token,
            config.evals_table,
            _rows_with_skill_link(eval_rows, config.link_field, skill_link),
            SYNC_KEY_FIELD,
            preserve_on_update=("状态", "批准"),
            prune_prefix=_sync_prefix(config, "评估样本", str(packet.get("skill_name") or "")),
        ),
        "episodes": _upsert_rows_by_key(
            config.base_token,
            config.episodes_table,
            _rows_with_skill_link(episode_rows, config.link_field, skill_link),
            SYNC_KEY_FIELD,
        ),
    }
    return results


def sync_skill_change_review(row: dict[str, Any], base_token: str, table_id: str) -> dict[str, Any]:
    return _upsert_rows_by_key(
        base_token,
        table_id,
        [row],
        "审核ID",
        preserve_on_update=("状态", "批准", "处理决定", "风险等级", "提交标题", "提交正文", "决策备注"),
    )


def ensure_review_fields(config: LarkBaseConfig) -> dict[str, Any]:
    """Ensure the current review-board schema can display actionable proposals."""

    result = {
        "proposals": _ensure_fields(
            config.base_token,
            config.proposals_table,
            review_proposal_fields(),
        ),
        "actions": _ensure_fields(
            config.base_token,
            config.actions_table,
            review_action_fields(),
        ),
        "eval_seeds": _ensure_fields(
            config.base_token,
            config.evals_table,
            review_eval_fields(),
        ),
        "episodes": _ensure_fields(
            config.base_token,
            config.episodes_table,
            review_episode_fields(),
        ),
    }
    return result


def review_proposal_fields() -> list[dict[str, Any]]:
    return [
        {"name": "优化建议", "type": "text"},
        {"name": SYNC_KEY_FIELD, "type": "text"},
        {"name": "技能名称", "type": "text"},
        _status_field(),
        {"name": "批准", "type": "checkbox"},
        {"name": "决策备注", "type": "text"},
        {"name": "核心指标", "type": "text"},
        {"name": "证据摘要", "type": "text"},
        {"name": "建议摘要", "type": "text"},
        {"name": "问题", "type": "text"},
        {"name": "优化方案", "type": "text"},
        {"name": "问题归纳", "type": "text"},
        {"name": "典型反馈原文", "type": "text"},
        {"name": "影响阶段", "type": "text"},
        {"name": "建议动作", "type": "text"},
        {"name": "归因说明", "type": "text"},
        _confidence_field(),
        {"name": "是否需要人工分类", "type": "checkbox"},
        {"name": "本地路径", "type": "text", "style": {"type": "url"}},
    ]


def review_action_fields() -> list[dict[str, Any]]:
    return [
        {"name": "修改动作", "type": "text"},
        {"name": SYNC_KEY_FIELD, "type": "text"},
        {"name": "技能名称", "type": "text"},
        _target_field(),
        _status_field(),
        {"name": "批准", "type": "checkbox"},
        {"name": "问题", "type": "text"},
        {"name": "优化方案", "type": "text"},
        {"name": "动作摘要", "type": "text"},
        {"name": "证据摘要", "type": "text"},
        {"name": "预期影响", "type": "text"},
        {"name": "问题归纳", "type": "text"},
        {"name": "典型反馈原文", "type": "text"},
        {"name": "影响阶段", "type": "text"},
        {"name": "归因说明", "type": "text"},
        _confidence_field(),
        {"name": "是否需要人工分类", "type": "checkbox"},
    ]


def review_eval_fields() -> list[dict[str, Any]]:
    return [
        {"name": "评估样本", "type": "text"},
        {"name": SYNC_KEY_FIELD, "type": "text"},
        {"name": "技能名称", "type": "text"},
        {"name": "失败标签", "type": "text"},
        {"name": "阶段", "type": "text"},
        _status_field(),
        {"name": "批准", "type": "checkbox"},
        {"name": "人工反馈", "type": "text"},
        {"name": "上一轮输出摘要", "type": "text"},
        {"name": "期望行为", "type": "text"},
        {"name": "检查项", "type": "text"},
    ]


def review_episode_fields() -> list[dict[str, Any]]:
    return [
        {"name": "执行记录", "type": "text"},
        {"name": SYNC_KEY_FIELD, "type": "text"},
        {"name": "技能名称", "type": "text"},
        {"name": "执行状态", "type": "text"},
        {"name": "接受轮次", "type": "number", "style": {"type": "plain", "precision": 0}},
        {"name": "反馈次数", "type": "number", "style": {"type": "plain", "precision": 0}},
        {"name": "反馈标签", "type": "text"},
        {"name": "典型反馈原文", "type": "text"},
        {"name": "任务摘要", "type": "text"},
        {"name": "来源路径", "type": "text"},
    ]


def create_skill_master_table(base_token: str) -> str:
    table = _create_table(base_token, "技能", skill_master_fields())
    return table["data"]["table"]["id"]


def skill_master_fields() -> list[dict[str, Any]]:
    return [
        {"name": "同步实例", "type": "text"},
        {"name": "同步实例ID", "type": "text"},
        {"name": "技能ID", "type": "text"},
        {"name": "技能名称", "type": "text"},
        {"name": "同步成员", "type": "text"},
        {"name": "成员标识", "type": "text"},
        {"name": "来源设备", "type": "text"},
        _agent_type_field(),
        {"name": "来源系统", "type": "text"},
        _tier_field(),
        _sync_status_field(),
        {"name": "是否存在", "type": "checkbox"},
        {"name": "本地路径", "type": "text"},
        {"name": "源根目录", "type": "text"},
        {"name": "当前版本哈希", "type": "text"},
        {"name": "文件数", "type": "number", "style": {"type": "plain", "precision": 0}},
        {"name": "排除文件数", "type": "number", "style": {"type": "plain", "precision": 0}},
        {"name": "最近同步时间", "type": "datetime", "style": {"format": "yyyy-MM-dd HH:mm"}},
        {"name": "技能说明", "type": "text"},
        {"name": "人工说明", "type": "text"},
        {"name": "历史修改建议", "type": "text"},
    ]


def sync_skill_master_rows(rows: list[dict[str, Any]], base_token: str, table_id: str) -> dict[str, Any]:
    """Create/update skill master rows by the stable Chinese key field."""
    if not rows:
        return {"created": 0, "updated": 0, "skipped": True}

    existing = _record_index_by_field(base_token, table_id, "同步实例ID")
    created_rows: list[dict[str, Any]] = []
    updated_count = 0
    for row in rows:
        normalized = {field: row.get(field) for field in SKILL_MASTER_FIELDS}
        record_id = existing.get(str(row.get("同步实例ID") or ""))
        if record_id:
            _record_upsert(base_token, table_id, normalized, record_id=record_id)
            updated_count += 1
        else:
            created_rows.append(normalized)

    created_result = _batch_create(base_token, table_id, created_rows) if created_rows else {"ok": True, "skipped": True}
    return {
        "created": len(created_rows),
        "updated": updated_count,
        "created_result": created_result,
    }


def create_skill_link_field(base_token: str, table_id: str, skills_table_id: str, name: str = "关联技能") -> dict[str, Any]:
    return _run_lark(
        [
            "base",
            "+field-create",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--json",
            json.dumps({"name": name, "type": "link", "link_table": skills_table_id}, ensure_ascii=False),
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def link_rows_to_skill_master(
    base_token: str,
    table_id: str,
    skills_table_id: str,
    *,
    skill_name_field: str,
    link_field: str = "关联技能",
    member_key: str = "",
    agent_type: str = "Codex",
) -> dict[str, Any]:
    """Backfill link cells by matching skill name + member + agent type."""
    skill_index = _skill_record_index(
        base_token,
        skills_table_id,
        member_key=member_key,
        agent_type=agent_type,
    )

    source_records = _list_records(base_token, table_id, [skill_name_field])
    linked = 0
    skipped = 0
    for record in source_records:
        skill_name = str(record["fields"].get(skill_name_field) or "")
        target_id = skill_index.get(skill_name)
        if not target_id:
            skipped += 1
            continue
        _record_upsert(
            base_token,
            table_id,
            {link_field: [{"id": target_id}]},
            record_id=record["record_id"],
        )
        linked += 1
    return {"linked": linked, "skipped": skipped}


def _skill_link_cell_for_packet(packet: dict[str, Any], config: LarkBaseConfig) -> list[dict[str, str]] | None:
    if not config.skills_table:
        return None
    skill_name = str(packet.get("skill_name") or packet.get("proposal", {}).get("技能名称") or "")
    if not skill_name:
        return None
    skill_index = _skill_record_index(
        config.base_token,
        config.skills_table,
        member_key=config.member_key,
        agent_type=config.agent_type,
    )
    record_id = skill_index.get(skill_name)
    if not record_id:
        return None
    return [{"id": record_id}]


def _skill_record_index(
    base_token: str,
    skills_table_id: str,
    *,
    member_key: str = "",
    agent_type: str = "Codex",
) -> dict[str, str]:
    skill_records = _list_records(
        base_token,
        skills_table_id,
        ["技能名称", "成员标识", "Agent类型"],
    )
    skill_index: dict[str, str] = {}
    for record in skill_records:
        fields = record["fields"]
        if member_key and fields.get("成员标识") != member_key:
            continue
        if agent_type and _cell_text(fields.get("Agent类型")) != agent_type:
            continue
        name = str(fields.get("技能名称") or "")
        if name and name not in skill_index:
            skill_index[name] = record["record_id"]
    return skill_index


def _rows_with_skill_link(
    rows: list[dict[str, Any]],
    link_field: str,
    skill_link: list[dict[str, str]] | None,
) -> list[dict[str, Any]]:
    if not skill_link:
        return rows
    return [{**row, link_field: skill_link} for row in rows]


def _sync_rows(
    rows: list[dict[str, Any]],
    packet: dict[str, Any],
    config: LarkBaseConfig,
    *,
    namespace: str,
    row_key_field: str,
) -> list[dict[str, Any]]:
    scope = _sync_scope(config)
    skill_name = str(packet.get("skill_name") or "")
    keyed_rows: list[dict[str, Any]] = []
    for row in rows:
        key_value = str(row.get(row_key_field) or "")
        keyed_rows.append(
            {
                **row,
                SYNC_KEY_FIELD: "::".join([scope, namespace, skill_name, key_value]),
            }
        )
    return keyed_rows


def _sync_scope(config: LarkBaseConfig) -> str:
    member = config.member_key or "unknown-member"
    agent = config.agent_type or "unknown-agent"
    return f"{member}::{agent}"


def _sync_prefix(config: LarkBaseConfig, namespace: str, skill_name: str) -> str:
    return "::".join([_sync_scope(config), namespace, skill_name, ""])


def _cell_text(value: Any) -> str:
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return str(value or "")


def create_review_base(name: str = "skill2loop 审核看板") -> dict[str, Any]:
    return _run_lark(
        [
            "base",
            "+base-create",
            "--name",
            name,
            "--table-name",
            "优化建议",
            "--fields",
            json.dumps(review_proposal_fields(), ensure_ascii=False),
            "--time-zone",
            "Asia/Shanghai",
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def create_skill_change_reviews_table(base_token: str) -> str:
    table = _create_table(
        base_token,
        "技能变更审核",
        [
            {"name": "变更审核", "type": "text"},
            {"name": SYNC_KEY_FIELD, "type": "text"},
            {"name": "审核ID", "type": "text"},
            {"name": "变更ID", "type": "text"},
            {"name": "技能名称", "type": "text"},
            {"name": "来源系统", "type": "text"},
            _status_field(),
            {"name": "批准", "type": "checkbox"},
            _decision_field(),
            _risk_field(),
            {"name": "变更文件统计", "type": "text"},
            {"name": "阻塞信号", "type": "text"},
            {"name": "风险发现", "type": "text"},
            {"name": "提交标题", "type": "text"},
            {"name": "提交正文", "type": "text"},
            {"name": "变更技能ID", "type": "text"},
            {"name": "技能路径", "type": "text"},
            {"name": "Diff路径", "type": "text", "style": {"type": "url"}},
            {"name": "审核JSON路径", "type": "text", "style": {"type": "url"}},
            {"name": "决策JSON路径", "type": "text", "style": {"type": "url"}},
            {"name": "决策备注", "type": "text"},
        ],
    )
    return table["data"]["table"]["id"]


def ensure_review_tables(base_token: str) -> LarkBaseConfig:
    actions = _create_table(
        base_token,
        "修改动作",
        review_action_fields(),
    )
    evals = _create_table(
        base_token,
        "评估样本",
        review_eval_fields(),
    )
    episodes = _create_table(
        base_token,
        "执行记录",
        review_episode_fields(),
    )
    return LarkBaseConfig(
        base_token=base_token,
        proposals_table="优化建议",
        actions_table=actions["data"]["table"]["id"],
        evals_table=evals["data"]["table"]["id"],
        episodes_table=episodes["data"]["table"]["id"],
    )


def _create_table(base_token: str, name: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
    return _run_lark(
        [
            "base",
            "+table-create",
            "--base-token",
            base_token,
            "--name",
            name,
            "--fields",
            json.dumps(fields, ensure_ascii=False),
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def _ensure_fields(base_token: str, table_id: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
    existing_fields = _fields_by_name(base_token, table_id)
    existing = set(existing_fields)
    created: list[str] = []
    skipped: list[str] = []
    updated: list[str] = []
    for field in fields:
        name = str(field.get("name") or "")
        if not name:
            continue
        if name in existing:
            if _field_needs_select_option_update(existing_fields[name], field):
                _update_select_field_options(base_token, table_id, existing_fields[name], field)
                updated.append(name)
            skipped.append(name)
            continue
        _create_field(base_token, table_id, field)
        existing_fields[name] = field
        existing.add(name)
        created.append(name)
    return {"created": created, "updated": updated, "skipped": skipped}


def _field_names(base_token: str, table_id: str) -> set[str]:
    return set(_fields_by_name(base_token, table_id))


def _fields_by_name(base_token: str, table_id: str) -> dict[str, dict[str, Any]]:
    result = _run_lark(
        [
            "base",
            "+field-list",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--as",
            "user",
            "--format",
            "json",
        ]
    )
    return {
        str(field.get("name") or ""): field
        for field in result.get("data", {}).get("fields", [])
        if field.get("name")
    }


def _create_field(base_token: str, table_id: str, field: dict[str, Any]) -> dict[str, Any]:
    return _run_lark(
        [
            "base",
            "+field-create",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--json",
            json.dumps(field, ensure_ascii=False),
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def _field_needs_select_option_update(existing: dict[str, Any], desired: dict[str, Any]) -> bool:
    if existing.get("type") != "select" or desired.get("type") != "select":
        return False
    existing_options = {str(option.get("name") or "") for option in existing.get("options", [])}
    desired_options = {str(option.get("name") or "") for option in desired.get("options", [])}
    return not desired_options.issubset(existing_options)


def _update_select_field_options(
    base_token: str,
    table_id: str,
    existing: dict[str, Any],
    desired: dict[str, Any],
) -> dict[str, Any]:
    existing_options = [
        {"name": option.get("name"), "hue": option.get("hue", "Blue"), "lightness": option.get("lightness", "Lighter")}
        for option in existing.get("options", [])
        if option.get("name")
    ]
    option_names = {str(option["name"]) for option in existing_options}
    for option in desired.get("options", []):
        name = str(option.get("name") or "")
        if name and name not in option_names:
            existing_options.append({"name": name, "hue": option.get("hue", "Blue"), "lightness": option.get("lightness", "Lighter")})
            option_names.add(name)

    body = {
        "name": existing.get("name") or desired.get("name"),
        "type": "select",
        "multiple": bool(existing.get("multiple", desired.get("multiple", False))),
        "options": existing_options,
    }
    return _run_lark(
        [
            "base",
            "+field-update",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--field-id",
            str(existing.get("id") or existing.get("name")),
            "--json",
            json.dumps(body, ensure_ascii=False),
            "--yes",
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def _batch_create(base_token: str, table_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"ok": trueish(True), "skipped": True, "count": 0}
    chunks = []
    for start in range(0, len(rows), 200):
        chunk = rows[start : start + 200]
        fields = list(chunk[0].keys())
        body = {
            "fields": fields,
            "rows": [[row.get(field) for field in fields] for row in chunk],
        }
        chunks.append(
            _run_lark(
                [
                    "base",
                    "+record-batch-create",
                    "--base-token",
                    base_token,
                    "--table-id",
                    table_id,
                    "--json",
                    json.dumps(body, ensure_ascii=False),
                    "--as",
                    "user",
                    "--format",
                    "json",
                ]
            )
        )
    return {"ok": True, "count": len(rows), "chunks": chunks}


def _upsert_rows_by_key(
    base_token: str,
    table_id: str,
    rows: list[dict[str, Any]],
    key_field: str,
    *,
    preserve_on_update: tuple[str, ...] = (),
    prune_prefix: str = "",
) -> dict[str, Any]:
    existing = _record_index_by_field(base_token, table_id, key_field)
    desired_keys = {str(row.get(key_field) or "") for row in rows if row.get(key_field)}
    deleted = 0
    if prune_prefix:
        stale_record_ids = [
            record_id
            for key, record_id in existing.items()
            if key.startswith(prune_prefix) and key not in desired_keys
        ]
        if stale_record_ids:
            _record_delete(base_token, table_id, stale_record_ids)
            deleted = len(stale_record_ids)

    if not rows:
        return {"ok": True, "created": 0, "updated": 0, "deleted": deleted, "skipped": 0, "count": 0}

    created = 0
    updated = 0
    skipped = 0
    for row in rows:
        key = str(row.get(key_field) or "")
        if not key:
            skipped += 1
            continue
        record_id = existing.get(key)
        if record_id:
            patch = {field: value for field, value in row.items() if field not in preserve_on_update}
            if patch:
                _record_upsert(base_token, table_id, patch, record_id=record_id)
            updated += 1
        else:
            _record_upsert(base_token, table_id, row)
            created += 1
    return {
        "ok": True,
        "created": created,
        "updated": updated,
        "deleted": deleted,
        "skipped": skipped,
        "count": len(rows),
    }


def _record_upsert(base_token: str, table_id: str, row: dict[str, Any], record_id: str | None = None) -> dict[str, Any]:
    args = [
        "base",
        "+record-upsert",
        "--base-token",
        base_token,
        "--table-id",
        table_id,
        "--json",
        json.dumps(row, ensure_ascii=False),
        "--as",
        "user",
        "--format",
        "json",
    ]
    if record_id:
        args.extend(["--record-id", record_id])
    return _run_lark(args)


def _record_delete(base_token: str, table_id: str, record_ids: list[str]) -> dict[str, Any]:
    if not record_ids:
        return {"ok": True, "count": 0}
    return _run_lark(
        [
            "base",
            "+record-delete",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--json",
            json.dumps({"record_id_list": record_ids}, ensure_ascii=False),
            "--yes",
            "--as",
            "user",
            "--format",
            "json",
        ]
    )


def _record_index_by_field(base_token: str, table_id: str, field_name: str) -> dict[str, str]:
    index: dict[str, str] = {}
    offset = 0
    while True:
        result = _run_lark(
            [
                "base",
                "+record-list",
                "--base-token",
                base_token,
                "--table-id",
                table_id,
                "--field-id",
                field_name,
                "--offset",
                str(offset),
                "--limit",
                "200",
                "--as",
                "user",
                "--format",
                "json",
            ]
        )
        data = result.get("data", {})
        rows = data.get("data", [])
        record_ids = data.get("record_id_list", [])
        for record_id, row in zip(record_ids, rows):
            if row and row[0]:
                index[str(row[0])] = record_id
        if not data.get("has_more"):
            break
        offset += len(rows)
    return index


def _list_records(base_token: str, table_id: str, fields: list[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    offset = 0
    while True:
        args = [
            "base",
            "+record-list",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--offset",
            str(offset),
            "--limit",
            "200",
            "--as",
            "user",
            "--format",
            "json",
        ]
        for field in fields:
            args.extend(["--field-id", field])
        result = _run_lark(args)
        data = result.get("data", {})
        names = data.get("fields", fields)
        for record_id, row in zip(data.get("record_id_list", []), data.get("data", [])):
            records.append({"record_id": record_id, "fields": dict(zip(names, row))})
        if not data.get("has_more"):
            break
        offset += len(data.get("data", []))
    return records


def _run_lark(args: list[str]) -> dict[str, Any]:
    lark_cli = os.environ.get("SKILL2LOOP_LARK_CLI") or shutil.which("lark-cli")
    if not lark_cli:
        raise RuntimeError("lark-cli not found. Install it or set SKILL2LOOP_LARK_CLI=/path/to/lark-cli.")
    completed = subprocess.run(
        [lark_cli, *args],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr or completed.stdout)
    return json.loads(completed.stdout)


def _status_field() -> dict[str, Any]:
    return {
        "name": "状态",
        "type": "select",
        "options": [
            {"name": "观察中"},
            {"name": "待审核"},
            {"name": "已批准"},
            {"name": "已拒绝"},
            {"name": "需要讨论"},
        ],
    }


def _target_field() -> dict[str, Any]:
    return {
        "name": "优化对象",
        "type": "select",
        "options": [
            {"name": "技能"},
            {"name": "执行框架"},
            {"name": "评估"},
            {"name": "资产"},
            {"name": "Agent"},
        ],
    }


def _decision_field() -> dict[str, Any]:
    return {
        "name": "处理决定",
        "type": "select",
        "options": [
            {"name": "接受提交"},
            {"name": "需要人工审核"},
            {"name": "拒绝"},
            {"name": "忽略"},
        ],
    }


def _risk_field() -> dict[str, Any]:
    return {
        "name": "风险等级",
        "type": "select",
        "options": [
            {"name": "低"},
            {"name": "中"},
            {"name": "高"},
        ],
    }


def _confidence_field() -> dict[str, Any]:
    return {
        "name": "置信度",
        "type": "select",
        "options": [
            {"name": "高"},
            {"name": "中"},
            {"name": "低"},
        ],
    }


def _agent_type_field() -> dict[str, Any]:
    return {
        "name": "Agent类型",
        "type": "select",
        "options": [
            {"name": "Codex"},
            {"name": "Codex 系统"},
            {"name": "Claude"},
            {"name": "Agent"},
            {"name": "OpenAI"},
            {"name": "其他"},
        ],
    }


def _tier_field() -> dict[str, Any]:
    return {
        "name": "层级",
        "type": "select",
        "options": [
            {"name": "线上"},
            {"name": "内置"},
            {"name": "未知"},
        ],
    }


def _sync_status_field() -> dict[str, Any]:
    return {
        "name": "同步状态",
        "type": "select",
        "options": [
            {"name": "正常"},
            {"name": "已变更"},
            {"name": "待审核"},
            {"name": "已停用"},
            {"name": "缺失"},
        ],
    }


def trueish(value: bool) -> bool:
    return value
