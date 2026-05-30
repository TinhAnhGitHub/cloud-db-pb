"""Async flush worker — serialises Delta writes per session to avoid conflicts."""

import asyncio
from collections import defaultdict

from loguru import logger

from .turn_recorder import TurnRecorder


class FlushWorker:
    """Processes TurnRecorder flushes via an async queue.

    * One background ``asyncio.Task`` drains the queue.
    * Per-session ``asyncio.Lock`` ensures writes for the same session are
      serialised while different sessions can flush in parallel.
    * ``await_session(session_id)`` lets callers wait until all pending
      flushes for a given session have completed (used as a "fence" before
      reading session state for context rebuild).
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[TurnRecorder] = asyncio.Queue()
        self._session_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._task: asyncio.Task | None = None  # type: ignore[type-arg]

    # ── lifecycle ───────────────────────────────────────────────

    def start(self) -> None:
        """Start the background consumer task (call from lifespan startup)."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())
            logger.info("FlushWorker started")

    async def stop(self) -> None:
        """Drain remaining items and cancel the consumer (call from lifespan shutdown)."""
        if self._task is not None and not self._task.done():
            # Drain whatever is left
            await self._queue.join()
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            logger.info("FlushWorker stopped")

    # ── public API ──────────────────────────────────────────────

    def enqueue(self, recorder: TurnRecorder) -> None:
        """Schedule a recorder for background flush (non-blocking)."""
        self._queue.put_nowait(recorder)

    async def await_session(self, session_id: str) -> None:
        """Wait until no flush is in-progress for *session_id*.

        This acts as a "fence" — callers can be sure that any previously
        enqueued flush for this session has completed before they proceed
        to read from the Delta tables.
        """
        lock = self._session_locks.get(session_id)
        if lock is None:
            return  # No flush ever enqueued for this session
        async with lock:
            pass  # Just wait for any in-progress flush to finish

    # ── internal consumer loop ──────────────────────────────────

    async def _run(self) -> None:
        while True:
            recorder = await self._queue.get()
            try:
                async with self._session_locks[recorder.session_id]:
                    await asyncio.to_thread(recorder.flush_pending)
            except Exception:
                logger.exception(
                    f"FlushWorker: flush failed for session {recorder.session_id}"
                )
            finally:
                self._queue.task_done()


# Module-level singleton — imported by lifespan, chat_api, chat_service
flush_worker = FlushWorker()
