"""Local SQLite persistence for saved job applications and seen-job history."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3

from text_grounding import normalize_evidence

DEFAULT_TRACKER_DB = "resume_job_tracker.db"
TRACKER_STATUSES = ("待投递", "已投递", "笔面试中", "Offer", "已归档")


@dataclass(frozen=True)
class SavedJobRecord:
    job_key: str
    title: str
    company: str
    location: str
    source: str
    url: str
    salary: str
    degree: str
    published_at: str
    score: int | None
    reason: str
    resume_evidence: str
    status: str
    notes: str
    diagnosis_md: str
    saved_at: str
    updated_at: str


def make_job_key(job) -> str:
    """Build a deterministic identity key for a Posting."""
    url = (getattr(job, "url", "") or "").strip()
    company = normalize_evidence(getattr(job, "company", "") or "")
    title = normalize_evidence(getattr(job, "title", "") or "")
    raw = f"{url}|{company}|{title}"
    return sha256(raw.encode("utf-8")).hexdigest()[:24]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class TrackerStore:
    """Thread-safe short-lived SQLite store for job applications and seen postings."""

    def __init__(self, db_path: str | Path = DEFAULT_TRACKER_DB):
        self.db_path = Path(db_path)
        self._init_schema()

    @contextmanager
    def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_jobs (
                    job_key TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    location TEXT NOT NULL,
                    source TEXT NOT NULL,
                    url TEXT NOT NULL,
                    salary TEXT NOT NULL DEFAULT '',
                    degree TEXT NOT NULL DEFAULT '',
                    published_at TEXT NOT NULL DEFAULT '',
                    score INTEGER,
                    reason TEXT NOT NULL DEFAULT '',
                    resume_evidence TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '待投递',
                    notes TEXT NOT NULL DEFAULT '',
                    diagnosis_md TEXT NOT NULL DEFAULT '',
                    saved_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen_jobs (
                    job_key TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    url TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                )
                """
            )

    def save_job(
        self,
        job,
        match=None,
        *,
        status: str = "待投递",
        notes: str = "",
        diagnosis_md: str = "",
    ) -> str:
        """Insert or update a saved job record and return its job_key."""
        if status not in TRACKER_STATUSES:
            status = TRACKER_STATUSES[0]
        job_key = make_job_key(job)
        now = _utc_now_iso()
        score = getattr(match, "score", None) if match is not None else None
        reason = getattr(match, "reason", "") if match is not None else ""
        evidence = getattr(match, "resume_evidence", "") if match is not None else ""

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT status, notes, diagnosis_md, saved_at FROM saved_jobs WHERE job_key = ?",
                (job_key,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO saved_jobs (
                        job_key, title, company, location, source, url,
                        salary, degree, published_at, score, reason, resume_evidence,
                        status, notes, diagnosis_md, saved_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_key,
                        job.title,
                        job.company,
                        job.location or "",
                        job.source,
                        job.url,
                        getattr(job, "salary", "") or "",
                        getattr(job, "degree", "") or "",
                        getattr(job, "published_at", "") or "",
                        score,
                        reason,
                        evidence,
                        status,
                        notes,
                        diagnosis_md,
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE saved_jobs
                    SET score = COALESCE(?, score),
                        reason = CASE WHEN ? != '' THEN ? ELSE reason END,
                        resume_evidence = CASE WHEN ? != '' THEN ? ELSE resume_evidence END,
                        notes = CASE WHEN ? != '' THEN ? ELSE notes END,
                        diagnosis_md = CASE WHEN ? != '' THEN ? ELSE diagnosis_md END,
                        updated_at = ?
                    WHERE job_key = ?
                    """,
                    (
                        score,
                        reason,
                        reason,
                        evidence,
                        evidence,
                        notes,
                        notes,
                        diagnosis_md,
                        diagnosis_md,
                        now,
                        job_key,
                    ),
                )
        return job_key

    def update_job(
        self,
        job_key: str,
        *,
        status: str | None = None,
        notes: str | None = None,
        diagnosis_md: str | None = None,
    ) -> bool:
        """Update mutable fields on a saved job record."""
        updates: list[str] = []
        params: list[object] = []
        if status is not None and status in TRACKER_STATUSES:
            updates.append("status = ?")
            params.append(status)
        if notes is not None:
            updates.append("notes = ?")
            params.append(notes)
        if diagnosis_md is not None:
            updates.append("diagnosis_md = ?")
            params.append(diagnosis_md)
        if not updates:
            return False
        updates.append("updated_at = ?")
        params.append(_utc_now_iso())
        params.append(job_key)
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE saved_jobs SET {', '.join(updates)} WHERE job_key = ?",
                params,
            )
            return cursor.rowcount > 0

    def delete_job(self, job_key: str) -> bool:
        """Remove a saved job record by key."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM saved_jobs WHERE job_key = ?", (job_key,))
            return cursor.rowcount > 0

    def list_saved_jobs(self, status_filter: str | None = None) -> list[SavedJobRecord]:
        """List saved jobs ordered by most recently updated."""
        query = "SELECT * FROM saved_jobs"
        params: list[object] = []
        if status_filter and status_filter in TRACKER_STATUSES:
            query += " WHERE status = ?"
            params.append(status_filter)
        query += " ORDER BY updated_at DESC, saved_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            SavedJobRecord(
                job_key=row["job_key"],
                title=row["title"],
                company=row["company"],
                location=row["location"],
                source=row["source"],
                url=row["url"],
                salary=row["salary"],
                degree=row["degree"],
                published_at=row["published_at"],
                score=row["score"],
                reason=row["reason"],
                resume_evidence=row["resume_evidence"],
                status=row["status"],
                notes=row["notes"],
                diagnosis_md=row["diagnosis_md"],
                saved_at=row["saved_at"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def get_saved_keys(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT job_key FROM saved_jobs").fetchall()
        return {row["job_key"] for row in rows}

    def mark_seen(self, jobs) -> None:
        """Record postings as seen with timestamps."""
        if not jobs:
            return
        now = _utc_now_iso()
        with self._connect() as conn:
            for job in jobs:
                job_key = make_job_key(job)
                conn.execute(
                    """
                    INSERT INTO seen_jobs (job_key, title, company, url, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_key) DO UPDATE SET last_seen_at = excluded.last_seen_at
                    """,
                    (job_key, job.title, job.company, job.url, now, now),
                )

    def get_seen_keys(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT job_key FROM seen_jobs").fetchall()
        return {row["job_key"] for row in rows}
