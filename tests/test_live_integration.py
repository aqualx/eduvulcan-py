"""Optional live integration test against a real eduVULCAN account.

Skipped automatically unless EDUVULCAN_AP_FILE or EDUVULCAN_SESSION_FILE is set.
"""

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from eduvulcan import (
    EduVulcanClient,
    EndpointNotSupportedError,
    JsonFileStorage,
    MessageFolder,
)
from eduvulcan.storage import write_sensitive_text

AP_FILE = os.environ.get("EDUVULCAN_AP_FILE")
SESSION_FILE = os.environ.get("EDUVULCAN_SESSION_FILE")

pytestmark = pytest.mark.skipif(
    not AP_FILE and not SESSION_FILE,
    reason="Set EDUVULCAN_AP_FILE or EDUVULCAN_SESSION_FILE to run live integration tests.",
)


def _sanitize_filename(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("._")
    return value or "unknown"


async def _debug_username(storage: JsonFileStorage, student: Any) -> str:
    username = ""
    session = await storage.load()
    if session is not None:
        username = session.ap.alias or session.ap.email or ""
    if "@" in username:
        username = username.split("@", 1)[0]
    if not username:
        username = f"pupil_{student.pupil_id}"
    return _sanitize_filename(username)


def _raw_results(results: Any) -> Any:
    if isinstance(results, list):
        return [_raw_results(item.raw if hasattr(item, "raw") else item) for item in results]
    if hasattr(results, "raw"):
        return results.raw
    if isinstance(results, dict):
        return results
    return results


async def _collect_debug_data(client: EduVulcanClient, student: Any, today: date) -> dict[str, Any]:
    week_ahead = today + timedelta(days=7)
    week_ago = today - timedelta(days=7)
    calls: dict[str, Any] = {}

    async def collect(name: str, call: Any) -> None:
        try:
            calls[name] = {
                "status": "ok",
                "data": _raw_results(await call()),
            }
        except EndpointNotSupportedError as exc:
            calls[name] = {"status": "not_supported", "error": str(exc)}
        except Exception as exc:
            calls[name] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

    await collect("grades", lambda: client.get_grades(student.pupil_id))
    await collect("grades_summary", lambda: client.get_grades_summary(student.pupil_id))
    await collect("grades_average", lambda: client.get_grades_average(student.pupil_id))
    await collect("schedule", lambda: client.get_schedule(student.pupil_id, today, week_ahead))
    await collect("schedule_changes", lambda: client.get_schedule_changes(student.pupil_id, today, week_ahead))
    await collect("schedule_extra", lambda: client.get_schedule_extra(student.pupil_id, today, week_ahead))
    await collect("vacations", lambda: client.get_vacations(student.pupil_id, today, week_ahead))
    await collect("trips", lambda: client.get_trips(student.pupil_id, today, week_ahead))
    await collect("user_events", lambda: client.get_user_events(student.pupil_id))
    await collect("homework", lambda: client.get_homework(student.pupil_id, today, week_ahead))
    await collect("exams", lambda: client.get_exams(student.pupil_id, today, week_ahead))
    await collect("attendance", lambda: client.get_attendance(student.pupil_id, week_ago, today))
    await collect("lucky_number", lambda: client.get_lucky_number(student.pupil_id, today))
    await collect("addressbook", lambda: client.get_addressbook(student.pupil_id))
    await collect("messageboxes", lambda: client.get_messageboxes(student.pupil_id))
    await collect("internal_time", lambda: client.get_internal_time(student.pupil_id))
    await collect("messages_received", lambda: client.get_messages(student.pupil_id, MessageFolder.RECEIVED))
    await collect("messages_sent", lambda: client.get_messages(student.pupil_id, MessageFolder.SENT))
    await collect("messages_deleted", lambda: client.get_messages(student.pupil_id, MessageFolder.DELETED))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "student": student.raw,
        "endpoints": calls,
    }


@pytest.mark.asyncio
async def test_live_authorize_and_read_data(tmp_path: Path):
    debug_dir = Path(os.environ.get("EDUVULCAN_DEBUG_DIR", "debug_output")).resolve()
    debug_dir.mkdir(parents=True, exist_ok=True)
    session_path = Path(SESSION_FILE) if SESSION_FILE else debug_dir / "session.json"
    storage = JsonFileStorage(session_path)

    async with EduVulcanClient(storage=storage) as client:
        if AP_FILE and not session_path.exists():
            students = await client.bootstrap(Path(AP_FILE).read_text(encoding="utf-8"))
        else:
            await client.ensure_valid_tokens()
            students = await client.get_students()

        assert len(students) >= 1
        today = date.today()

        for student in students:
            username = await _debug_username(storage, student)
            debug_data = await _collect_debug_data(client, student, today)
            debug_path = debug_dir / f"sessions_{username}_{student.pupil_id}.json"
            write_sensitive_text(
                debug_path,
                json.dumps(debug_data, indent=2, ensure_ascii=False, default=str),
            )

            grades = debug_data["endpoints"]["grades"]["data"]
            schedule = debug_data["endpoints"]["schedule"]["data"]
            schedule_changes = debug_data["endpoints"]["schedule_changes"]["data"]
            homework = debug_data["endpoints"]["homework"]["data"]
            exams = debug_data["endpoints"]["exams"]["data"]
            attendance = debug_data["endpoints"]["attendance"]["data"]
            messages = debug_data["endpoints"]["messages_received"]["data"]

            assert isinstance(grades, list)
            assert isinstance(schedule, list)
            assert isinstance(schedule_changes, list)
            assert isinstance(homework, list)
            assert isinstance(exams, list)
            assert isinstance(attendance, list)
            assert isinstance(messages, list)

            for optional_ep in ("schedule_extra", "vacations", "trips", "user_events"):
                ep_result = debug_data["endpoints"][optional_ep]
                assert ep_result["status"] in ("ok", "not_supported"), (
                    f"{optional_ep} failed: {ep_result}"
                )
                if ep_result["status"] == "ok":
                    assert isinstance(ep_result["data"], list)
