"""Typed data models for eduVULCAN."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import IntEnum
from typing import Any

from eduvulcan.crypto.keypair import KeyPair


class MessageFolder(IntEnum):
    """Message box folder IDs."""

    RECEIVED = 1
    SENT = 2
    DELETED = 3


@dataclass(slots=True)
class ApContent:
    """Parsed payload from https://eduvulcan.pl/api/ap."""

    success: bool
    tokens: list[str]
    access_token: str
    alias: str | None = None
    email: str | None = None
    given_name: str | None = None
    surname: str | None = None
    error_message: str | None = None
    capabilities: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "Success": self.success,
            "Tokens": self.tokens,
            "AccessToken": self.access_token,
            "Alias": self.alias,
            "Email": self.email,
            "GivenName": self.given_name,
            "Surname": self.surname,
            "ErrorMessage": self.error_message,
            "Capabilities": self.capabilities,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApContent:
        return cls(
            success=bool(data.get("Success", False)),
            tokens=list(data.get("Tokens") or []),
            access_token=str(data.get("AccessToken") or ""),
            alias=data.get("Alias"),
            email=data.get("Email"),
            given_name=data.get("GivenName"),
            surname=data.get("Surname"),
            error_message=data.get("ErrorMessage"),
            capabilities=list(data.get("Capabilities") or []),
        )


@dataclass(slots=True)
class Period:
    """School term/semester metadata."""

    id: int
    level: int
    number: int
    current: bool
    last: bool
    start_at: str = ""
    end_at: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Period:
        return cls(
            id=int(data["Id"]),
            level=int(data.get("Level", 0)),
            number=int(data.get("Number", 0)),
            current=bool(data.get("Current", False)),
            last=bool(data.get("Last", False)),
            start_at=str(data.get("StartAt") or ""),
            end_at=str(data.get("EndAt") or ""),
        )


@dataclass(slots=True)
class Student:
    """Registered pupil under an eduVULCAN tenant."""

    rest_url: str
    pupil_id: int
    first_name: str
    last_name: str
    class_name: str
    unit_id: int
    unit_symbol: str
    unit_name: str
    constituent_id: int
    periods: list[Period]
    message_box_key: str | None = None
    login_id: int | None = None
    unit_address: str = ""
    unit_rest_url: str = ""
    constituent_short: str = ""
    constituent_name: str = ""
    top_level_partition: str = ""
    partition: str = ""
    profile_id: str = ""
    caretaker_id: int | None = None
    pupil_number: int | None = None
    journal_id: int | None = None
    journal_start_at: str = ""
    journal_end_at: str = ""
    school_type: str = ""
    school_level: int | None = None
    educators: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    links: dict[str, str] = field(default_factory=dict)
    api_version: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def current_period(self) -> Period | None:
        for p in self.periods:
            if p.current:
                return p
        return self.periods[-1] if self.periods else None

    @property
    def current_period_id(self) -> int:
        period = self.current_period
        if period is not None:
            return period.id
        raise ValueError(f"No periods found for pupil {self.pupil_id}")

    @property
    def pupil_base_url(self) -> str:
        if self.unit_rest_url:
            base = self.unit_rest_url.rstrip("/")
            if base.endswith("/api"):
                base = base[:-4]
            return base
        return f"{self.rest_url}/{self.unit_symbol}"

    @property
    def portal_url(self) -> str | None:
        if self.top_level_partition and self.profile_id:
            return f"https://uczen.eduvulcan.pl/{self.top_level_partition}/start?profil={self.profile_id}"
        return None

    @property
    def questionnaire_root(self) -> str | None:
        return self.links.get("QuestionnaireRoot")

    @property
    def resources_url(self) -> str | None:
        return self.links.get("ExResourcesUrl")

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities

    def to_dict(self) -> dict[str, Any]:
        return {
            "rest_url": self.rest_url,
            "raw": self.raw,
        }

    @classmethod
    def from_hebe(cls, rest_url: str, raw: dict[str, Any]) -> Student:
        pupil = raw["Pupil"]
        unit = raw["Unit"]
        constituent = raw.get("ConstituentUnit") or {}
        periods = [Period.from_dict(p) for p in (raw.get("Periods") or [])]
        msg_box = raw.get("MessageBox") or {}
        login = raw.get("Login") or {}
        journal = raw.get("Journal") or {}
        version = raw.get("Version") or {}
        descriptors = raw.get("Descriptors") or []

        login_id = login.get("Id")
        if login_id is None:
            login_id = pupil.get("LoginId")

        school_type = ""
        school_level: int | None = None
        for desc in descriptors:
            name = desc.get("Name")
            if name == "Typ szkoły" and desc.get("Params"):
                school_type = str(desc["Params"])
            elif name == "Poziom" and desc.get("Scale") is not None:
                school_level = int(desc["Scale"])

        api_version = ""
        if isinstance(version, dict) and "Major" in version:
            api_version = ".".join(
                str(version.get(k, 0)) for k in ("Major", "Minor", "Build", "Revision")
            )

        unit_name = " ".join(
            str(unit.get("DisplayName") or unit.get("Name") or "").split()
        )
        links = {
            str(k): str(v)
            for k, v in (raw.get("Links") or {}).items()
            if v is not None
        }
        educators = [
            str(e["Name"])
            for e in (raw.get("EducatorsList") or [])
            if isinstance(e, dict) and e.get("Name")
        ]

        return cls(
            rest_url=rest_url,
            pupil_id=int(pupil["Id"]),
            first_name=str(pupil.get("FirstName", "")),
            last_name=str(pupil.get("Surname", "")),
            class_name=str(raw.get("ClassDisplay", "")),
            unit_id=int(unit["Id"]),
            unit_symbol=str(unit["Symbol"]),
            unit_name=unit_name,
            constituent_id=int(constituent.get("Id", 0)),
            periods=periods,
            message_box_key=msg_box.get("GlobalKey"),
            login_id=int(login_id) if login_id is not None else None,
            unit_address=str(unit.get("Address") or ""),
            unit_rest_url=str(unit.get("RestURL") or ""),
            constituent_short=str(constituent.get("Short") or ""),
            constituent_name=str(constituent.get("Name") or ""),
            top_level_partition=str(raw.get("TopLevelPartition") or ""),
            partition=str(raw.get("Partition") or ""),
            profile_id=str(raw.get("ProfileId") or ""),
            caretaker_id=(
                int(raw["CaretakerId"])
                if raw.get("CaretakerId") is not None
                else None
            ),
            pupil_number=(
                int(journal["PupilNumber"])
                if journal.get("PupilNumber") is not None
                else None
            ),
            journal_id=int(journal["Id"]) if journal.get("Id") is not None else None,
            journal_start_at=str(journal.get("StartAt") or ""),
            journal_end_at=str(journal.get("EndAt") or ""),
            school_type=school_type,
            school_level=school_level,
            educators=educators,
            capabilities=[str(c) for c in (raw.get("Capabilities") or [])],
            links=links,
            api_version=api_version,
            raw=raw,
        )


