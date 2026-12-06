# Changelog

All notable changes to this project will be documented in this file.
Detailed rationale, before/after comparisons, and verification evidence are recorded in [docs/CHANGE_LOG.md](docs/CHANGE_LOG.md).

## [Unreleased]

### Added
- **CHG-004**: Network retries with exponential backoff in `ncss_jobs.py` and `deepseek_web.py`, `.env` auto-loading plus configurable `DEEPSEEK_TIMEOUT`/`DEEPSEEK_MAX_RETRIES`, soft 24365 city fallback (`resolve_area_optional`), and 1-step Agentic query refinement (`_refine_ncss_queries`) when 24365 initial keywords yield zero jobs.
- **CHG-002**: Multi-format résumé parsing (`extract_resume_from_file`, `ResumeExtraction`, `SUPPORTED_RESUME_EXTENSIONS`) supporting `.docx` (paragraphs and deduplicated table cells), `.txt`/`.md` (UTF-8/GB18030 auto-fallback), encrypted PDF checks, and low-text scanned PDF diagnostic warnings in `resume_parser.py`.
- **CHG-001**: Cross-platform (`macOS` / `Linux` / `Windows`) setup instructions in `README.md`, `.env.example` template, pinned `python-docx==1.2.0` & `python-dotenv==1.2.4` in `requirements.txt`, `requirements-dev.txt`, and three-layer change tracking (`CHANGELOG.md` + `docs/CHANGE_LOG.md`).
- **CHG-001**: Added `.DS_Store`, `.pytest_cache/`, and `*.egg-info/` ignore rules in `.gitignore`.

### Fixed
- **CHG-003**: Format-aware strict verbatim grounding (`text_grounding.py`) so PDF line-wraps, CJK-ASCII spacing, punctuation variants, and Markdown syntax (`**bold**`, `[label](url)`, bullets) no longer cause false rejections in `job_recommendation.py` and `company_jobs.py` while blocking fabricated or trivially short matches.
