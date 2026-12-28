"""Run independent trials side by side without changing what an operation reports."""

from __future__ import annotations

import asyncio
import os
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

from .hosts import hosted_mode
from .store import outlast_cancellation

T = TypeVar("T")
MAX_DEFAULT_WIDTH = 4
MAX_WIDTH = 16


def _usable_cores() -> int:
    try:
        return len(os.sched_getaffinity(0))  # honours taskset and cpuset limits
    except AttributeError:  # macOS
        return os.cpu_count() or 1


def configured_width() -> int | None:
    """DURESS_TRIAL_CONCURRENCY, or None when it is not set."""
    value = os.environ.get("DURESS_TRIAL_CONCURRENCY")
    if not value:
        return None
    if not value.isdecimal() or not 1 <= int(value) <= MAX_WIDTH:
        raise ValueError(f"DURESS_TRIAL_CONCURRENCY must be a whole number from 1 to {MAX_WIDTH}")
    return int(value)


def bundled_width() -> int:
    """Trials of a bundled target to run at once.

    Hosted instances stay serial: they get a fraction of a core, where a second
    target only pushes readiness towards its timeout.
    """
    configured = configured_width()
    if configured is not None:
        return configured
    return 1 if hosted_mode() else min(MAX_DEFAULT_WIDTH, _usable_cores())


class TrialWindow(Generic[T]):
    """Trials in flight, handed back in the order they started.

    The caller sees the sequence a serial loop would produce. Whatever is still
    running when the block exits is cancelled, and each trial has removed its own
    processes and files before the exit completes.
    """

    def __init__(self, start: Callable[[], Awaitable[T]], width: int) -> None:
        self._start = start
        self._width = width
        self._running: deque[asyncio.Task[T]] = deque()

    async def __aenter__(self) -> TrialWindow[T]:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.cancel()

    def __len__(self) -> int:
        return len(self._running)

    def fill(self, needed: int, may_start: Callable[[], bool] = lambda: True) -> None:
        """Start trials until ``needed`` are in flight, the width is reached or ``may_start`` refuses."""
        while len(self._running) < min(needed, self._width) and may_start():
            self._running.append(asyncio.ensure_future(self._start()))

    async def next(self) -> T:
        result = await self._running[0]
        self._running.popleft()
        return result

    async def cancel(self) -> None:
        tasks = list(self._running)
        self._running.clear()
        for task in tasks:
            task.cancel()
        for task in tasks:
            await outlast_cancellation(task)