@dataclass(slots=True)
class SessionData:
    """Persisted device registration, tokens, and students."""

    keypair: KeyPair
    ap: ApContent
    rest_urls: list[str]
    students: list[Student]
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "keypair": self.keypair.to_dict(),
            "ap": self.ap.to_dict(),
            "rest_urls": self.rest_urls,
            "students": [s.to_dict() for s in self.students],
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionData:
        return cls(
            keypair=KeyPair.from_dict(data["keypair"]),
            ap=ApContent.from_dict(data["ap"]),
            rest_urls=list(data.get("rest_urls") or []),
            students=[
                Student.from_hebe(s["rest_url"], s["raw"])
                for s in (data.get("students") or [])
            ],
            updated_at=str(data.get("updated_at") or ""),
        )


_PLUS_MULT_RE = re.compile(r"^\s*(\d+)\s*x\s*([+-])\s*$", re.IGNORECASE)
_PLUS_ONLY_RE = re.compile(r"^\s*([+-]+)\s*$")
_PCT_RE = re.compile(r"^\s*\[?\s*(\d+(?:[.,]\d+)?)\s*%\s*\]?\s*$")
_FRAC_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*$")
_GRADE_PM_RE = re.compile(r"^\s*([1-6])\s*([+-])\s*$")
_NUM_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*$")


def normalize_grade(
    content: str,
    content_raw: str = "",
    value: float | None = None,
    comment: str = "",
) -> tuple[float | None, int, int]:
    """Normalize a VULCAN grade into (scale_1_to_6, plus_count, minus_count)."""
    c = (content or "").strip()
    cr = (content_raw or "").strip()
    cm = (comment or "").strip()

    combined = f"{c}{cm}" if cm in ("+", "-") and c in {"1", "2", "3", "4", "5", "6"} else c
    candidates = [s for s in (combined, c, cr) if s]

    for s in candidates:
        m = _PLUS_MULT_RE.match(s)
        if m:
            cnt = int(m.group(1))
            return (None, cnt, 0) if m.group(2) == "+" else (None, 0, cnt)
        m = _PLUS_ONLY_RE.match(s)
        if m:
            tokens = m.group(1)
            return (None, tokens.count("+"), tokens.count("-"))

    for s in candidates:
        m = _PCT_RE.match(s)
        if m:
            pct = float(m.group(1).replace(",", "."))
            return (max(1.0, min(6.0, round((pct / 100.0) * 6.0, 2))), 0, 0)

    for s in candidates:
        m = _FRAC_RE.match(s)
        if m:
            num = float(m.group(1).replace(",", "."))
            denom = float(m.group(2).replace(",", "."))
            if denom > 0 and 0 <= num <= denom:
                return (max(1.0, min(6.0, round((num / denom) * 6.0, 2))), 0, 0)

    for s in candidates:
        m = _GRADE_PM_RE.match(s)
        if m:
            base = float(m.group(1))
            if value is not None and 1.0 <= value <= 6.0 and value != base:
                return (round(float(value), 2), 0, 0)
            adj = base + 0.5 if m.group(2) == "+" else base - 0.25
            return (max(1.0, min(6.0, round(adj, 2))), 0, 0)

    if value is not None:
        v = float(value)
        if 1.0 <= v <= 6.0:
            return (round(v, 2), 0, 0)
        if 6.0 < v <= 100.0:
            return (max(1.0, min(6.0, round((v / 100.0) * 6.0, 2))), 0, 0)

    for s in candidates:
        m = _NUM_RE.match(s)
        if m:
            n = float(m.group(1).replace(",", "."))
            if 1.0 <= n <= 6.0:
                return (round(n, 2), 0, 0)
            if 6.0 < n <= 100.0:
                return (max(1.0, min(6.0, round((n / 100.0) * 6.0, 2))), 0, 0)

    return (None, 0, 0)


