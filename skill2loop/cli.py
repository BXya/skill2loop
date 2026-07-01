"""Command line interface for skill2loop."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .episodes import episode_from_session
from .evals import eval_seeds_from_episodes
from .hooks import HookPayloadError, episode_from_hook_payload, episode_from_hook_payload_dict
from .metrics import aggregate_skill_metrics
from .proposals import build_proposal, proposal_markdown
from .lark_sync import (
    LarkBaseConfig,
    create_skill_link_field,
    create_skill_master_table,
    create_review_base,
    create_skill_change_reviews_table,
    ensure_review_tables,
    link_rows_to_skill_master,
    sync_review_packet,
    sync_skill_master_rows,
    sync_skill_change_review,
)
from .review import build_review_packet, save_review_markdown, save_review_packet
from .skills_sync import (
    decision_from_review_row,
    ingest_skills_sync_review,
    read_json_file,
    read_skills_sync_config,
    read_skills_sync_review,
    read_skills_sync_state,
    review_decision_path,
    skill_master_rows_from_state,
    skills_sync_review_row,
    write_decision_json,
)
from .storage import SkillStore
from .transcripts import episode_from_jsonl_transcript


def main() -> None:
    parser = argparse.ArgumentParser(prog="skill2loop")
    parser.add_argument("--store", dest="global_store", help="Path to skill2loop store")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser("ingest", help="Ingest a session fixture")
    ingest_parser.add_argument("--store", help="Path to skill2loop store")
    ingest_parser.add_argument("--input", required=True, help="Path to session JSON")

    hook_parser = subparsers.add_parser("ingest-hook", help="Ingest a hook payload with transcript_path")
    hook_parser.add_argument("--store", help="Path to skill2loop store")
    hook_parser.add_argument("--payload", required=True, help="Path to hook payload JSON")

    hook_run_parser = subparsers.add_parser("hook-run", help="Safe non-blocking hook entrypoint")
    hook_run_parser.add_argument("--store", help="Path to skill2loop store")
    hook_run_parser.add_argument("--payload", help="Path to hook payload JSON; defaults to stdin")
    hook_run_parser.add_argument("--skill", help="Override/inject skill name when the hook payload cannot infer it")
    hook_run_parser.add_argument("--base-token", default=os.environ.get("SKILL2LOOP_LARK_BASE_TOKEN", ""))
    hook_run_parser.add_argument("--proposals-table", default=os.environ.get("SKILL2LOOP_LARK_PROPOSALS_TABLE", ""))
    hook_run_parser.add_argument("--actions-table", default=os.environ.get("SKILL2LOOP_LARK_ACTIONS_TABLE", ""))
    hook_run_parser.add_argument("--evals-table", default=os.environ.get("SKILL2LOOP_LARK_EVALS_TABLE", ""))
    hook_run_parser.add_argument("--episodes-table", default=os.environ.get("SKILL2LOOP_LARK_EPISODES_TABLE", ""))
    hook_run_parser.add_argument("--skills-table", default=os.environ.get("SKILL2LOOP_LARK_SKILLS_TABLE", ""))
    hook_run_parser.add_argument("--member-key", default=os.environ.get("SKILL2LOOP_MEMBER_KEY", ""))
    hook_run_parser.add_argument("--agent-type", default=os.environ.get("SKILL2LOOP_AGENT_TYPE", ""))
    hook_run_parser.add_argument("--no-lark-sync", action="store_true", help="Force local-only mode even when external board config is present")
    hook_run_parser.add_argument("--log", default=os.environ.get("SKILL2LOOP_HOOK_LOG", ""))

    transcript_parser = subparsers.add_parser("ingest-transcript", help="Ingest a Codex/Claude JSONL transcript")
    transcript_parser.add_argument("--store", help="Path to skill2loop store")
    transcript_parser.add_argument("--transcript", required=True, help="Path to transcript JSONL")
    transcript_parser.add_argument("--skill", required=True, help="Skill name to attribute this transcript to")
    transcript_parser.add_argument("--skill-path", help="Optional path to the skill or SKILL.md")
    transcript_parser.add_argument("--status", default="captured", help="Episode status")
    transcript_parser.add_argument("--rounds-to-acceptance", type=int, help="Known rounds to acceptance")

    metrics_parser = subparsers.add_parser("metrics", help="Aggregate per-skill metrics")
    metrics_parser.add_argument("--store", help="Path to skill2loop store")
    metrics_parser.add_argument("--skill", help="Optional skill name")

    evals_parser = subparsers.add_parser("evals", help="Generate eval seeds")
    evals_parser.add_argument("--store", help="Path to skill2loop store")
    evals_parser.add_argument("--skill", required=True, help="Skill name")

    proposal_parser = subparsers.add_parser("propose", help="Generate an optimization proposal")
    proposal_parser.add_argument("--store", help="Path to skill2loop store")
    proposal_parser.add_argument("--skill", required=True, help="Skill name")

    review_parser = subparsers.add_parser("review-packet", help="Generate a review packet for humans")
    review_parser.add_argument("--store", help="Path to skill2loop store")
    review_parser.add_argument("--skill", required=True, help="Skill name")

    review_export_parser = subparsers.add_parser("review-export", help="Export a local Markdown review file")
    review_export_parser.add_argument("--store", help="Path to skill2loop store")
    review_export_parser.add_argument("--skill", required=True, help="Skill name")
    review_export_parser.add_argument("--out", help="Output Markdown path; defaults to <store>/skills/<skill>/review/review.md")

    lark_create_parser = subparsers.add_parser("lark-create", help="Create an optional Lark/Feishu Base review board")
    lark_create_parser.add_argument("--name", default="skill2loop 审核看板", help="Base name")

    lark_sync_parser = subparsers.add_parser("lark-sync", help="Sync review packet to an optional Lark/Feishu Base")
    lark_sync_parser.add_argument("--store", help="Path to skill2loop store")
    lark_sync_parser.add_argument("--skill", required=True, help="Skill name")
    lark_sync_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")
    lark_sync_parser.add_argument("--proposals-table", default="优化建议", help="Proposals table name or id")
    lark_sync_parser.add_argument("--actions-table", required=True, help="Actions table id")
    lark_sync_parser.add_argument("--evals-table", required=True, help="Eval Seeds table id")
    lark_sync_parser.add_argument("--episodes-table", required=True, help="Episodes table id")
    lark_sync_parser.add_argument("--skills-table", default="", help="Optional 技能 table id for 关联技能")
    lark_sync_parser.add_argument("--member-key", default="", help="Only link to this member in 技能 table")
    lark_sync_parser.add_argument("--agent-type", default="Codex", help="Only link to this Agent type in 技能 table")

    lark_skills_table_parser = subparsers.add_parser(
        "lark-add-skills-table",
        help="Add a skill master table to an existing Lark/Feishu Base",
    )
    lark_skills_table_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")

    lark_sync_skills_parser = subparsers.add_parser(
        "lark-sync-skills",
        help="Sync a skills-sync current.json into the skill master table",
    )
    lark_sync_skills_parser.add_argument("--state-json", required=True, help="Path to skills-sync state/current.json")
    lark_sync_skills_parser.add_argument("--config-json", help="Path to skills-sync config.json")
    lark_sync_skills_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")
    lark_sync_skills_parser.add_argument("--table-id", required=True, help="技能 table id")
    lark_sync_skills_parser.add_argument("--member-name", required=True, help="同步成员/员工姓名")
    lark_sync_skills_parser.add_argument("--member-key", default="", help="Stable member identifier, e.g. email or username")
    lark_sync_skills_parser.add_argument("--device-name", default="", help="Optional device name for debugging")
    lark_sync_skills_parser.add_argument("--limit", type=int, help="Optional limit for smoke tests")

    lark_add_skill_link_parser = subparsers.add_parser(
        "lark-add-skill-link",
        help="Add a 关联技能 field from a table to the 技能 master table",
    )
    lark_add_skill_link_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")
    lark_add_skill_link_parser.add_argument("--table-id", required=True, help="Source table id")
    lark_add_skill_link_parser.add_argument("--skills-table", required=True, help="技能 table id")
    lark_add_skill_link_parser.add_argument("--name", default="关联技能", help="Link field name")

    lark_backfill_skill_link_parser = subparsers.add_parser(
        "lark-backfill-skill-link",
        help="Backfill 关联技能 by matching 技能名称 to the skill master table",
    )
    lark_backfill_skill_link_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")
    lark_backfill_skill_link_parser.add_argument("--table-id", required=True, help="Source table id")
    lark_backfill_skill_link_parser.add_argument("--skills-table", required=True, help="技能 table id")
    lark_backfill_skill_link_parser.add_argument("--skill-name-field", default="技能名称", help="Field containing skill display name")
    lark_backfill_skill_link_parser.add_argument("--link-field", default="关联技能", help="Link field name")
    lark_backfill_skill_link_parser.add_argument("--member-key", default="", help="Only link to this member")
    lark_backfill_skill_link_parser.add_argument("--agent-type", default="Codex", help="Only link to this Agent type")

    skills_sync_review_parser = subparsers.add_parser(
        "skills-sync-review-row",
        help="Convert a skills-sync review.json into a Base-friendly row",
    )
    skills_sync_review_parser.add_argument("--review-json", required=True, help="Path to skills-sync review.json")
    skills_sync_review_parser.add_argument("--out", help="Optional output JSON path")

    skills_sync_decision_parser = subparsers.add_parser(
        "skills-sync-write-decision",
        help="Write skills-sync decision.json from human review fields",
    )
    skills_sync_decision_parser.add_argument("--review-json", required=True, help="Path to skills-sync review.json")
    skills_sync_decision_parser.add_argument("--decision", choices=["accept_commit", "needs_human_review", "reject", "ignore"])
    skills_sync_decision_parser.add_argument("--approve", action="store_true", help="Shortcut for decision=accept_commit")
    skills_sync_decision_parser.add_argument("--status", default="待审核", help="Human review status")
    skills_sync_decision_parser.add_argument("--risk-level", choices=["low", "medium", "high"])
    skills_sync_decision_parser.add_argument("--commit-title")
    skills_sync_decision_parser.add_argument("--commit-body", default="")
    skills_sync_decision_parser.add_argument("--decision-note", default="")
    skills_sync_decision_parser.add_argument("--out", help="Override decision.json output path")

    lark_skill_changes_parser = subparsers.add_parser(
        "lark-add-skill-changes-table",
        help="Add a Skill Change Reviews table to an existing Lark/Feishu Base",
    )
    lark_skill_changes_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")

    lark_sync_skill_change_parser = subparsers.add_parser(
        "lark-sync-skills-sync-review",
        help="Sync one skills-sync review packet to a Skill Change Reviews table",
    )
    lark_sync_skill_change_parser.add_argument("--review-json", required=True, help="Path to skills-sync review.json")
    lark_sync_skill_change_parser.add_argument("--base-token", required=True, help="Lark/Feishu Base token")
    lark_sync_skill_change_parser.add_argument("--table-id", required=True, help="Skill Change Reviews table id")

    sync_review_ingest_parser = subparsers.add_parser(
        "ingest-skills-sync-review",
        help="Store a skills-sync review/decision/result bundle in the skill2loop store",
    )
    sync_review_ingest_parser.add_argument("--store", help="Path to skill2loop store")
    sync_review_ingest_parser.add_argument("--review-json", required=True, help="Path to skills-sync review.json")
    sync_review_ingest_parser.add_argument("--decision-json", help="Path to skills-sync decision.json")
    sync_review_ingest_parser.add_argument("--result-json", help="Path to skills-sync result JSON")

    sync_review_list_parser = subparsers.add_parser(
        "sync-reviews",
        help="List stored skills-sync review records from the skill2loop store",
    )
    sync_review_list_parser.add_argument("--store", help="Path to skill2loop store")
    sync_review_list_parser.add_argument("--skill", help="Optional skill name")

    args = parser.parse_args()
    store_path = getattr(args, "store", None) or args.global_store or os.environ.get("SKILL2LOOP_STORE") or ".skill2loop-store"
    store = SkillStore(Path(store_path))

    if args.command == "ingest":
        episode = episode_from_session(Path(args.input))
        path = store.save_episode(episode)
        print(json.dumps({"saved": str(path), "run_id": episode.run_id}, ensure_ascii=False, indent=2))
    elif args.command == "ingest-hook":
        episode = episode_from_hook_payload(Path(args.payload))
        path = store.save_episode(episode)
        print(json.dumps({"saved": str(path), "run_id": episode.run_id}, ensure_ascii=False, indent=2))
    elif args.command == "hook-run":
        _hook_run_command(store, args)
    elif args.command == "ingest-transcript":
        episode = episode_from_jsonl_transcript(
            Path(args.transcript),
            skill_name=args.skill,
            skill_path=args.skill_path,
            status=args.status,
            rounds_to_acceptance=args.rounds_to_acceptance,
        )
        path = store.save_episode(episode)
        print(json.dumps({"saved": str(path), "run_id": episode.run_id}, ensure_ascii=False, indent=2))
    elif args.command == "metrics":
        _metrics_command(store, args.skill)
    elif args.command == "evals":
        episodes = store.load_episodes(args.skill)
        seeds = eval_seeds_from_episodes(episodes)
        out = store.save_jsonl(args.skill, "evals/evalset.jsonl", seeds)
        print(json.dumps({"saved": str(out), "count": len(seeds)}, ensure_ascii=False, indent=2))
    elif args.command == "propose":
        episodes = store.load_episodes(args.skill)
        metrics = aggregate_skill_metrics(episodes)
        store.save_metrics(args.skill, metrics)
        proposal = build_proposal(args.skill, episodes, metrics)
        proposal_id = "proposal_" + proposal["created_at"].replace(":", "").replace("-", "")[:15]
        store.save_json(args.skill, f"proposals/{proposal_id}/proposal.json", proposal)
        md_path = store.save_text(args.skill, f"proposals/{proposal_id}/diagnosis.md", proposal_markdown(proposal))
        print(json.dumps({"saved": str(md_path), "proposal_id": proposal_id}, ensure_ascii=False, indent=2))
    elif args.command == "review-packet":
        out = save_review_packet(store, args.skill)
        print(json.dumps({"saved": str(out)}, ensure_ascii=False, indent=2))
    elif args.command == "review-export":
        out = save_review_markdown(store, args.skill, Path(args.out) if args.out else None)
        packet_path = save_review_packet(store, args.skill)
        print(json.dumps({"saved": str(out), "packet": str(packet_path)}, ensure_ascii=False, indent=2))
    elif args.command == "lark-create":
        created = create_review_base(args.name)
        base_token = created["data"]["base"]["base_token"]
        tables = ensure_review_tables(base_token)
        print(
            json.dumps(
                {
                    "base_url": created["data"]["base"]["url"],
                    "base_token": base_token,
                    "proposals_table": tables.proposals_table,
                    "actions_table": tables.actions_table,
                    "evals_table": tables.evals_table,
                    "episodes_table": tables.episodes_table,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    elif args.command == "lark-sync":
        packet = build_review_packet(store, args.skill)
        result = sync_review_packet(
            packet,
            LarkBaseConfig(
                base_token=args.base_token,
                proposals_table=args.proposals_table,
                actions_table=args.actions_table,
                evals_table=args.evals_table,
                episodes_table=args.episodes_table,
                skills_table=args.skills_table,
                member_key=args.member_key,
                agent_type=args.agent_type,
            ),
        )
        packet_path = save_review_packet(store, args.skill)
        print(json.dumps({"packet": str(packet_path), "sync": result}, ensure_ascii=False, indent=2))
    elif args.command == "lark-add-skills-table":
        table_id = create_skill_master_table(args.base_token)
        print(json.dumps({"table": "技能", "table_id": table_id}, ensure_ascii=False, indent=2))
    elif args.command == "lark-sync-skills":
        state = read_skills_sync_state(Path(args.state_json))
        config = read_skills_sync_config(Path(args.config_json)) if args.config_json else {}
        rows = skill_master_rows_from_state(
            state,
            member_name=args.member_name,
            member_key=args.member_key,
            device_name=args.device_name,
            config=config,
            limit=args.limit,
        )
        result = sync_skill_master_rows(rows, args.base_token, args.table_id)
        print(json.dumps({"rows": len(rows), "sync": result}, ensure_ascii=False, indent=2))
    elif args.command == "lark-add-skill-link":
        result = create_skill_link_field(args.base_token, args.table_id, args.skills_table, name=args.name)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "lark-backfill-skill-link":
        result = link_rows_to_skill_master(
            args.base_token,
            args.table_id,
            args.skills_table,
            skill_name_field=args.skill_name_field,
            link_field=args.link_field,
            member_key=args.member_key,
            agent_type=args.agent_type,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "skills-sync-review-row":
        review_path = Path(args.review_json)
        row = skills_sync_review_row(read_skills_sync_review(review_path))
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"saved": str(out), "row": row}, ensure_ascii=False, indent=2))
        else:
            print(json.dumps(row, ensure_ascii=False, indent=2))
    elif args.command == "skills-sync-write-decision":
        review_path = Path(args.review_json)
        review = read_skills_sync_review(review_path)
        row = skills_sync_review_row(review)
        row["状态"] = args.status
        row["批准"] = bool(args.approve)
        if args.decision:
            row["处理决定"] = args.decision
        if args.risk_level:
            row["风险等级"] = args.risk_level
        if args.commit_title:
            row["提交标题"] = args.commit_title
        row["提交正文"] = args.commit_body
        row["决策备注"] = args.decision_note
        out = Path(args.out) if args.out else review_decision_path(review, review_path)
        decision = decision_from_review_row(row)
        saved = write_decision_json(decision, out)
        print(json.dumps({"saved": str(saved), "decision": decision}, ensure_ascii=False, indent=2))
    elif args.command == "lark-add-skill-changes-table":
        table_id = create_skill_change_reviews_table(args.base_token)
        print(json.dumps({"table": "技能变更审核", "table_id": table_id}, ensure_ascii=False, indent=2))
    elif args.command == "lark-sync-skills-sync-review":
        review = read_skills_sync_review(Path(args.review_json))
        row = skills_sync_review_row(review)
        result = sync_skill_change_review(row, args.base_token, args.table_id)
        print(json.dumps({"sync": result, "row": row}, ensure_ascii=False, indent=2))
    elif args.command == "ingest-skills-sync-review":
        review_path = Path(args.review_json)
        review = read_skills_sync_review(review_path)
        decision = read_json_file(Path(args.decision_json)) if args.decision_json else None
        result = read_json_file(Path(args.result_json)) if args.result_json else None
        summary = ingest_skills_sync_review(store, review, decision=decision, result=result)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif args.command == "sync-reviews":
        rows = store.load_sync_reviews(args.skill)
        print(json.dumps({"count": len(rows), "rows": rows}, ensure_ascii=False, indent=2))


def _metrics_command(store: SkillStore, skill: str | None) -> None:
    if skill:
        metrics = aggregate_skill_metrics(store.load_episodes(skill))
        out = store.save_metrics(skill, metrics)
        print(json.dumps({"skill": skill, "saved": str(out), "metrics": metrics}, ensure_ascii=False, indent=2))
        return

    skills = sorted({episode["skill_name"] for episode in store.load_episodes()})
    results = {}
    for skill_name in skills:
        metrics = aggregate_skill_metrics(store.load_episodes(skill_name))
        store.save_metrics(skill_name, metrics)
        results[skill_name] = metrics
    print(json.dumps(results, ensure_ascii=False, indent=2))


def _hook_run_command(store: SkillStore, args: argparse.Namespace) -> None:
    payload = _read_hook_payload(args.payload)
    if args.skill:
        payload["skill_name"] = args.skill

    event: dict[str, object] = {
        "status": "skipped",
        "reason": "",
        "skill": "",
        "episode": "",
        "review_packet": "",
        "lark_sync": None,
    }
    system_message = "skill2loop: 未捕获可归属 skill 的记录。"

    try:
        episode = episode_from_hook_payload_dict(payload)
        episode_path = store.save_episode(episode)
        packet_path = save_review_packet(store, episode.skill_name)
        event.update(
            {
                "status": "captured",
                "skill": episode.skill_name,
                "episode": str(episode_path),
                "review_packet": str(packet_path),
            }
        )
        system_message = f"skill2loop: 已捕获 {episode.skill_name} 的执行记录。"

        if args.no_lark_sync:
            event["lark_sync"] = {"skipped": True, "reason": "disabled"}
        elif _has_lark_config(args):
            packet = build_review_packet(store, episode.skill_name)
            event["lark_sync"] = sync_review_packet(
                packet,
                LarkBaseConfig(
                    base_token=args.base_token,
                    proposals_table=args.proposals_table,
                    actions_table=args.actions_table,
                    evals_table=args.evals_table,
                    episodes_table=args.episodes_table,
                    skills_table=args.skills_table,
                    member_key=args.member_key,
                    agent_type=args.agent_type,
                ),
            )
            system_message += " 已同步外部审核看板。"
        else:
            event["lark_sync"] = {"skipped": True, "reason": "missing_lark_config"}
    except HookPayloadError as exc:
        event["reason"] = str(exc)
    except Exception as exc:  # pragma: no cover - hook must never block the host agent
        event["status"] = "error"
        event["reason"] = f"{type(exc).__name__}: {exc}"
        system_message = "skill2loop: hook 执行失败，但已安全跳过。"

    if args.log:
        _append_hook_log(Path(args.log), event)

    print(
        json.dumps(
            {
                "continue": True,
                "suppressOutput": True,
                "systemMessage": system_message,
                "skill2loop": event,
            },
            ensure_ascii=False,
        )
    )


def _read_hook_payload(path: str | None) -> dict[str, object]:
    if path:
        with Path(path).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    else:
        raw = sys.stdin.read().strip()
        data = json.loads(raw) if raw else {}
    if not isinstance(data, dict):
        raise HookPayloadError("Hook payload must be a JSON object.")
    return data


def _has_lark_config(args: argparse.Namespace) -> bool:
    return all(
        [
            args.base_token,
            args.proposals_table,
            args.actions_table,
            args.evals_table,
            args.episodes_table,
        ]
    )


def _append_hook_log(path: Path, event: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
