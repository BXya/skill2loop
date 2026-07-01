from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from skill2loop.episodes import episode_from_session
from skill2loop.review import build_review_packet
from skill2loop.skills_sync import (
    decision_from_review_row,
    ingest_skills_sync_review,
    read_skills_sync_review,
    skill_master_rows_from_state,
    skills_sync_review_row,
)
from skill2loop.storage import SkillStore


FIXTURES = Path(__file__).parent / "fixtures" / "sessions"
SKILLS_SYNC_FIXTURES = Path(__file__).parent / "fixtures" / "skills_sync"


class ReviewPacketTest(unittest.TestCase):
    def test_review_packet_is_human_actionable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SkillStore(Path(tmp))
            store.save_episode(episode_from_session(FIXTURES / "loop_engineering_cover_session.json"))
            packet = build_review_packet(store, "video-cover-maker")

        self.assertEqual(packet["proposal"]["状态"], "待审核")
        self.assertFalse(packet["proposal"]["批准"])
        self.assertGreaterEqual(len(packet["actions"]), 1)
        self.assertGreaterEqual(len(packet["eval_seeds"]), 1)
        self.assertEqual(packet["actions"][0]["状态"], "待审核")
        self.assertFalse(packet["actions"][0]["批准"])

    def test_skills_sync_review_maps_to_human_row_and_decision(self) -> None:
        review = read_skills_sync_review(SKILLS_SYNC_FIXTURES / "review.json")
        row = skills_sync_review_row(review)

        self.assertEqual(row["审核ID"], "review-001")
        self.assertEqual(row["技能名称"], "example-skill")
        self.assertEqual(row["风险等级"], "低")
        self.assertEqual(row["变更文件统计"], "新增 0；修改 1；删除 0；文件数 1")
        self.assertEqual(row["处理决定"], "需要人工审核")

        row["批准"] = True
        row["提交正文"] = "Approved from review board."
        decision = decision_from_review_row(row)

        self.assertEqual(decision["decision"], "accept_commit")
        self.assertEqual(decision["risk_level"], "low")
        self.assertEqual(decision["changed_skill_ids"], ["skill:codex-skills:1234567890abcdef"])

    def test_skills_sync_review_ingests_into_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SkillStore(Path(tmp))
            review = read_skills_sync_review(SKILLS_SYNC_FIXTURES / "review.json")
            row = skills_sync_review_row(review)
            row["批准"] = True
            decision = decision_from_review_row(row)

            summary = ingest_skills_sync_review(store, review, decision=decision, result={"committed": True, "commit_hash": "abc123"})
            rows = store.load_sync_reviews()

        self.assertEqual(summary["skill"], "example-skill")
        self.assertEqual(summary["summary"]["decision"], "accept_commit")
        self.assertEqual(summary["summary"]["status"], "已批准")
        self.assertTrue(summary["summary"]["approve"])
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["summary"]["committed"])
        self.assertEqual(rows[0]["summary"]["commit_hash"], "abc123")
        self.assertEqual(rows[0]["summary"]["status"], "已批准")
        self.assertEqual(rows[0]["status"], "已批准")

    def test_skill_master_rows_keep_member_and_agent_identity(self) -> None:
        state = {
            "updated_at": "2026-06-25T01:44:02Z",
            "skills": {
                "a": {
                    "skill_id": "skill:codex-skills:aaa",
                    "skill_name": "same-skill",
                    "source_system": "codex-skills",
                    "source_root": "/tmp/codex",
                    "skill_root": "/tmp/codex/same-skill",
                    "tree_hash": "hash-a",
                    "exists": True,
                    "files": {"SKILL.md": {}},
                    "excluded": [],
                },
                "b": {
                    "skill_id": "skill:claude-skills:bbb",
                    "skill_name": "same-skill",
                    "source_system": "claude-skills",
                    "source_root": "/tmp/claude",
                    "skill_root": "/tmp/claude/same-skill",
                    "tree_hash": "hash-b",
                    "exists": True,
                    "files": {"SKILL.md": {}, "references/a.md": {}},
                    "excluded": [{"path": "secret.bin"}],
                },
            },
        }

        rows = skill_master_rows_from_state(
            state,
            member_name="张三",
            member_key="zhangsan",
            device_name="Mac-A",
        )

        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["同步实例ID"], rows[1]["同步实例ID"])
        self.assertEqual({row["同步成员"] for row in rows}, {"张三"})
        self.assertEqual({row["Agent类型"] for row in rows}, {"Codex", "Claude"})
        self.assertTrue(all(row["同步实例ID"].startswith("zhangsan::") for row in rows))


if __name__ == "__main__":
    unittest.main()