@dataclass(slots=True)
class Grade:
    """Single grade entry from grade/byPupil."""

    id: int
    key: str
    pupil_id: int
    content: str
    content_raw: str
    comment: str
    value: float | None
    weight: float
    subject_name: str
    category_name: str
    column_name: str
    creator_name: str
    created_at: str
    modified_at: str
    normalized_value: float | None = None
    plus_count: int = 0
    minus_count: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Grade:
        col = raw.get("Column") or {}
        subj = col.get("Subject") or {}
        cat = col.get("Category") or {}
        creator = raw.get("Creator") or {}
        val = raw.get("Value")
        weight = col.get("Weight")
        content = str(raw.get("Content") or "")
        content_raw = str(raw.get("ContentRaw") or "")
        comment = str(raw.get("Comment") or "")
        val_f = float(val) if val is not None else None
        norm_val, plus_cnt, minus_cnt = normalize_grade(content, content_raw, val_f, comment)
        return cls(
            id=int(raw["Id"]),
            key=str(raw.get("Key") or ""),
            pupil_id=int(raw.get("PupilId", 0)),
            content=content,
            content_raw=content_raw,
            comment=comment,
            value=val_f,
            weight=float(weight) if weight is not None else 0.0,
            subject_name=str(subj.get("Name") or ""),
            category_name=str(cat.get("Name") or ""),
            column_name=str(col.get("Name") or ""),
            creator_name=str(creator.get("DisplayName") or ""),
            created_at=str(raw.get("CreatedAt") or ""),
            modified_at=str(raw.get("ModifiedAt") or ""),
            normalized_value=norm_val,
            plus_count=plus_cnt,
            minus_count=minus_cnt,
            raw=raw,
        )


@dataclass(slots=True)
class ScheduleChange:
    """Single timetable change entry from schedule/changes/byPupil."""

    id: int
    schedule_id: int | None
    lesson_date: str
    change_date: str
    start_time: str
    end_time: str
    time_slot_display: str
    position: int
    subject_name: str
    room_code: str
    teacher_name: str
    class_name: str
    change_type: int | None
    reason: str
    note: str
    class_absence: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def is_canceled(self) -> bool:
        return self.change_type == 1

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> ScheduleChange:
        slot = raw.get("TimeSlot") or {}
        subj = raw.get("Subject") or {}
        room = raw.get("Room") or {}
        teacher = raw.get("TeacherPrimary") or {}
        clazz = raw.get("Clazz") or {}
        change_obj = raw.get("Change")
        change_type = (
            int(change_obj["Type"])
            if isinstance(change_obj, dict) and change_obj.get("Type") is not None
            else None
        )
        lesson_date_obj = raw.get("DateAt") or raw.get("LessonDate")
        lesson_date = (
            lesson_date_obj.get("Date")
            if isinstance(lesson_date_obj, dict)
            else (lesson_date_obj or "")
        )
        change_date_obj = raw.get("ChangeDateAt") or raw.get("ChangeDate")
        change_date = (
            change_date_obj.get("Date")
            if isinstance(change_date_obj, dict)
            else (change_date_obj or "")
        )
        note = raw.get("Note") or raw.get("PupilNote") or raw.get("Description") or ""
        sched_id = raw.get("ScheduleId")
        return cls(
            id=int(raw["Id"]),
            schedule_id=int(sched_id) if sched_id is not None else None,
            lesson_date=str(lesson_date or ""),
            change_date=str(change_date or ""),
            start_time=str(slot.get("Start") or ""),
            end_time=str(slot.get("End") or ""),
            time_slot_display=str(slot.get("Display") or ""),
            position=int(slot.get("Position") or 0),
            subject_name=str(subj.get("Name") or ""),
            room_code=str(room.get("Code") or ""),
            teacher_name=str(teacher.get("DisplayName") or ""),
            class_name=str(clazz.get("DisplayName") or ""),
            change_type=change_type,
            reason=str(raw.get("Reason") or ""),
            note=str(note),
            class_absence=bool(raw.get("ClassAbsence", False)),
            raw=raw,
        )


@dataclass(slots=True)
class Lesson:
    """Single timetable entry from schedule/byPupil."""

    id: int
    date_at: str
    start_time: str
    end_time: str
    time_slot_display: str
    position: int
    subject_name: str
    room_code: str
    teacher_name: str
    class_name: str
    is_substitution: bool
    change: dict[str, Any] | None
    visible: bool = True
    change_type: int | None = None
    is_canceled: bool = False
    is_added: bool = False
    is_class_absence: bool = False
    change_reason: str = ""
    change_note: str = ""
    original_subject_name: str = ""
    original_teacher_name: str = ""
    original_room_code: str = ""
    event: str = ""
    secondary_teacher_name: str = ""
    group_name: str = ""
    is_extra: bool = False
    is_all_day: bool = False
    event_kind: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Lesson:
        slot = raw.get("TimeSlot") or {}
        subj = raw.get("Subject") or {}
        room = raw.get("Room") or {}
        teacher = raw.get("TeacherPrimary") or {}
        teacher2 = raw.get("TeacherSecondary") or {}
        clazz = raw.get("Clazz") or {}
        dist = raw.get("Distribution") or {}
        date_obj = raw.get("Date")
        date_at = raw.get("DateAt") or (date_obj.get("Date") if isinstance(date_obj, dict) else "") or ""
        change_obj = raw.get("Change")
        change_type = (
            int(change_obj["Type"])
            if isinstance(change_obj, dict) and change_obj.get("Type") is not None
            else None
        )
        visible = bool(raw.get("Visible", True))
        is_class_absence = change_type == 4
        is_canceled = (not visible) or (change_type == 1)
        is_added = False
        is_substitution = (
            (bool(raw.get("Substitution") is not None) or (change_type in (2, 3)))
            and not is_canceled
            and not is_class_absence
        )
        start_time = _normalize_hm(slot.get("Start"))
        end_time = _normalize_hm(slot.get("End"))
        event_text = str(raw.get("Event") or "")
        subject_name = str(subj.get("Name") or "") or event_text
        is_all_day = not start_time and not end_time
        return cls(
            id=int(raw["Id"]),
            date_at=str(date_at),
            start_time=start_time,
            end_time=end_time,
            time_slot_display=str(slot.get("Display") or ""),
            position=int(slot.get("Position") or 0),
            subject_name=subject_name,
            room_code=str(room.get("Code") or ""),
            teacher_name=str(teacher.get("DisplayName") or ""),
            class_name=str(clazz.get("DisplayName") or ""),
            is_substitution=is_substitution,
            change=change_obj,
            visible=visible,
            change_type=change_type,
            is_canceled=is_canceled,
            is_added=is_added,
            is_class_absence=is_class_absence,
            event=event_text,
            secondary_teacher_name=str(teacher2.get("DisplayName") or ""),
            group_name=str(dist.get("Name") or dist.get("Shortcut") or ""),
            is_extra=False,
            is_all_day=is_all_day,
            event_kind="",
            raw=raw,
        )


