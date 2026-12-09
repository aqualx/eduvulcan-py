"""Async polling engine and diff-based event bus for eduVULCAN."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any

from eduvulcan.client import EduVulcanClient
from eduvulcan.exceptions import EndpointNotSupportedError, ReauthRequiredError

_LOGGER = logging.getLogger(__name__)

EventCallback = Callable[["EduVulcanEvent"], Awaitable[None] | None]


class EventType(str, Enum):
    """Events emitted by EduVulcanPoller when polled data changes."""

    GRADE_ADDED = "grade_added"
    GRADE_UPDATED = "grade_updated"
    SCHEDULE_CHANGED = "schedule_changed"
    HOMEWORK_ADDED = "homework_added"
    EXAM_ADDED = "exam_added"
    ATTENDANCE_UPDATED = "attendance_updated"
    MESSAGE_RECEIVED = "message_received"
    LUCKY_NUMBER_UPDATED = "lucky_number_updated"
    AUTH_REAUTH_REQUIRED = "auth_reauth_required"


@dataclass(frozen=True, slots=True)
class EduVulcanEvent:
    """Event payload dispatched to subscribers."""

    event_type: EventType
    pupil_id: int | None
    data: Any
    previous: Any | None = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass(slots=True)
class PollIntervals:
    """Polling intervals in seconds per resource."""

    grades: float = 900.0
    schedule: float = 900.0
    homework: float = 1800.0
    exams: float = 1800.0
    attendance: float = 900.0
    messages: float = 900.0
    lucky_number: float = 43200.0


def _raw_item(item: Any) -> Any:
    return item.raw if hasattr(item, "raw") else item


def _item_key(item: Any) -> str:
    raw = _raw_item(item)
    if isinstance(raw, dict):
        for field_name in ("Id", "GlobalKey", "MessageId"):
            if field_name in raw and raw[field_name] is not None:
                return f"{field_name}:{raw[field_name]}"
    return hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _item_hash(item: Any) -> str:
    raw = _raw_item(item)
    return hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class EduVulcanPoller:
    """Polls eduVULCAN endpoints on a schedule and emits diff events."""

    def __init__(
        self,
        client: EduVulcanClient,
        pupil_ids: list[int] | None = None,
        intervals: PollIntervals | None = None,
        lookahead_days: int = 14,
        emit_initial_snapshot: bool = False,
    ) -> None:
        self._client = client
        self._pupil_ids = pupil_ids
        self._intervals = intervals or PollIntervals()
        self._lookahead_days = lookahead_days
        self._emit_initial = emit_initial_snapshot

        self._listeners: dict[EventType | None, list[EventCallback]] = defaultdict(list)
        self._snapshots: dict[tuple[int, str], dict[str, tuple[str, Any]]] = {}
        self._lucky_snapshots: dict[int, str] = {}
        self._disabled_resources: set[tuple[int, str]] = set()
        self._last_polled: dict[tuple[int, str], float] = {}
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def subscribe(self, event_type: EventType, callback: EventCallback) -> Callable[[], None]:
        """Subscribe to a specific EventType. Returns an unsubscribe callable."""
        self._listeners[event_type].append(callback)

        def _unsub() -> None:
            if callback in self._listeners[event_type]:
                self._listeners[event_type].remove(callback)

        return _unsub

    def subscribe_all(self, callback: EventCallback) -> Callable[[], None]:
        """Subscribe to all EventTypes. Returns an unsubscribe callable."""
        self._listeners[None].append(callback)

        def _unsub() -> None:
            if callback in self._listeners[None]:
                self._listeners[None].remove(callback)

        return _unsub

    async def _emit(self, event: EduVulcanEvent) -> None:
        callbacks = list(self._listeners.get(event.event_type, [])) + list(
            self._listeners.get(None, [])
        )
        for cb in callbacks:
            try:
                result = cb(event)
                if asyncio.iscoroutine(result):
                    await result
            except Exception:
                _LOGGER.exception("Unhandled error in event subscriber for %s", event.event_type)

    async def _diff_list(
        self,
        pupil_id: int,
        resource: str,
        items: list[Any],
        add_event: EventType,
        update_event: EventType | None = None,
    ) -> None:
        key = (pupil_id, resource)
        is_first = key not in self._snapshots
        prev_map = self._snapshots.get(key, {})
        next_map = {_item_key(item): (_item_hash(item), item) for item in items}
        self._snapshots[key] = next_map

        if is_first and not self._emit_initial:
            return

        for item_id, (new_hash, item) in next_map.items():
            if item_id not in prev_map:
                await self._emit(EduVulcanEvent(add_event, pupil_id, item))
            elif update_event is not None and prev_map[item_id][0] != new_hash:
                await self._emit(
                    EduVulcanEvent(update_event, pupil_id, item, previous=prev_map[item_id][1])
                )

    async def _poll_resource(self, pupil_id: int, resource: str) -> None:
        if (pupil_id, resource) in self._disabled_resources:
            return

        today = date.today()
        end_date = today + timedelta(days=self._lookahead_days)

        try:
            if resource == "grades":
                items = await self._client.get_grades(pupil_id)
                await self._diff_list(
                    pupil_id, resource, items, EventType.GRADE_ADDED, EventType.GRADE_UPDATED
                )
            elif resource == "schedule":
                items = await self._client.get_schedule_changes(pupil_id, today, end_date)
                await self._diff_list(
                    pupil_id,
                    resource,
                    items,
                    EventType.SCHEDULE_CHANGED,
                    EventType.SCHEDULE_CHANGED,
                )
            elif resource == "homework":
                items = await self._client.get_homework(pupil_id, today, end_date)
                await self._diff_list(pupil_id, resource, items, EventType.HOMEWORK_ADDED)
            elif resource == "exams":
                items = await self._client.get_exams(pupil_id, today, end_date)
                await self._diff_list(pupil_id, resource, items, EventType.EXAM_ADDED)
            elif resource == "attendance":
                items = await self._client.get_attendance(
                    pupil_id, today - timedelta(days=7), today
                )
                await self._diff_list(
                    pupil_id,
                    resource,
                    items,
                    EventType.ATTENDANCE_UPDATED,
                    EventType.ATTENDANCE_UPDATED,
                )
            elif resource == "messages":
                items = await self._client.get_messages(pupil_id)
                await self._diff_list(pupil_id, resource, items, EventType.MESSAGE_RECEIVED)
            elif resource == "lucky_number":
                lucky = await self._client.get_lucky_number(pupil_id, today)
                if lucky is not None:
                    lucky_hash = hashlib.sha256(
                        json.dumps(lucky, sort_keys=True, default=str).encode("utf-8")
                    ).hexdigest()
                    is_first = pupil_id not in self._lucky_snapshots
                    prev = self._lucky_snapshots.get(pupil_id)
                    self._lucky_snapshots[pupil_id] = lucky_hash
                    if (not is_first or self._emit_initial) and prev != lucky_hash:
                        await self._emit(
                            EduVulcanEvent(EventType.LUCKY_NUMBER_UPDATED, pupil_id, lucky)
                        )
        except EndpointNotSupportedError:
            _LOGGER.info("Disabling unsupported endpoint '%s' for pupil %s", resource, pupil_id)
            self._disabled_resources.add((pupil_id, resource))

    async def poll_once(self, pupil_id: int | None = None, force: bool = True) -> None:
        """Run one poll cycle across all due resources."""
        if pupil_id is not None:
            target_ids = [pupil_id]
        elif self._pupil_ids is not None:
            target_ids = list(self._pupil_ids)
        else:
            target_ids = [s.pupil_id for s in await self._client.get_students()]

        now = asyncio.get_running_loop().time()
        resource_intervals = {
            "grades": self._intervals.grades,
            "schedule": self._intervals.schedule,
            "homework": self._intervals.homework,
            "exams": self._intervals.exams,
            "attendance": self._intervals.attendance,
            "messages": self._intervals.messages,
            "lucky_number": self._intervals.lucky_number,
        }

        for pid in target_ids:
            for resource, interval in resource_intervals.items():
                key = (pid, resource)
                last = self._last_polled.get(key)
                if not force and last is not None and (now - last) < interval:
                    continue
                try:
                    await self._poll_resource(pid, resource)
                except ReauthRequiredError:
                    raise
                except Exception:
                    _LOGGER.exception("Error polling resource '%s' for pupil %s", resource, pid)
                else:
                    self._last_polled[key] = now

    async def _run_loop(self) -> None:
        backoff = 5.0
        while not self._stop_event.is_set():
            try:
                await self.poll_once(force=False)
                backoff = 5.0
                sleep_for = min(
                    self._intervals.grades,
                    self._intervals.schedule,
                    self._intervals.homework,
                    self._intervals.exams,
                    self._intervals.attendance,
                    self._intervals.messages,
                    60.0,
                )
            except ReauthRequiredError as err:
                _LOGGER.warning("Reauth required during polling: %s", err)
                await self._emit(EduVulcanEvent(EventType.AUTH_REAUTH_REQUIRED, None, str(err)))
                sleep_for = backoff
                backoff = min(backoff * 2, 3600.0)
            except Exception:
                _LOGGER.exception("Error during eduVULCAN poll cycle")
                sleep_for = backoff
                backoff = min(backoff * 2, 600.0)

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=sleep_for)
            except TimeoutError:
                pass

    def start(self) -> asyncio.Task[None]:
        """Start background polling task."""
        if self._task is not None and not self._task.done():
            return self._task
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop())
        return self._task

    async def stop(self) -> None:
        """Stop background polling task cleanly."""
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
