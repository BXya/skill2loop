"""SQLite index plus filesystem artifact store."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .episodes import Episode


SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    run_id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL,
    skill_version TEXT NOT NULL,
    invocation_type TEXT NOT NULL,
    task_summary TEXT NOT NULL,
    status TEXT NOT NULL,
    rounds_to_acceptance INTEGER NOT NULL,
    feedback_count INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    episode_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_labels (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    skill_name TEXT NOT NULL,
    label TEXT NOT NULL,
    stage TEXT NOT NULL,
    severity INTEGER NOT NULL,
    text TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES episodes(run_id)
);

CREATE TABLE IF NOT EXISTS metrics_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    metrics_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_reviews (
    review_id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL,
    source_system TEXT NOT NULL,
    change_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    approved INTEGER NOT NULL,
    committed INTEGER NOT NULL,
    commit_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    review_path TEXT NOT NULL,
    decision_path TEXT NOT NULL,
    result_path TEXT NOT NULL,
    summary_path TEXT NOT NULL,
    summary_json TEXT NOT NULL
);
"""


class SkillStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "registry.sqlite"
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def save_episode(self, episode: Episode) -> Path:
        episode_dir = self.episode_dir(episode.skill_name, episode.run_id)
        episode_dir.mkdir(parents=True, exist_ok=True)
        episode_path = episode_dir / "manifest.json"
        trace_path = episode_dir / "trace.jsonl"
        feedback_path = episode_dir / "feedback.json"

        data = episode.to_dict()
        with episode_path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

        with trace_path.open("w", encoding="utf-8") as handle:
            for event in data["trace"]:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")

        with feedback_path.open("w", encoding="utf-8") as handle:
            json.dump(data["feedback"], handle, ensure_ascii=False, indent=2)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO episodes (
                    run_id, skill_name, skill_version, invocation_type, task_summary,
                    status, rounds_to_acceptance, feedback_count, created_at, episode_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    episode.run_id,
                    episode.skill_name,
                    episode.skill_version,
                    episode.invocation_type,
                    episode.task_summary,
                    episode.status,
                    episode.rounds_to_acceptance,
                    episode.feedback_count,
                    episode.created_at,
                    str(episode_path),
                ),
            )
            conn.execute("DELETE FROM feedback_labels WHERE run_id = ?", (episode.run_id,))
            conn.executemany(
                """
                INSERT INTO feedback_labels (run_id, skill_name, label, stage, severity, text)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        episode.run_id,
                        episode.skill_name,
                        label,
                        item.stage,
                        item.severity,
                        item.text,
                    )
                    for item in episode.feedback
                    for label in item.labels
                ],
            )

        return episode_path

    def episode_dir(self, skill_name: str, run_id: str) -> Path:
        return self.root / "skills" / skill_name / "episodes" / run_id

    def skill_dir(self, skill_name: str) -> Path:
        path = self.root / "skills" / skill_name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def list_episode_paths(self, skill_name: str | None = None) -> list[Path]:
        query = "SELECT episode_path FROM episodes"
        params: tuple[Any, ...] = ()
        if skill_name:
            query += " WHERE skill_name = ?"
            params = (skill_name,)
        query += " ORDER BY created_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [Path(row[0]) for row in rows]

    def load_episodes(self, skill_name: str | None = None) -> list[dict[str, Any]]:
        episodes: list[dict[str, Any]] = []
        for path in self.list_episode_paths(skill_name):
            with path.open("r", encoding="utf-8") as handle:
                episodes.append(json.load(handle))
        return episodes

    def save_metrics(self, skill_name: str, metrics: dict[str, Any]) -> Path:
        skill_dir = self.skill_dir(skill_name)
        out = skill_dir / "metrics.json"
        with out.open("w", encoding="utf-8") as handle:
            json.dump(metrics, handle, ensure_ascii=False, indent=2)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO metrics_snapshots (skill_name, metrics_json) VALUES (?, ?)",
                (skill_name, json.dumps(metrics, ensure_ascii=False)),
            )
        return out

    def save_sync_review(self, record: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sync_reviews (
                    review_id, skill_name, source_system, change_id, decision, risk_level,
                    status, approved, committed, commit_hash, created_at, review_path, decision_path,
                    result_path, summary_path, summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.get("review_id", ""),
                    record.get("skill_name", ""),
                    record.get("source_system", ""),
                    record.get("change_id", ""),
                    record.get("decision", ""),
                    record.get("risk_level", ""),
                    record.get("status", ""),
                    int(bool(record.get("approved", False))),
                    int(bool(record.get("committed", False))),
                    record.get("commit_hash", ""),
                    record.get("created_at", ""),
                    record.get("review_path", ""),
                    record.get("decision_path", ""),
                    record.get("result_path", ""),
                    record.get("summary_path", ""),
                    json.dumps(record, ensure_ascii=False, sort_keys=True),
                ),
            )

    def load_sync_reviews(self, skill_name: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT summary_json FROM sync_reviews"
        params: tuple[Any, ...] = ()
        if skill_name:
            query += " WHERE skill_name = ?"
            params = (skill_name,)
        query += " ORDER BY created_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        records: list[dict[str, Any]] = []
        for row in rows:
            record = json.loads(row[0])
            if "status" not in record and isinstance(record.get("summary"), dict):
                record["status"] = record["summary"].get("status", "")
            records.append(record)
        return records

    def save_jsonl(self, skill_name: str, relative_path: str, rows: list[dict[str, Any]]) -> Path:
        out = self.skill_dir(skill_name) / relative_path
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return out

    def save_text(self, skill_name: str, relative_path: str, text: str) -> Path:
        out = self.skill_dir(skill_name) / relative_path
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as handle:
            handle.write(text)
        return out

    def save_json(self, skill_name: str, relative_path: str, data: dict[str, Any]) -> Path:
        out = self.skill_dir(skill_name) / relative_path
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return out