def merge_schedule_changes(
    schedule: list[Lesson],
    changes: list[ScheduleChange | dict[str, Any]],
) -> list[Lesson]:
    """Overlay schedule/changes/byPupil onto base schedule/byPupil lessons."""
    parsed = [
        c if isinstance(c, ScheduleChange) else ScheduleChange.from_hebe(c)
        for c in changes
    ]
    if not parsed:
        return list(schedule)

    by_schedule_id: dict[int, ScheduleChange] = {}
    by_slot: dict[tuple[str, int], ScheduleChange] = {}
    for ch in parsed:
        eff_date = ch.lesson_date or ch.change_date
        if ch.schedule_id is not None:
            by_schedule_id[ch.schedule_id] = ch
        if eff_date and ch.position:
            by_slot[(eff_date[:10], ch.position)] = ch

    matched_ids: set[int] = set()
    merged: list[Lesson] = []
    for lesson in schedule:
        ch = by_schedule_id.get(lesson.id) or by_slot.get(
            (lesson.date_at[:10], lesson.position)
        )
        if ch is None:
            merged.append(lesson)
            continue
        matched_ids.add(ch.id)
        ctype = ch.change_type if ch.change_type is not None else lesson.change_type
        is_class_absence = lesson.is_class_absence or ch.class_absence or (ctype == 4)
        is_canceled = lesson.is_canceled or (ctype == 1)
        is_added = False
        eff_date = ch.change_date or ch.lesson_date or lesson.date_at
        if is_class_absence and not is_canceled:
            replacement_name = (
                ch.subject_name
                or str(ch.raw.get("Event") or "")
                or ch.reason
                or ch.note
            )
            if replacement_name:
                new_subject = replacement_name
                new_room = ch.room_code
                new_teacher = ch.teacher_name
                orig_subject = (
                    lesson.subject_name
                    if lesson.subject_name and lesson.subject_name != new_subject
                    else ""
                )
                orig_room = (
                    lesson.room_code
                    if lesson.room_code and lesson.room_code != new_room
                    else ""
                )
                orig_teacher = (
                    lesson.teacher_name
                    if lesson.teacher_name and lesson.teacher_name != new_teacher
                    else ""
                )
                is_sub = True
            else:
                is_canceled = True
                is_sub = False
                new_subject = lesson.subject_name
                new_room = lesson.room_code
                new_teacher = lesson.teacher_name
                orig_subject = ""
                orig_room = ""
                orig_teacher = ""
        else:
            is_sub = (lesson.is_substitution or (ctype in (2, 3))) and not is_canceled
            new_subject = ch.subject_name or lesson.subject_name
            new_room = ch.room_code or lesson.room_code
            new_teacher = ch.teacher_name or lesson.teacher_name
            orig_subject = (
                lesson.subject_name
                if lesson.subject_name and new_subject != lesson.subject_name
                else ""
            )
            orig_room = (
                lesson.room_code
                if lesson.room_code and new_room != lesson.room_code
                else ""
            )
            orig_teacher = (
                lesson.teacher_name
                if lesson.teacher_name and new_teacher != lesson.teacher_name
                else ""
            )
        merged.append(
            Lesson(
                id=lesson.id,
                date_at=eff_date,
                start_time=ch.start_time or lesson.start_time,
                end_time=ch.end_time or lesson.end_time,
                time_slot_display=ch.time_slot_display or lesson.time_slot_display,
                position=ch.position or lesson.position,
                subject_name=new_subject,
                room_code=new_room,
                teacher_name=new_teacher,
                class_name=ch.class_name or lesson.class_name,
                is_substitution=is_sub,
                change=ch.raw.get("Change") or lesson.change,
                visible=lesson.visible and not is_canceled,
                change_type=ctype,
                is_canceled=is_canceled,
                is_added=is_added,
                is_class_absence=is_class_absence,
                change_reason=ch.reason,
                change_note=ch.note,
                original_subject_name=orig_subject,
                original_teacher_name=orig_teacher,
                original_room_code=orig_room,
                event=str(ch.raw.get("Event") or lesson.event),
                secondary_teacher_name=lesson.secondary_teacher_name,
                group_name=lesson.group_name,
                is_extra=lesson.is_extra,
                is_all_day=not (ch.start_time or lesson.start_time) and not (ch.end_time or lesson.end_time),
                event_kind=lesson.event_kind,
                raw=lesson.raw,
            )
        )

    for ch in parsed:
        eff_date = ch.change_date or ch.lesson_date
        if ch.id in matched_ids or not eff_date or ch.is_canceled:
            continue
        is_ca = ch.class_absence or (ch.change_type == 4)
        if is_ca:
            replacement_name = (
                ch.subject_name
                or str(ch.raw.get("Event") or "")
                or ch.reason
                or ch.note
            )
            if not replacement_name:
                continue
            merged.append(
                Lesson(
                    id=ch.schedule_id or ch.id,
                    date_at=eff_date,
                    start_time=ch.start_time,
                    end_time=ch.end_time,
                    time_slot_display=ch.time_slot_display,
                    position=ch.position,
                    subject_name=replacement_name,
                    room_code=ch.room_code,
                    teacher_name=ch.teacher_name,
                    class_name=ch.class_name,
                    is_substitution=True,
                    change=ch.raw.get("Change"),
                    visible=True,
                    change_type=ch.change_type,
                    is_canceled=False,
                    is_added=False,
                    is_class_absence=True,
                    change_reason=ch.reason,
                    change_note=ch.note,
                    event=str(ch.raw.get("Event") or ""),
                    is_all_day=not ch.start_time and not ch.end_time,
                    raw=ch.raw,
                )
            )
            continue
        merged.append(
            Lesson(
                id=ch.schedule_id or ch.id,
                date_at=eff_date,
                start_time=ch.start_time,
                end_time=ch.end_time,
                time_slot_display=ch.time_slot_display,
                position=ch.position,
                subject_name=ch.subject_name,
                room_code=ch.room_code,
                teacher_name=ch.teacher_name,
                class_name=ch.class_name,
                is_substitution=False,
                change=ch.raw.get("Change"),
                visible=True,
                change_type=ch.change_type,
                is_canceled=False,
                is_added=True,
                change_reason=ch.reason,
                change_note=ch.note,
                event=str(ch.raw.get("Event") or ""),
                is_all_day=not ch.start_time and not ch.end_time,
                raw=ch.raw,
            )
        )

    return _collapse_class_absences(merged)


