"""High-level async eduVULCAN client for Home Assistant and standalone Python apps."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlencode

import aiohttp

from eduvulcan.auth.ap import parse_ap_input, refresh_ap_if_needed
from eduvulcan.auth.register import register_hebe_students, register_jwt_for_all_tenants
from eduvulcan.auth.routing import fetch_routing_rules
from eduvulcan.constants import ENDPOINTS
from eduvulcan.crypto.keypair import generate_keypair
from eduvulcan.exceptions import ReauthRequiredError, SessionNotBootstrappedError
from eduvulcan.http import HebeHttpClient
from eduvulcan.models import (
    AttendanceRecord,
    Exam,
    Grade,
    Homework,
    Lesson,
    Message,
    MessageFolder,
    ScheduleExtra,
    SessionData,
    Student,
    Trip,
    UserEvent,
    Vacation,
)
from eduvulcan.storage import MemoryStorage, SessionStorage


def _fmt_date(d: date | datetime | None) -> str:
    if d is None:
        d = date.today()
    if isinstance(d, datetime):
        d = d.date()
    return d.strftime("%Y-%m-%d")


class EduVulcanClient:
    """Async client managing device registration, automatic token refresh, and data reads."""

    def __init__(
        self,
        storage: SessionStorage | None = None,
        http_session: aiohttp.ClientSession | None = None,
        tenant_overrides: dict[str, str] | None = None,
        auto_refresh: bool = True,
        token_refresh_margin_seconds: int = 300,
    ) -> None:
        self._storage: SessionStorage = storage or MemoryStorage()
        self._http = HebeHttpClient(session=http_session)
        self._tenant_overrides = tenant_overrides
        self._auto_refresh = auto_refresh
        self._refresh_margin = token_refresh_margin_seconds
        self._token_lock = asyncio.Lock()

    async def __aenter__(self) -> EduVulcanClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        await self._http.close()

    async def _require_session(self) -> SessionData:
        session = await self._storage.load()
        if session is None:
            raise SessionNotBootstrappedError()
        return session

    async def bootstrap(self, ap_raw: str | dict[str, Any]) -> list[Student]:
        """Register a new RSA-2048 device from https://eduvulcan.pl/api/ap payload."""
        ap = parse_ap_input(ap_raw)
        if not ap.success:
            raise ReauthRequiredError(
                f"/api/ap indicates login error: {ap.error_message or 'unknown'}"
            )

        keypair = await asyncio.to_thread(generate_keypair)
        routing_rules = await fetch_routing_rules(self._http.session)
        rest_urls = await register_jwt_for_all_tenants(
            http=self._http,
            keypair=keypair,
            tokens=ap.tokens,
            tenant_overrides=self._tenant_overrides,
            routing_rules=routing_rules,
        )

        students: list[Student] = []
        for rest_url in rest_urls:
            students.extend(await register_hebe_students(self._http, keypair, rest_url))

        session = SessionData(
            keypair=keypair,
            ap=ap,
            rest_urls=rest_urls,
            students=students,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        await self._storage.save(session)
        return students

    async def ensure_valid_tokens(self) -> SessionData:
        """Refresh /api/ap JWTs using Bearer AccessToken if expired or expiring soon."""
        async with self._token_lock:
            session = await self._require_session()
            refreshed_ap, changed = await refresh_ap_if_needed(
                self._http.session,
                session.ap,
                margin_seconds=self._refresh_margin,
            )
            if changed:
                session = SessionData(
                    keypair=session.keypair,
                    ap=refreshed_ap,
                    rest_urls=session.rest_urls,
                    students=session.students,
                    updated_at=datetime.now(timezone.utc).isoformat(),
                )
                await self._storage.save(session)
            return session

    async def reset_session(self) -> None:
        await self._storage.clear()

    async def get_students(self, refresh: bool = False) -> list[Student]:
        session = await self.ensure_valid_tokens() if self._auto_refresh else await self._require_session()
        if not refresh:
            return list(session.students)

        students: list[Student] = []
        for rest_url in session.rest_urls:
            students.extend(await register_hebe_students(self._http, session.keypair, rest_url))
        session = SessionData(
            keypair=session.keypair,
            ap=session.ap,
            rest_urls=session.rest_urls,
            students=students,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        await self._storage.save(session)
        return list(students)

    async def resolve_student(self, pupil_id: int | None = None) -> Student:
        students = await self.get_students(refresh=False)
        if not students:
            raise SessionNotBootstrappedError()
        if pupil_id is None:
            return students[0]
        for student in students:
            if student.pupil_id == pupil_id:
                return student
        raise ValueError(f"Student with pupil_id={pupil_id} not found.")

    async def _get_by_pupil(
        self,
        endpoint: str,
        pupil_id: int | None = None,
        period_id: int | None = None,
        extra: dict[str, str | int] | None = None,
    ) -> Any:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        params: dict[str, str | int] = {
            "unitId": student.unit_id,
            "pupilId": student.pupil_id,
            "periodId": period_id if period_id is not None else student.current_period_id,
            "pageSize": 500,
        }
        if extra:
            params.update(extra)
        url = f"{student.pupil_base_url}/{endpoint}?{urlencode(params)}"
        return await self._http.get(session.keypair, url)

    async def get_grades(
        self, pupil_id: int | None = None, period_id: int | None = None
    ) -> list[Grade]:
        raw_items = await self._get_by_pupil(ENDPOINTS["GRADE"], pupil_id, period_id) or []
        return [Grade.from_hebe(item) for item in raw_items]

    async def get_grades_summary(
        self, pupil_id: int | None = None, period_id: int | None = None
    ) -> list[dict[str, Any]]:
        return list(await self._get_by_pupil(ENDPOINTS["GRADE_SUMMARY"], pupil_id, period_id) or [])

    async def get_grades_average(
        self, pupil_id: int | None = None, period_id: int | None = None
    ) -> list[dict[str, Any]]:
        return list(await self._get_by_pupil(ENDPOINTS["GRADE_AVERAGE"], pupil_id, period_id) or [])

    async def get_schedule(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Lesson]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["SCHEDULE"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [Lesson.from_hebe(item) for item in raw_items]

    async def get_schedule_changes(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[dict[str, Any]]:
        return list(
            await self._get_by_pupil(
                ENDPOINTS["SCHEDULE_CHANGES"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )

    async def get_schedule_extra(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[ScheduleExtra]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["SCHEDULE_EXTRA"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [ScheduleExtra.from_hebe(item) for item in raw_items]

    async def get_vacations(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Vacation]:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        params = urlencode(
            {
                "pupilId": student.pupil_id,
                "constituentId": student.constituent_id,
                "dateFrom": _fmt_date(date_from),
                "dateTo": _fmt_date(date_to),
                "pageSize": 500,
            }
        )
        url = f"{student.pupil_base_url}/{ENDPOINTS['VACATION']}?{params}"
        raw_items = await self._http.get(session.keypair, url) or []
        return [Vacation.from_hebe(item) for item in raw_items]

    async def get_trips(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Trip]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["TRIPS"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [Trip.from_hebe(item) for item in raw_items]

    async def get_user_events(
        self,
        pupil_id: int | None = None,
    ) -> list[UserEvent]:
        raw_items = await self._get_by_pupil(ENDPOINTS["USER_EVENTS"], pupil_id) or []
        return [UserEvent.from_hebe(item) for item in raw_items]

    async def get_homework(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Homework]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["HOMEWORK"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [Homework.from_hebe(item) for item in raw_items]

    async def get_exams(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Exam]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["EXAM"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [Exam.from_hebe(item) for item in raw_items]

    async def get_attendance(
        self,
        pupil_id: int | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[AttendanceRecord]:
        raw_items = (
            await self._get_by_pupil(
                ENDPOINTS["ATTENDANCE"],
                pupil_id,
                extra={"dateFrom": _fmt_date(date_from), "dateTo": _fmt_date(date_to)},
            )
            or []
        )
        return [AttendanceRecord.from_hebe(item) for item in raw_items]

    async def get_lucky_number(
        self, pupil_id: int | None = None, day: date | datetime | None = None
    ) -> dict[str, Any] | None:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        params = urlencode(
            {"constituentId": student.constituent_id, "day": _fmt_date(day)}
        )
        url = f"{student.pupil_base_url}/{ENDPOINTS['LUCKY_NUMBER']}?{params}"
        return await self._http.get(session.keypair, url)

    async def get_messages(
        self,
        pupil_id: int | None = None,
        folder: MessageFolder | int = MessageFolder.RECEIVED,
    ) -> list[Message]:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        if not student.message_box_key:
            raise ValueError(f"No MessageBox GlobalKey for pupil_id={student.pupil_id}")
        params = urlencode(
            {
                "box": student.message_box_key,
                "pupilId": student.pupil_id,
                "folder": int(folder),
                "lastId": -2147483648,
                "pageSize": 500,
            }
        )
        url = f"{student.pupil_base_url}/{ENDPOINTS['MESSAGES_RECEIVED']}?{params}"
        raw_items = await self._http.get(session.keypair, url) or []
        return [Message.from_hebe(item) for item in raw_items]

    async def get_addressbook(self, pupil_id: int | None = None) -> list[dict[str, Any]]:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        params = urlencode({"loginId": student.login_id or "", "pageSize": 500})
        url = f"{student.pupil_base_url}/{ENDPOINTS['ADDRESSBOOK']}?{params}"
        return list(await self._http.get(session.keypair, url) or [])

    async def get_messageboxes(self, pupil_id: int | None = None) -> list[dict[str, Any]]:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        params = urlencode({"loginId": student.login_id or "", "pageSize": 500})
        url = f"{student.pupil_base_url}/{ENDPOINTS['MESSAGEBOX']}?{params}"
        return list(await self._http.get(session.keypair, url) or [])

    async def get_internal_time(self, pupil_id: int | None = None) -> Any:
        session = (
            await self.ensure_valid_tokens()
            if self._auto_refresh
            else await self._require_session()
        )
        student = await self.resolve_student(pupil_id)
        url = f"{student.pupil_base_url}/{ENDPOINTS['INTERNAL_TIME']}"
        return await self._http.get(session.keypair, url)
