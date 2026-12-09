"""Optional live integration test against a real eduVULCAN account.

Skipped automatically unless EDUVULCAN_AP_FILE or EDUVULCAN_SESSION_FILE is set.
"""

import os
from datetime import date, timedelta
from pathlib import Path

import pytest

from eduvulcan import (
    AttendanceRecord,
    EduVulcanClient,
    EndpointNotSupportedError,
    Exam,
    Grade,
    Homework,
    JsonFileStorage,
    Lesson,
    Message,
)

AP_FILE = os.environ.get("EDUVULCAN_AP_FILE")
SESSION_FILE = os.environ.get("EDUVULCAN_SESSION_FILE")

pytestmark = pytest.mark.skipif(
    not AP_FILE and not SESSION_FILE,
    reason="Set EDUVULCAN_AP_FILE or EDUVULCAN_SESSION_FILE to run live integration tests.",
)


@pytest.mark.asyncio
async def test_live_authorize_and_read_data(tmp_path: Path):
    session_path = Path(SESSION_FILE) if SESSION_FILE else tmp_path / "session.json"
    storage = JsonFileStorage(session_path)

    async with EduVulcanClient(storage=storage) as client:
        if AP_FILE and not session_path.exists():
            students = await client.bootstrap(Path(AP_FILE).read_text(encoding="utf-8"))
        else:
            await client.ensure_valid_tokens()
            students = await client.get_students()

        assert len(students) >= 1
        pupil_id = students[0].pupil_id

        today = date.today()
        grades = await client.get_grades(pupil_id)
        schedule = await client.get_schedule(pupil_id, today, today + timedelta(days=7))
        homework = await client.get_homework(pupil_id, today, today + timedelta(days=7))
        exams = await client.get_exams(pupil_id, today, today + timedelta(days=7))
        attendance = await client.get_attendance(pupil_id, today - timedelta(days=7), today)
        messages = await client.get_messages(pupil_id)

        assert isinstance(grades, list)
        assert all(isinstance(g, Grade) for g in grades)
        assert isinstance(schedule, list)
        assert all(isinstance(item, Lesson) for item in schedule)
        assert isinstance(homework, list)
        assert all(isinstance(h, Homework) for h in homework)
        assert isinstance(exams, list)
        assert all(isinstance(e, Exam) for e in exams)
        assert isinstance(attendance, list)
        assert all(isinstance(a, AttendanceRecord) for a in attendance)
        assert isinstance(messages, list)
        assert all(isinstance(m, Message) for m in messages)

        # Optional endpoint that may return 404 on some tenants (e.g., Lublin)
        try:
            await client.get_lucky_number(pupil_id, today)
        except EndpointNotSupportedError:
            pass