def _collapse_class_absences(lessons: list[Lesson]) -> list[Lesson]:
    """Collapse consecutive class-absence replacement slots on the same day into one spanning lesson."""
    ordered = sorted(
        lessons,
        key=lambda l: (l.date_at[:10], l.position, l.start_time, l.id),
    )
    collapsed: list[Lesson] = []
    idx = 0
    while idx < len(ordered):
        first = ordered[idx]
        if not (first.is_class_absence and not first.is_canceled):
            collapsed.append(first)
            idx += 1
            continue

        group = [first]
        last_pos = first.position
        key = (
            first.date_at[:10],
            first.subject_name.strip().lower(),
            first.room_code,
            first.teacher_name,
        )
        j = idx + 1
        while j < len(ordered):
            curr = ordered[j]
            if not (curr.is_class_absence and not curr.is_canceled):
                break
            curr_key = (
                curr.date_at[:10],
                curr.subject_name.strip().lower(),
                curr.room_code,
                curr.teacher_name,
            )
            if curr_key != key:
                break
            if last_pos > 0 and curr.position > 0:
                consecutive = curr.position == last_pos + 1
            else:
                consecutive = curr.start_time >= group[-1].end_time
            if not consecutive:
                break
            group.append(curr)
            last_pos = curr.position
            j += 1

        if len(group) == 1:
            collapsed.append(first)
        else:
            last = group[-1]
            orig_subjects = ", ".join(
                dict.fromkeys(
                    item.original_subject_name
                    for item in group
                    if item.original_subject_name
                )
            )
            slot_display = (
                f"{first.start_time}-{last.end_time}"
                if first.start_time and last.end_time
                else first.time_slot_display
            )
            collapsed.append(
                Lesson(
                    id=first.id,
                    date_at=first.date_at,
                    start_time=first.start_time,
                    end_time=last.end_time,
                    time_slot_display=slot_display,
                    position=first.position,
                    subject_name=first.subject_name,
                    room_code=first.room_code,
                    teacher_name=first.teacher_name,
                    class_name=first.class_name,
                    is_substitution=True,
                    change=first.change,
                    visible=True,
                    change_type=first.change_type,
                    is_canceled=False,
                    is_added=False,
                    is_class_absence=True,
                    change_reason=first.change_reason,
                    change_note=first.change_note,
                    original_subject_name=orig_subjects,
                    original_teacher_name="",
                    original_room_code="",
                    event=first.event,
                    secondary_teacher_name=first.secondary_teacher_name,
                    group_name=first.group_name,
                    is_extra=first.is_extra,
                    is_all_day=first.is_all_day,
                    event_kind=first.event_kind,
                    raw=first.raw,
                )
            )
        idx = j

    return collapsed


def _extract_date_str(val: Any) -> str:
    if isinstance(val, dict):
        val = val.get("Date") or val.get("DateAt") or ""
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    s = str(val or "").strip()
    return s[:10] if len(s) >= 10 else s


def _normalize_hm(val: Any) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if len(s) >= 5 and s[2] == ":":
        return s[:5]
    return s


def _to_date_obj(val: date | datetime | str | None) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = _extract_date_str(val)
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _expand_date_range(
    start_str: str,
    end_str: str = "",
    *,
    date_from: date | datetime | None = None,
    date_to: date | datetime | None = None,
) -> list[str]:
    start_d = _to_date_obj(start_str)
    if start_d is None:
        return []
    end_d = _to_date_obj(end_str) or start_d
    if end_d < start_d:
        end_d = start_d

    win_from = _to_date_obj(date_from)
    win_to = _to_date_obj(date_to)
    if win_from is not None and start_d < win_from:
        start_d = win_from
    if win_to is not None and end_d > win_to:
        end_d = win_to
    if start_d > end_d:
        return []

    days: list[str] = []
    cur = start_d
    while cur <= end_d:
        days.append(cur.isoformat())
        cur += timedelta(days=1)
    return days


