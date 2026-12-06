# Changelog

All notable changes to this project will be documented in this file.
Detailed rationale, before/after comparisons, and verification evidence are recorded in [docs/CHANGE_LOG.md](docs/CHANGE_LOG.md).

## [Unreleased]

### Changed
- **CHG-005**: Parallelized multi-source retrieval (`24365`, employer sites, regional boards, Guopin) via `ThreadPoolExecutor`, added thread-safe main-thread `progress_callback` reporting, batched LLM ranking (`batch_size=10`), and unified cross-source deduplication with global score sorting in `job_recommendation.py`.

### Added
- **CHG-020**: Added `tests/test_tracker_store.py` and `tests/test_agent_v3.py` covering SQLite tracker CRUD/seen history, 24365 metadata/filter passthrough, 3-step autonomous Agent loop & trace telemetry, multi-job comparison, scoped Q&A, and tailored `.docx`/`.md` résumé round-trip (`31` total tests passing).
- **CHG-019**: Added GitHub Actions workflow (`.github/workflows/ci.yml`) running `py_compile`, `pytest`, and deterministic offline benchmark (`evals/run_eval.py`) on Python 3.14.
- **CHG-018**: Upgraded `app.py`, `.env.example`, and `README.md` with top-level Search/Tracker tabs, dual-model selectors, 24365 job-type/degree filters, salary/degree/date badges, Agent execution trace & telemetry panel, SQLite application tracker tab & seen-job filtering, 2–4 job comparison matrix, scoped Q&A form, and one-click tailored `.docx`/`.md` résumé downloads.
- **CHG-017**: Added `resume_tailor.py` (`apply_verified_rewrites`, `build_tailored_resume_markdown`, `build_tailored_resume_docx`) to apply user-accepted grounded edits into downloadable tailored `.md` and `.docx` résumés.
- **CHG-016**: Added `job_compare_chat.py` providing grounded 2–4 job side-by-side comparison (`compare_jobs`, `ComparisonResult`) and scoped multi-turn follow-up Q&A (`answer_job_question`).
- **CHG-015**: Added thread-safe `agent_trace.py` (`RunTelemetry`, `TraceStep`, `UsageStats`), upgraded 24365 retrieval into a budgeted multi-step Agent loop (`max_agent_steps` up to 3: initial search → keyword refinement → nationwide expansion), and added dual-model routing (`DEEPSEEK_JOB_SEARCH_MODEL` / `DEEPSEEK_COACH_MODEL`) in `job_recommendation.py` & `job_coach.py`.
- **CHG-014**: Added local SQLite persistence (`tracker_store.py`: `TrackerStore`, `SavedJobRecord`, `TRACKER_STATUSES`) for saving job applications, tracking progress (`待投递`/`已投递`/`笔面试中`/`Offer`/`已归档`), storing diagnosis Markdown & notes, and recording seen postings.
- **CHG-013**: Surfaced 24365 `salary`, `degree`, and `published_at` metadata on `Posting` (`_format_salary`, `_format_epoch_ms`), wired official `jobType` (`JOB_TYPE_OPTIONS`) & `degreeCode` (`DEGREE_OPTIONS`) filters in `ncss_jobs.py`, and included these fields in `export_utils.py`.
- **CHG-012**: Added `tests/test_job_coach.py` and expanded `tests/test_export_utils.py` covering grounded diagnosis verification, fabricated claim filtering, empty-JD warnings, and bilingual diagnosis Markdown export (`26` total tests passing).
- **CHG-011**: Integrated on-demand single-job diagnosis & résumé tailoring UI (`深度诊断与简历定制`) into `app.py` with 4 bilingual tabs (`Strengths & Gaps`, `Résumé Rewrites`, `Interview Prep`, `Outreach & Export`) and documented the feature in `README.md`.
- **CHG-010**: Added `export_diagnosis_markdown` in `export_utils.py` to export bilingual single-job diagnosis, résumé rewrites, interview prep, and outreach drafts as Markdown.
- **CHG-009**: Added grounded single-job coaching engine (`job_coach.py`: `diagnose_job`, `JobDiagnosis`, `DiagnosisResult`) generating JD strength/gap breakdowns, verbatim-verified résumé rewrite suggestions, tailored interview prep questions, and bilingual HR outreach drafts.
- **CHG-007**: Added offline automated test suite under `tests/` (`18` passing tests covering multi-format résumé parsing, format-aware grounding, 24365/source security boundaries, parallel batched ranking, 1-step Agentic query refinement, and bilingual exports).
- **CHG-006**: Export module (`export_utils.py`) supporting Markdown reports and UTF-8-SIG CSV exports; upgraded `app.py` with `.docx`/`.txt`/`.md` uploads, `.env` API key status detection, live `st.status` stage progress & elapsed timer, match score badges/bars, source/score/JD filters, and stale-options reminder.
- **CHG-004**: Network retries with exponential backoff in `ncss_jobs.py` and `deepseek_web.py`, `.env` auto-loading plus configurable `DEEPSEEK_TIMEOUT`/`DEEPSEEK_MAX_RETRIES`, soft 24365 city fallback (`resolve_area_optional`), and 1-step Agentic query refinement (`_refine_ncss_queries`) when 24365 initial keywords yield zero jobs.
- **CHG-002**: Multi-format résumé parsing (`extract_resume_from_file`, `ResumeExtraction`, `SUPPORTED_RESUME_EXTENSIONS`) supporting `.docx` (paragraphs and deduplicated table cells), `.txt`/`.md` (UTF-8/GB18030 auto-fallback), encrypted PDF checks, and low-text scanned PDF diagnostic warnings in `resume_parser.py`.
- **CHG-001**: Cross-platform (`macOS` / `Linux` / `Windows`) setup instructions in `README.md`, `.env.example` template, pinned `python-docx==1.2.0` & `python-dotenv==1.2.4` in `requirements.txt`, `requirements-dev.txt`, and three-layer change tracking (`CHANGELOG.md` + `docs/CHANGE_LOG.md`).
- **CHG-001**: Added `.DS_Store`, `.pytest_cache/`, and `*.egg-info/` ignore rules in `.gitignore`.

### Fixed
- **CHG-008**: Added `http_ssl.py` (`certifi`/`truststore` CA bundle fallback) and wired it into `ncss_jobs.py` and `deepseek_web.py` to fix macOS Python 3.14 `SSL: CERTIFICATE_VERIFY_FAILED` errors on `urllib` requests; refined `SearchPlan` keyword prompt in `job_recommendation.py` for higher 24365 title-match recall, and added `tests/test_http_ssl.py` (`22` total tests passing).
- **CHG-003**: Format-aware strict verbatim grounding (`text_grounding.py`) so PDF line-wraps, CJK-ASCII spacing, punctuation variants, and Markdown syntax (`**bold**`, `[label](url)`, bullets) no longer cause false rejections in `job_recommendation.py` and `company_jobs.py` while blocking fabricated or trivially short matches.
