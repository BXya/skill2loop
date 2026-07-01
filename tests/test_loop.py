from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from skill2loop.episodes import episode_from_session
from skill2loop.evals import eval_seeds_from_episodes
from skill2loop.hooks import (
    HookPayloadError,
    episode_from_hook_payload,
    episode_from_hook_payload_dict,
    infer_skill_name_from_transcript,
)
from skill2loop.metrics import aggregate_skill_metrics
from skill2loop.proposals import build_proposal
from skill2loop.review import build_review_packet, save_review_markdown
from skill2loop.storage import SkillStore
from skill2loop.transcripts import episode_from_jsonl_transcript


FIXTURES = Path(__file__).parent / "fixtures" / "sessions"
TRANSCRIPTS = Path(__file__).parent / "fixtures" / "transcripts"
HOOK_PAYLOADS = Path(__file__).parent / "fixtures" / "hook_payloads"


class Skill2LoopTest(unittest.TestCase):
    def test_episode_extracts_feedback_labels(self) -> None:
        episode = episode_from_session(FIXTURES / "loop_engineering_cover_session.json")

        self.assertEqual(episode.skill_name, "video-cover-maker")
        labels = [label for item in episode.feedback for label in item.labels]
        self.assertIn("face_too_small", labels)
        self.assertIn("background_too_busy", labels)
        self.assertIn("title_not_prominent", labels)

    def test_store_metrics_evals_and_proposal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SkillStore(Path(tmp))
            for fixture in FIXTURES.glob("loop_engineering_cover_session*.json"):
                store.save_episode(episode_from_session(fixture))

            episodes = store.load_episodes("video-cover-maker")
            metrics = aggregate_skill_metrics(episodes)
            store.save_metrics("video-cover-maker", metrics)

            self.assertEqual(metrics["episode_count"], 2)
            self.assertEqual(metrics["acceptance_rate"], 1)
            self.assertGreater(metrics["average_feedback_count"], 0)

            seeds = eval_seeds_from_episodes(episodes)
            self.assertTrue(any(seed["failure_label"] == "face_too_small" for seed in seeds))

            proposal = build_proposal("video-cover-maker", episodes, metrics)
            targets = [item["target"] for item in proposal["attribution"]]
            self.assertIn("Skill", targets)
            self.assertIn("Harness", targets)
            self.assertEqual(proposal["merge_policy"], "manual_review_required")

            proposal_path = store.save_json("video-cover-maker", "proposals/test/proposal.json", proposal)
            loaded = json.loads(proposal_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["skill_name"], "video-cover-maker")

    def test_transcript_ingest_extracts_feedback(self) -> None:
        episode = episode_from_jsonl_transcript(
            TRANSCRIPTS / "codex_cover_transcript.jsonl",
            skill_name="video-cover-maker",
            status="accepted",
        )

        self.assertEqual(episode.run_id, "session_cover_hook_001")
        self.assertEqual(episode.skill_name, "video-cover-maker")
        self.assertEqual(episode.status, "accepted")
        self.assertGreaterEqual(len(episode.trace), 4)
        labels = [label for item in episode.feedback for label in item.labels]
        self.assertIn("face_too_small", labels)
        self.assertIn("title_not_prominent", labels)
        self.assertNotIn("unclassified_feedback", labels)

    def test_hook_payload_ingest(self) -> None:
        episode = episode_from_hook_payload(HOOK_PAYLOADS / "codex_cover_hook.json")

        self.assertEqual(episode.invocation_type, "explicit")
        self.assertEqual(episode.rounds_to_acceptance, 2)
        self.assertEqual(episode.inputs, ["input.mov"])
        self.assertEqual(episode.outputs, ["cover.png"])

    def test_hook_payload_requires_skill_name(self) -> None:
        payload = {
            "transcript_path": str(TRANSCRIPTS / "codex_cover_transcript.jsonl"),
        }

        episode = episode_from_hook_payload_dict(payload)

        self.assertEqual(episode.skill_name, "video-cover-maker")

    def test_hook_payload_requires_skill_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "plain.jsonl"
            transcript.write_text(
                json.dumps(
                    {
                        "type": "event_msg",
                        "payload": {"type": "user_message", "message": "帮我做个东西。"},
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            with self.assertRaises(HookPayloadError):
                episode_from_hook_payload_dict({"transcript_path": str(transcript)})

    def test_infers_skill_name_from_transcript_reference(self) -> None:
        self.assertEqual(
            infer_skill_name_from_transcript(TRANSCRIPTS / "codex_cover_transcript.jsonl"),
            "video-cover-maker",
        )

    def test_hook_run_cli_is_non_blocking_and_writes_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "skill2loop.cli",
                    "--store",
                    tmp,
                    "hook-run",
                    "--payload",
                    str(HOOK_PAYLOADS / "codex_cover_hook.json"),
                ],
                check=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            self.assertEqual(completed.returncode, 0, completed.stderr)
            result = json.loads(completed.stdout)
            self.assertTrue(result["continue"])
            self.assertEqual(result["skill2loop"]["status"], "captured")
            self.assertTrue(
                (Path(tmp) / "skills" / "video-cover-maker" / "review" / "review_packet.json").exists()
            )
            self.assertEqual(result["skill2loop"]["lark_sync"]["reason"], "missing_lark_config")

    def test_transcript_ingest_filters_runtime_noise_and_labels_content_feedback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "content.jsonl"
            rows = [
                {
                    "timestamp": "2026-06-25T00:00:00Z",
                    "type": "session_meta",
                    "payload": {"id": "content-session-001", "timestamp": "2026-06-25T00:00:00Z"},
                },
                {
                    "timestamp": "2026-06-25T00:00:01Z",
                    "type": "response_item",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "<environment_context>noise</environment_context>"}],
                    },
                },
                {
                    "timestamp": "2026-06-25T00:00:02Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "user_message",
                        "message": "我要写个口播稿，关于 loop engineering，where do we start",
                    },
                },
                {
                    "timestamp": "2026-06-25T00:00:03Z",
                    "type": "event_msg",
                    "payload": {"type": "agent_message", "message": "我直接给你一版完整口播稿。"},
                },
                {
                    "timestamp": "2026-06-25T00:00:04Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "user_message",
                        "message": "我们的创作流程是你直接他妈写完稿子给我吗？你有跟我做interview吗？",
                    },
                },
            ]
            transcript.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                encoding="utf-8",
            )

            episode = episode_from_jsonl_transcript(transcript, skill_name="script-writer")

        self.assertEqual(episode.task_summary, "我要写个口播稿，关于 loop engineering，where do we start")
        labels = [label for item in episode.feedback for label in item.labels]
        self.assertIn("skipped_discovery_interview", labels)

    def test_review_actions_use_plain_problem_and_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SkillStore(Path(tmp))
            for fixture in FIXTURES.glob("loop_engineering_cover_session*.json"):
                store.save_episode(episode_from_session(fixture))
            packet = build_review_packet(store, "video-cover-maker")

        self.assertGreaterEqual(len(packet["actions"]), 1)
        first = packet["actions"][0]
        self.assertIn("问题", first)
        self.assertIn("优化方案", first)
        self.assertFalse(first["问题"].startswith("问题："))
        self.assertNotIn("继续收集", first["优化方案"])
        self.assertNotIn("继续观察", first["优化方案"])

    def test_review_export_writes_local_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SkillStore(Path(tmp))
            for fixture in FIXTURES.glob("loop_engineering_cover_session*.json"):
                store.save_episode(episode_from_session(fixture))
            out = save_review_markdown(store, "video-cover-maker")

            text = out.read_text(encoding="utf-8")

        self.assertIn("# video-cover-maker Review", text)
        self.assertIn("## Actions", text)
        self.assertIn("Problem:", text)
        self.assertIn("Decision: [ ] approve", text)

    def test_feedback_filter_ignores_new_tasks_and_pasted_material(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "content.jsonl"
            rows = [
                {
                    "timestamp": "2026-06-25T00:00:00Z",
                    "type": "session_meta",
                    "payload": {"id": "content-session-002", "timestamp": "2026-06-25T00:00:00Z"},
                },
                {
                    "timestamp": "2026-06-25T00:00:01Z",
                    "type": "event_msg",
                    "payload": {"type": "user_message", "message": "用 script-writer 写一条口播。"},
                },
                {
                    "timestamp": "2026-06-25T00:00:02Z",
                    "type": "event_msg",
                    "payload": {"type": "agent_message", "message": "我先给一版候选。"},
                },
                {
                    "timestamp": "2026-06-25T00:00:03Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "user_message",
                        "message": "用之前的所有素材，调用 style-guide 和 script-writer 分别再来做两条内容",
                    },
                },
                {
                    "timestamp": "2026-06-25T00:00:04Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "user_message",
                        "message": "第三点，是自我迭代机制。也就是基于 trace 和 metrics 复盘。\n\n---\n基于我上面这个续写，可以用「做封面图的loop」分别举很简单的例子。",
                    },
                },
                {
                    "timestamp": "2026-06-25T00:00:05Z",
                    "type": "event_msg",
                    "payload": {"type": "user_message", "message": "素材还不够、逻辑的深度也不够，dig more"},
                },
            ]
            transcript.write_text(
                "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
                encoding="utf-8",
            )

            episode = episode_from_jsonl_transcript(transcript, skill_name="script-writer")

        feedback_texts = [item.text for item in episode.feedback]
        self.assertEqual(feedback_texts, ["素材还不够、逻辑的深度也不够，dig more"])


if __name__ == "__main__":
    unittest.main()