@dataclass(slots=True)
class ScheduleExtra:
    """Additional / extracurricular class from schedule/extra/withchanges/byPupil."""

    id: int
    schedule_extra_id: int
    date_at: str
    start_time: str
    end_time: str
    time_slot_display: str
    position: int
    subject_name: str
    extra_description: str
    schedule_description: str
    schedule_pupil_description: str
    room_code: str
    teacher_name: str
    is_canceled: bool = False
    is_substitution: bool = False
    is_class_absence: bool = False
    change_type: int | None = None
    change_reason: str = ""
    change_note: str = ""
    original_teacher_name: str = ""
    original_room_code: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> ScheduleExtra:
        slot = raw.get("TimeSlot") or {}
        room = raw.get("Room") or {}
        teacher = raw.get("Teacher") or raw.get("TeacherPrimary") or {}
        subj = raw.get("Subject") or {}
        sub = raw.get("Substitution") if isinstance(raw.get("Substitution"), dict) else None

        base_date = _extract_date_str(raw.get("DateAt") or raw.get("Date"))
        base_start = _normalize_hm(slot.get("Start"))
        base_end = _normalize_hm(slot.get("End"))
        base_display = str(slot.get("Display") or "")
        base_pos = int(slot.get("Position") or 0)
        base_room = str(room.get("Code") or "")
        base_teacher = str(teacher.get("DisplayName") or "")

        extra_desc = str(raw.get("ExtraDescription") or "")
        sched_desc = str(raw.get("ScheduleDescription") or "")
        pupil_desc = str(raw.get("SchedulePupilDescription") or "")
        subject_name = (
            pupil_desc
            or sched_desc
            or extra_desc
            or str(subj.get("Name") or "")
        )

        change_obj = (sub.get("Change") if sub else None) or raw.get("Change")
        change_type = (
            int(change_obj["Type"])
            if isinstance(change_obj, dict) and change_obj.get("Type") is not None
            else None
        )
        visible = bool(raw.get("Visible", True))
        is_class_absence = (change_type == 4) or bool(sub and sub.get("ClassAbsence", False))
        is_canceled = (not visible) or (change_type == 1)

        eff_date = base_date
        eff_start = base_start
        eff_end = base_end
        eff_room = base_room
        eff_teacher = base_teacher
        orig_teacher = ""
        orig_room = ""
        reason = ""
        note = ""
        is_sub = False

        if sub:
            sub_date = _extract_date_str(sub.get("DateAt") or sub.get("LessonDateAt"))
            if sub_date:
                eff_date = sub_date
            sub_slot = sub.get("TimeSlot") or {}
            sub_start = _normalize_hm(sub.get("TimeStart") or sub_slot.get("Start"))
            sub_end = _normalize_hm(sub.get("TimeEnd") or sub_slot.get("End"))
            if sub_start:
                eff_start = sub_start
            if sub_end:
                eff_end = sub_end
            sub_room_obj = sub.get("Room") or {}
            sub_room = str(sub_room_obj.get("Code") or "")
            if sub_room and sub_room != base_room:
                orig_room = base_room
                eff_room = sub_room
            elif sub.get("NoRoom"):
                orig_room = base_room
                eff_room = ""
            sub_teacher_obj = sub.get("Teacher") or sub.get("TeacherPrimary") or {}
            sub_teacher = str(sub_teacher_obj.get("DisplayName") or "")
            if sub_teacher and sub_teacher != base_teacher:
                orig_teacher = base_teacher
                eff_teacher = sub_teacher
            reason = str(sub.get("Reason") or sub.get("TeacherAbsenceEffectName") or "")
            note = str(sub.get("PupilNote") or sub.get("Note") or sub.get("Description") or "")
            if change_type is None and (
                is_class_absence or orig_teacher or orig_room or sub_start or sub_date
            ):
                is_sub = True
            elif change_type in (2, 3):
                is_sub = True
            if is_canceled:
                is_sub = False

        eff_display = f"{eff_start}-{eff_end}" if eff_start and eff_end else base_display
        return cls(
            id=int(raw["Id"]),
            schedule_extra_id=int(raw.get("ScheduleExtraId") or raw["Id"]),
            date_at=eff_date,
            start_time=eff_start,
            end_time=eff_end,
            time_slot_display=eff_display,
            position=base_pos,
            subject_name=subject_name,
            extra_description=extra_desc,
            schedule_description=sched_desc,
            schedule_pupil_description=pupil_desc,
            room_code=eff_room,
            teacher_name=eff_teacher,
            is_canceled=is_canceled,
            is_substitution=is_sub,
            is_class_absence=is_class_absence,
            change_type=change_type,
            change_reason=reason,
            change_note=note,
            original_teacher_name=orig_teacher,
            original_room_code=orig_room,
            raw=raw,
        )

    def to_lesson(self) -> Lesson:
        detail_parts = [
            p
            for p in (self.extra_description, self.schedule_description)
            if p and p != self.subject_name
        ]
        event_text = " • ".join(dict.fromkeys(detail_parts))
        return Lesson(
            id=self.id,
            date_at=self.date_at,
            start_time=self.start_time,
            end_time=self.end_time,
            time_slot_display=self.time_slot_display,
            position=self.position,
            subject_name=self.subject_name,
            room_code=self.room_code,
            teacher_name=self.teacher_name,
            class_name="",
            is_substitution=self.is_substitution,
            change=self.raw.get("Substitution"),
            visible=not self.is_canceled,
            change_type=self.change_type,
            is_canceled=self.is_canceled,
            is_added=False,
            is_class_absence=self.is_class_absence,
            change_reason=self.change_reason,
            change_note=self.change_note,
            original_teacher_name=self.original_teacher_name,
            original_room_code=self.original_room_code,
            event=event_text,
            is_extra=True,
            is_all_day=not self.start_time and not self.end_time,
            event_kind="extra",
            raw=self.raw,
        )


