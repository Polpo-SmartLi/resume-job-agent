"""Thread-safe execution trace and LLM usage telemetry for agent runs."""

from dataclasses import dataclass
import threading
import time


@dataclass(frozen=True)
class TraceStep:
    step_number: int
    phase: str
    decision: str
    tool: str
    params_summary: str
    result_summary: str
    duration_ms: int


@dataclass(frozen=True)
class UsageStats:
    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    total_duration_s: float
    models_used: tuple[str, ...]


class RunTelemetry:
    """Collects ordered agent trace steps and LLM call statistics safely across threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.perf_counter()
        self._steps: list[TraceStep] = []
        self._llm_calls = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._models: list[str] = []

    def record_step(
        self,
        phase: str,
        decision: str,
        tool: str,
        params_summary: str,
        result_summary: str,
        duration_ms: int = 0,
    ) -> TraceStep:
        with self._lock:
            step = TraceStep(
                step_number=len(self._steps) + 1,
                phase=phase,
                decision=decision,
                tool=tool,
                params_summary=params_summary,
                result_summary=result_summary,
                duration_ms=max(0, int(duration_ms)),
            )
            self._steps.append(step)
            return step

    def record_llm_call(
        self,
        model_name: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
    ) -> None:
        with self._lock:
            self._llm_calls += 1
            self._prompt_tokens += max(0, int(prompt_tokens or 0))
            self._completion_tokens += max(0, int(completion_tokens or 0))
            computed_total = total_tokens or (prompt_tokens + completion_tokens)
            self._total_tokens += max(0, int(computed_total or 0))
            name = (model_name or "").strip()
            if name and name not in self._models:
                self._models.append(name)

    def snapshot(self) -> tuple[tuple[TraceStep, ...], UsageStats]:
        with self._lock:
            elapsed = max(0.0, time.perf_counter() - self._started_at)
            stats = UsageStats(
                llm_calls=self._llm_calls,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                total_tokens=self._total_tokens,
                total_duration_s=elapsed,
                models_used=tuple(self._models),
            )
            return tuple(self._steps), stats
