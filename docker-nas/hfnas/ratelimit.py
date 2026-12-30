"""Dynamic RFC 9110 RateLimit & RateLimit-Policy parser with jittered backoff."""

from __future__ import annotations

import asyncio
import random
import re
import time
from dataclasses import dataclass
from typing import Mapping

_QUOTA_RE = re.compile(r"\br=(\d+)")
_TIME_RE = re.compile(r"\bt=(\d+)")
_POLICY_Q_RE = re.compile(r"\bq=(\d+)")
_POLICY_W_RE = re.compile(r"\bw=(\d+)")


@dataclass
class RateLimitState:
    remaining: int | None = None
    reset_seconds: float | None = None
    policy_quota: int | None = None
    policy_window_seconds: int | None = None
    updated_at: float = 0.0

    def headroom_pct(self) -> float | None:
        if self.remaining is None or not self.policy_quota:
            return None
        return max(0.0, min(100.0, (self.remaining / float(self.policy_quota)) * 100.0))


def parse_rate_limit_headers(headers: Mapping[str, str]) -> RateLimitState:
    """Parse standardized fixed-window RateLimit & RateLimit-Policy headers."""
    lower = {k.lower(): v for k, v in headers.items()}
    state = RateLimitState(updated_at=time.monotonic())

    rl = lower.get("ratelimit", "")
    if rl:
        rm = _QUOTA_RE.search(rl)
        tm = _TIME_RE.search(rl)
        if rm:
            state.remaining = int(rm.group(1))
        if tm:
            state.reset_seconds = float(tm.group(1))

    rlp = lower.get("ratelimit-policy", "")
    if rlp:
        qm = _POLICY_Q_RE.search(rlp)
        wm = _POLICY_W_RE.search(rlp)
        if qm:
            state.policy_quota = int(qm.group(1))
        if wm:
            state.policy_window_seconds = int(wm.group(1))

    retry_after = lower.get("retry-after", "")
    if retry_after and state.reset_seconds is None:
        try:
            state.reset_seconds = max(0.0, float(retry_after.strip()))
        except ValueError:
            pass

    return state


class AdaptiveRateLimiter:
    """Tracks live RateLimit headers and computes full-jitter exponential backoff."""

    def __init__(
        self,
        max_concurrency: int = 4,
        base_delay: float = 0.5,
        max_delay: float = 60.0,
    ) -> None:
        self.semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.last_state = RateLimitState()

    def update_from_headers(self, headers: Mapping[str, str]) -> RateLimitState:
        parsed = parse_rate_limit_headers(headers)
        if parsed.remaining is not None or parsed.reset_seconds is not None or parsed.policy_quota is not None:
            self.last_state = parsed
        return parsed

    def compute_backoff(self, attempt: int, headers: Mapping[str, str] | None = None) -> float:
        if headers:
            state = self.update_from_headers(headers)
            if state.reset_seconds is not None and state.reset_seconds > 0:
                return min(self.max_delay, state.reset_seconds + random.uniform(0.1, 1.0))
        cap = min(self.max_delay, self.base_delay * (2 ** max(0, attempt)))
        return random.uniform(cap * 0.25, cap)