@dataclass(slots=True)
class Vacation:
    """School holiday, break, or free day from school/vacation."""

    id: int
    name: str
    date_from: str
    date_to: str
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Vacation:
        return cls(
            id=int(raw["Id"]),
            name=str(raw.get("Name") or ""),
            date_from=_extract_date_str(raw.get("From") or raw.get("DateFrom")),
            date_to=_extract_date_str(raw.get("To") or raw.get("DateTo")),
            raw=raw,
        )

    def to_lessons(
        self,
        *,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Lesson]:
        days = _expand_date_range(
            self.date_from, self.date_to, date_from=date_from, date_to=date_to
        )
        return [
            Lesson(
                id=self.id,
                date_at=day,
                start_time="",
                end_time="",
                time_slot_display="",
                position=0,
                subject_name=self.name,
                room_code="",
                teacher_name="",
                class_name="",
                is_substitution=False,
                change=None,
                visible=True,
                event=self.name,
                is_extra=False,
                is_all_day=True,
                event_kind="vacation",
                raw=self.raw,
            )
            for day in days
        ]


@dataclass(slots=True)
class Trip:
    """School trip entry from trips/byPupil."""

    id: int
    trip_id: int
    date_from: str
    date_to: str
    description: str
    supervisor: str
    goal: str
    route: str
    transport: str
    start_time: str = ""
    end_time: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Trip:
        start_slot = raw.get("StartTimeslot") or {}
        end_slot = raw.get("EndTimeslot") or {}
        return cls(
            id=int(raw["Id"]),
            trip_id=int(raw.get("TripId") or raw["Id"]),
            date_from=_extract_date_str(raw.get("From") or raw.get("DateFrom")),
            date_to=_extract_date_str(raw.get("To") or raw.get("DateTo")),
            description=str(raw.get("Description") or ""),
            supervisor=str(raw.get("Supervisor") or ""),
            goal=str(raw.get("Goal") or ""),
            route=str(raw.get("Route") or ""),
            transport=str(raw.get("Transport") or ""),
            start_time=_normalize_hm(start_slot.get("Start")),
            end_time=_normalize_hm(end_slot.get("End")),
            raw=raw,
        )

    def to_lessons(
        self,
        *,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Lesson]:
        days = _expand_date_range(
            self.date_from, self.date_to, date_from=date_from, date_to=date_to
        )
        title = self.description or self.goal or self.route
        if not title:
            return []
        details = " • ".join(
            p for p in (self.goal, self.route, self.transport) if p and p != title
        )
        single_day_timed = (
            self.date_from[:10] == (self.date_to[:10] or self.date_from[:10])
            and bool(self.start_time)
            and bool(self.end_time)
        )
        start_t = self.start_time if single_day_timed else ""
        end_t = self.end_time if single_day_timed else ""
        return [
            Lesson(
                id=self.id,
                date_at=day,
                start_time=start_t,
                end_time=end_t,
                time_slot_display=f"{start_t}-{end_t}" if start_t and end_t else "",
                position=0,
                subject_name=title,
                room_code="",
                teacher_name=self.supervisor,
                class_name="",
                is_substitution=False,
                change=None,
                visible=True,
                event=details,
                is_extra=False,
                is_all_day=not single_day_timed,
                event_kind="trip",
                raw=self.raw,
            )
            for day in days
        ]


@dataclass(slots=True)
class UserEvent:
    """User-defined calendar event from userEvents/byPupil."""

    id: int
    pupil_id: int
    name: str
    description: str
    date_at: str
    start_time: str
    end_time: str
    display_mode: int = 0
    repeat_mode: int = 0
    end_at: str = ""
    is_owner: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def is_all_day(self) -> bool:
        if not self.start_time and not self.end_time:
            return True
        if self.start_time == "00:00" and self.end_time in ("", "00:00", "23:59"):
            return True
        return False

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> UserEvent:
        return cls(
            id=int(raw["Id"]),
            pupil_id=int(raw.get("PupilId") or 0),
            name=str(raw.get("Name") or ""),
            description=str(raw.get("Description") or ""),
            date_at=_extract_date_str(raw.get("DateAt") or raw.get("Date")),
            start_time=_normalize_hm(raw.get("StartTime")),
            end_time=_normalize_hm(raw.get("EndTime")),
            display_mode=int(raw.get("DisplayMode") or 0),
            repeat_mode=int(raw.get("RepeatMode") or 0),
            end_at=_extract_date_str(raw.get("EndAt")),
            is_owner=bool(raw.get("IsOwner", False)),
            raw=raw,
        )

    def to_lessons(
        self,
        *,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
    ) -> list[Lesson]:
        if not self.name or not self.date_at:
            return []
        end_str = self.end_at if (self.end_at and self.repeat_mode == 0) else self.date_at
        days = _expand_date_range(
            self.date_at, end_str, date_from=date_from, date_to=date_to
        )
        all_day = self.is_all_day or len(days) > 1
        start_t = "" if all_day else self.start_time
        end_t = "" if all_day else self.end_time
        return [
            Lesson(
                id=self.id,
                date_at=day,
                start_time=start_t,
                end_time=end_t,
                time_slot_display=f"{start_t}-{end_t}" if start_t and end_t else "",
                position=0,
                subject_name=self.name,
                room_code="",
                teacher_name="",
                class_name="",
                is_substitution=False,
                change=None,
                visible=True,
                event=self.description,
                is_extra=False,
                is_all_day=all_day,
                event_kind="user_event",
                raw=self.raw,
            )
            for day in days
        ]


