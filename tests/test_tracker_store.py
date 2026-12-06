from job_recommendation import Match
from ncss_jobs import Posting
from tracker_store import TrackerStore, make_job_key


def test_tracker_store_crud_and_seen_history(tmp_path):
    store = TrackerStore(tmp_path / "tracker.db")
    job1 = Posting(
        title="Python 后端工程师",
        company="示例科技",
        location="上海",
        description="负责 FastAPI 接口开发",
        url="https://example.com/jobs/1",
        salary="15K-25K/月",
        degree="本科及以上",
        published_at="2026-12-01",
    )
    job2 = Posting(
        title="AI 应用工程师",
        company="星辰智能",
        location="北京",
        description="RAG 与 Agent 研发",
        url="https://example.com/jobs/2",
    )
    match1 = Match(job_number=1, score=91, resume_evidence="熟悉 FastAPI", reason="契合度高")

    key1 = store.save_job(job1, match1, notes="优先内推", diagnosis_md="# 诊断报告")
    store.save_job(job2)
    assert key1 == make_job_key(job1)
    assert store.get_saved_keys() == {key1, make_job_key(job2)}

    # Upsert same job preserves existing status/notes when empty fields passed.
    store.save_job(job1, match1)
    saved = store.list_saved_jobs()
    assert len(saved) == 2
    rec1 = next(item for item in saved if item.job_key == key1)
    assert rec1.salary == "15K-25K/月"
    assert rec1.notes == "优先内推"
    assert rec1.diagnosis_md == "# 诊断报告"

    # Update status and filter.
    assert store.update_job(key1, status="笔面试中", notes="一面约在周三")
    interviewing = store.list_saved_jobs(status_filter="笔面试中")
    assert len(interviewing) == 1
    assert interviewing[0].notes == "一面约在周三"

    # Delete record.
    assert store.delete_job(key1)
    assert len(store.list_saved_jobs()) == 1

    # Seen history tracking.
    store.mark_seen([job1, job2])
    assert store.get_seen_keys() == {key1, make_job_key(job2)}
