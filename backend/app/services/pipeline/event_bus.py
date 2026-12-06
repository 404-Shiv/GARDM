"""Thread-safe SSE event bus with SQLite persistence and Last-Event-ID replay."""

from __future__ import annotations

import json
import queue
import threading
from typing import Any, Iterator

from app.database import pipeline_repo as prepo


class PipelineEventBus:
    """Persists pipeline events to SQLite and fans them out to live SSE subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, list[queue.Queue[dict[str, Any]]]] = {}

    def publish(
        self,
        *,
        job_id: str,
        stage_id: str | None,
        event_type: str,
        event_message: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = prepo.append_event(
            job_id=job_id,
            stage_id=stage_id,
            event_type=event_type,
            event_message=event_message,
            metadata=metadata,
        )
        with self._lock:
            subs = list(self._subscribers.get(job_id, []))
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass
        return event

    def subscribe(self, job_id: str) -> queue.Queue[dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.setdefault(job_id, []).append(q)
        return q

    def unsubscribe(self, job_id: str, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            subs = self._subscribers.get(job_id, [])
            if q in subs:
                subs.remove(q)
            if not subs and job_id in self._subscribers:
                del self._subscribers[job_id]

    def stream_job_sse(
        self,
        job_id: str,
        *,
        last_event_id: int = 0,
        heartbeat_seconds: float = 15.0,
    ) -> Iterator[str]:
        """Yield SSE frames with initial snapshot, missed events, live events, and heartbeats."""
        q = self.subscribe(job_id)
        try:
            job = prepo.get_job(job_id)
            if job is None:
                yield f"event: error\ndata: {json.dumps({'error': 'Job not found'})}\n\n"
                return

            # 1. Send initial snapshot
            yield f"event: snapshot\ndata: {json.dumps(job)}\n\n"

            # 2. Replay missed persisted events after last_event_id
            missed = prepo.list_events(job_id, after_seq_id=last_event_id, limit=500)
            last_seq = last_event_id
            for evt in missed:
                last_seq = max(last_seq, evt["seq_id"])
                yield f"id: {evt['seq_id']}\nevent: {evt['event_type']}\ndata: {json.dumps(evt)}\n\n"

            terminal_states = {"Completed", "Verified", "Failed", "Cancelled"}
            if job["overall_status"] in terminal_states:
                yield f"event: job_terminal\ndata: {json.dumps({'job_id': job_id, 'overall_status': job['overall_status']})}\n\n"
                return

            # 3. Stream live events until terminal state or client disconnect
            while True:
                try:
                    evt = q.get(timeout=heartbeat_seconds)
                    if evt["seq_id"] <= last_seq:
                        continue
                    last_seq = evt["seq_id"]
                    yield f"id: {evt['seq_id']}\nevent: {evt['event_type']}\ndata: {json.dumps(evt)}\n\n"

                    if evt["event_type"] in {"job_completed", "job_failed", "job_cancelled"}:
                        latest_job = prepo.get_job(job_id)
                        yield f"event: snapshot\ndata: {json.dumps(latest_job)}\n\n"
                        break
                except queue.Empty:
                    yield ": heartbeat\n\n"
                    latest_job = prepo.get_job(job_id, include_stages=False)
                    if latest_job and latest_job["overall_status"] in terminal_states:
                        full_job = prepo.get_job(job_id)
                        yield f"event: snapshot\ndata: {json.dumps(full_job)}\n\n"
                        break
        finally:
            self.unsubscribe(job_id, q)


_event_bus: PipelineEventBus | None = None


def get_event_bus() -> PipelineEventBus:
    global _event_bus
    if _event_bus is None:
        _event_bus = PipelineEventBus()
    return _event_bus