def merge_full_schedule(
    schedule: list[Lesson],
    changes: list[ScheduleChange | dict[str, Any]] = (),
    *,
    extra_schedule: list[ScheduleExtra] = (),
    vacations: list[Vacation] = (),
    trips: list[Trip] = (),
    user_events: list[UserEvent] = (),
    date_from: date | datetime | None = None,
    date_to: date | datetime | None = None,
) -> list[Lesson]:
    """Merge regular timetable, changes, additional classes, and all-day/custom events."""
    combined = list(merge_schedule_changes(schedule, list(changes)))
    existing_day_titles = {
        (l.date_at[:10], l.subject_name.strip().lower())
        for l in combined
        if l.date_at and l.subject_name
    }

    for extra in extra_schedule:
        lesson = extra.to_lesson()
        if lesson.date_at:
            combined.append(lesson)

    for vac in vacations:
        for lesson in vac.to_lessons(date_from=date_from, date_to=date_to):
            key = (lesson.date_at[:10], lesson.subject_name.strip().lower())
            if key not in existing_day_titles:
                existing_day_titles.add(key)
                combined.append(lesson)

    for trip in trips:
        for lesson in trip.to_lessons(date_from=date_from, date_to=date_to):
            key = (lesson.date_at[:10], lesson.subject_name.strip().lower())
            if key not in existing_day_titles:
                existing_day_titles.add(key)
                combined.append(lesson)

    for uev in user_events:
        for lesson in uev.to_lessons(date_from=date_from, date_to=date_to):
            key = (lesson.date_at[:10], lesson.subject_name.strip().lower())
            if not lesson.is_all_day or key not in existing_day_titles:
                if lesson.is_all_day:
                    existing_day_titles.add(key)
                combined.append(lesson)

    combined.sort(
        key=lambda l: (
            l.date_at[:10],
            0 if l.is_all_day else 1,
            l.start_time,
            l.position,
            l.id,
        )
    )
    return combined


@dataclass(slots=True)
class Exam:
    """Exam or quiz entry from exam/byPupil."""

    id: int
    key: str
    pupil_id: int
    exam_type: str
    content: str
    subject_name: str
    creator_name: str
    deadline_at: str
    created_at: str
    modified_at: str
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Exam:
        subj = raw.get("Subject") or {}
        creator = raw.get("Creator") or {}
        return cls(
            id=int(raw["Id"]),
            key=str(raw.get("Key") or ""),
            pupil_id=int(raw.get("PupilId", 0)),
            exam_type=str(raw.get("Type") or ""),
            content=str(raw.get("Content") or ""),
            subject_name=str(subj.get("Name") or ""),
            creator_name=str(creator.get("DisplayName") or ""),
            deadline_at=str(raw.get("DeadlineAt") or ""),
            created_at=str(raw.get("CreatedAt") or ""),
            modified_at=str(raw.get("ModifiedAt") or ""),
            raw=raw,
        )


@dataclass(slots=True)
class Homework:
    """Homework entry from homework/byPupil."""

    id: int
    key: str
    pupil_id: int
    content: str
    subject_name: str
    creator_name: str
    deadline_at: str
    created_at: str
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Homework:
        subj = raw.get("Subject") or {}
        creator = raw.get("Creator") or {}
        return cls(
            id=int(raw["Id"]),
            key=str(raw.get("Key") or ""),
            pupil_id=int(raw.get("PupilId", 0)),
            content=str(raw.get("Content") or ""),
            subject_name=str(subj.get("Name") or ""),
            creator_name=str(creator.get("DisplayName") or ""),
            deadline_at=str(raw.get("DeadlineAt") or raw.get("DateAt") or ""),
            created_at=str(raw.get("CreatedAt") or ""),
            raw=raw,
        )


@dataclass(slots=True)
class AttendanceRecord:
    """Lesson attendance record from lesson/byPupil."""

    id: int
    lesson_id: int
    day_at: str
    lesson_number: int
    subject_name: str
    topic: str
    teacher_name: str
    presence_symbol: str
    presence_name: str
    is_present: bool
    is_absent: bool
    is_late: bool
    is_justified: bool
    start_time: str
    end_time: str
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> AttendanceRecord:
        presence = raw.get("PresenceType") or {}
        subj = raw.get("Subject") or {}
        teacher = raw.get("TeacherPrimary") or {}
        slot = raw.get("TimeSlot") or {}
        return cls(
            id=int(raw["Id"]),
            lesson_id=int(raw.get("LessonId", 0)),
            day_at=str(raw.get("DayAt") or ""),
            lesson_number=int(raw.get("LessonNumber") or 0),
            subject_name=str(subj.get("Name") or ""),
            topic=str(raw.get("Topic") or ""),
            teacher_name=str(teacher.get("DisplayName") or ""),
            presence_symbol=str(presence.get("Symbol") or ""),
            presence_name=str(presence.get("Name") or ""),
            is_present=bool(presence.get("Presence", False)),
            is_absent=bool(presence.get("Absence", False)),
            is_late=bool(presence.get("Late", False)),
            is_justified=bool(presence.get("AbsenceJustified", False)),
            start_time=str(slot.get("Start") or ""),
            end_time=str(slot.get("End") or ""),
            raw=raw,
        )


@dataclass(slots=True)
class Message:
    """Message entry from messages/received/byBox."""

    id: str
    global_key: str
    thread_key: str
    subject: str
    content: str
    sender_name: str
    sent_at: str
    read_at: str | None
    is_read: bool
    status: int
    importance: int
    withdrawn: bool
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_hebe(cls, raw: dict[str, Any]) -> Message:
        sender = raw.get("Sender") or {}
        read_at = raw.get("ReadAt")
        return cls(
            id=str(raw["Id"]),
            global_key=str(raw.get("GlobalKey") or ""),
            thread_key=str(raw.get("ThreadKey") or ""),
            subject=str(raw.get("Subject") or ""),
            content=str(raw.get("Content") or ""),
            sender_name=str(sender.get("Name") or ""),
            sent_at=str(raw.get("SentAt") or ""),
            read_at=str(read_at) if read_at is not None else None,
            is_read=read_at is not None,
            status=int(raw.get("Status", 0)),
            importance=int(raw.get("Importance", 0)),
            withdrawn=bool(raw.get("Withdrawn", False)),
            raw=raw,
        )
