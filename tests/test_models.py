"""Unit tests for typed Hebe response models."""

from datetime import date

from eduvulcan import (
    AttendanceRecord,
    Exam,
    Grade,
    Homework,
    Lesson,
    Message,
    ScheduleChange,
    ScheduleExtra,
    Student,
    Trip,
    UserEvent,
    Vacation,
    merge_full_schedule,
    merge_schedule_changes,
)


def test_grade_from_hebe_descriptive_and_missing_nested():
    grade = Grade.from_hebe(
        {
            "Id": 10,
            "Key": "k-1",
            "PupilId": 42,
            "Content": "celujący",
            "ContentRaw": "6",
            "Comment": "Świetnie",
            "Value": None,
            "CreatedAt": "2026-11-10 10:00:00",
            "ModifiedAt": "2026-11-10 10:05:00",
            "Creator": {"DisplayName": "Teacher One"},
            "Column": {
                "Name": "Sprawdzian",
                "Weight": 2.5,
                "Subject": {"Name": "Matematyka"},
                "Category": {"Name": "Sprawdziany"},
            },
        }
    )
    assert grade.id == 10
    assert grade.value is None
    assert grade.weight == 2.5
    assert grade.subject_name == "Matematyka"
    assert grade.category_name == "Sprawdziany"
    assert grade.creator_name == "Teacher One"

    minimal = Grade.from_hebe({"Id": 11, "Column": None, "Creator": None})
    assert minimal.id == 11
    assert minimal.weight == 0.0
    assert minimal.subject_name == ""


def test_lesson_from_hebe_flat_and_nested_date():
    lesson = Lesson.from_hebe(
        {
            "Id": 20,
            "DateAt": "2026-12-04",
            "TimeSlot": {"Start": "08:00", "End": "08:45", "Display": "08:00-08:45", "Position": 1},
            "Subject": {"Name": "Polski"},
            "Room": {"Code": "12"},
            "TeacherPrimary": {"DisplayName": "Teacher Two"},
            "Clazz": {"DisplayName": "2b"},
            "Substitution": None,
            "Change": None,
        }
    )
    assert lesson.date_at == "2026-12-04"
    assert lesson.start_time == "08:00"
    assert lesson.room_code == "12"
    assert lesson.is_substitution is False

    nested = Lesson.from_hebe(
        {
            "Id": 21,
            "Date": {"Date": "2026-12-05"},
            "Room": None,
            "TimeSlot": None,
            "Subject": None,
            "TeacherPrimary": None,
            "Clazz": None,
            "Substitution": {"Id": 99},
        }
    )
    assert nested.date_at == "2026-12-05"
    assert nested.is_substitution is True


def test_exam_and_homework_from_hebe():
    exam = Exam.from_hebe(
        {
            "Id": 30,
            "Key": "ex-1",
            "PupilId": 42,
            "Type": "Sprawdzian",
            "Content": "Ułamki",
            "DeadlineAt": "2026-12-10",
            "CreatedAt": "2026-12-01",
            "ModifiedAt": "2026-12-01",
            "Subject": {"Name": "Matematyka"},
            "Creator": {"DisplayName": "Teacher One"},
        }
    )
    assert exam.exam_type == "Sprawdzian"
    assert exam.deadline_at == "2026-12-10"
    assert exam.subject_name == "Matematyka"

    hw = Homework.from_hebe(
        {
            "Id": 40,
            "Key": "hw-1",
            "PupilId": 42,
            "Content": "Zadanie 1-5",
            "DateAt": "2026-12-08",
            "Subject": None,
            "Creator": None,
        }
    )
    assert hw.deadline_at == "2026-12-08"
    assert hw.subject_name == ""


def test_attendance_and_message_from_hebe():
    att = AttendanceRecord.from_hebe(
        {
            "Id": 50,
            "LessonId": 500,
            "DayAt": "2026-12-04",
            "LessonNumber": 2,
            "Topic": "Ułamki",
            "TimeSlot": {"Start": "08:55", "End": "09:40"},
            "Subject": {"Name": "Matematyka"},
            "TeacherPrimary": {"DisplayName": "Teacher One"},
            "PresenceType": {
                "Symbol": "●",
                "Name": "Obecność",
                "Presence": True,
                "Absence": False,
                "Late": False,
                "AbsenceJustified": False,
            },
        }
    )
    assert att.is_present is True
    assert att.is_absent is False
    assert att.presence_name == "Obecność"
    assert att.start_time == "08:55"

    unread = Message.from_hebe(
        {
            "Id": "uuid-1",
            "GlobalKey": "gk-1",
            "ThreadKey": "tk-1",
            "Subject": "Wycieczka",
            "Content": "Treść",
            "SentAt": "2026-12-04 12:00:00",
            "ReadAt": None,
            "Status": 1,
            "Importance": 0,
            "Withdrawn": False,
            "Sender": {"Name": "Sekretariat"},
        }
    )
    assert unread.id == "uuid-1"
    assert unread.is_read is False
    assert unread.read_at is None
    assert unread.sender_name == "Sekretariat"

    read_msg = Message.from_hebe({"Id": "uuid-2", "ReadAt": "2026-12-04 12:05:00", "Sender": None})
    assert read_msg.is_read is True
    assert read_msg.read_at == "2026-12-04 12:05:00"


def test_student_from_hebe_extended_metadata():
    student = Student.from_hebe(
        "https://tenant.example/example",
        {
            "TopLevelPartition": "example",
            "Partition": "example-001",
            "ClassDisplay": "2b",
            "Login": None,
            "ProfileId": "00000000-0000-4000-8000-000000000001",
            "CaretakerId": 1,
            "Unit": {
                "Id": 13,
                "Symbol": "001",
                "RestURL": "https://tenant.example/example/001/api",
                "DisplayName": "Example Primary School",
                "Address": "Example Street 1, 00-001 Example City",
            },
            "ConstituentUnit": {
                "Id": 43,
                "Short": "EX001",
                "Name": "Example School",
            },
            "Pupil": {
                "Id": 42,
                "LoginId": 2,
                "FirstName": "Example",
                "Surname": "Student",
            },
            "Periods": [
                {
                    "Id": 3,
                    "Level": 2,
                    "Number": 1,
                    "StartAt": "2026-09-01",
                    "EndAt": "2027-01-29",
                    "Current": True,
                    "Last": False,
                }
            ],
            "Journal": {
                "Id": 4,
                "StartAt": "2026-09-01",
                "EndAt": "2027-08-31",
                "PupilNumber": 8,
            },
            "EducatorsList": [
                {"GlobalKey": "g1", "Name": "Teacher One"},
                {"GlobalKey": "g2", "Name": "Teacher Two"},
            ],
            "Capabilities": ["REGULAR", "QUESTIONNAIRES"],
            "Links": {
                "QuestionnaireRoot": "https://ankiety.eduvulcan.pl",
                "ExResourcesUrl": "https://zasoby.vulcan.net.pl",
            },
            "Version": {"Major": 1, "Minor": 0, "Build": 0, "Revision": 1},
            "Descriptors": [
                {"Category": "Education", "Name": "Typ szkoły", "Params": "Szkoła podstawowa", "Scale": None},
                {"Category": "Education", "Name": "Poziom", "Params": None, "Scale": 2.0},
            ],
        },
    )
    assert student.login_id == 2
    assert student.unit_name == "Example Primary School"
    assert student.unit_address == "Example Street 1, 00-001 Example City"
    assert student.constituent_short == "EX001"
    assert student.pupil_number == 8
    assert student.school_type == "Szkoła podstawowa"
    assert student.school_level == 2
    assert student.educators == ["Teacher One", "Teacher Two"]
    assert student.api_version == "1.0.0.1"
    assert student.pupil_base_url == "https://tenant.example/example/001"
    assert (
        student.portal_url
        == "https://uczen.eduvulcan.pl/example/start?profil=00000000-0000-4000-8000-000000000001"
    )
    assert student.questionnaire_root == "https://ankiety.eduvulcan.pl"
    assert student.resources_url == "https://zasoby.vulcan.net.pl"
    assert student.has_capability("QUESTIONNAIRES") is True
    assert student.has_capability("UNKNOWN") is False
    assert student.current_period is not None
    assert student.current_period.start_at == "2026-09-01"
    assert student.current_period.end_at == "2027-01-29"


def test_schedule_change_and_merge():
    base = [
        Lesson.from_hebe(
            {
                "Id": 100,
                "DateAt": "2026-12-07",
                "TimeSlot": {"Start": "08:00", "End": "08:45", "Position": 1},
                "Subject": {"Name": "Matematyka"},
                "Room": {"Code": "12"},
                "TeacherPrimary": {"DisplayName": "Teacher One"},
                "Clazz": {"DisplayName": "2b"},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 101,
                "DateAt": "2026-12-07",
                "TimeSlot": {"Start": "08:55", "End": "09:40", "Position": 2},
                "Subject": {"Name": "Polski"},
                "Room": {"Code": "14"},
                "TeacherPrimary": {"DisplayName": "Teacher Two"},
                "Clazz": {"DisplayName": "2b"},
            }
        ),
    ]
    changes = [
        {
            "Id": 901,
            "ScheduleId": 100,
            "LessonDate": {"Date": "2026-12-07"},
            "Change": {"Id": 1, "Type": 1},
            "Reason": "Choroba nauczyciela",
            "Note": "Zwolnienie do domu",
        },
        ScheduleChange.from_hebe(
            {
                "Id": 902,
                "ScheduleId": 101,
                "LessonDate": {"Date": "2026-12-07"},
                "Change": {"Id": 2, "Type": 2},
                "Subject": {"Name": "Historia"},
                "Room": {"Code": "20"},
                "TeacherPrimary": {"DisplayName": "Teacher Three"},
                "Reason": "Zastępstwo",
            }
        ),
    ]

    merged = merge_schedule_changes(base, changes)
    assert len(merged) == 2
    assert merged[0].is_canceled is True
    assert merged[0].change_reason == "Choroba nauczyciela"
    assert merged[0].change_note == "Zwolnienie do domu"
    assert merged[1].is_canceled is False
    assert merged[1].is_substitution is True
    assert merged[1].subject_name == "Historia"
    assert merged[1].room_code == "20"
    assert merged[1].teacher_name == "Teacher Three"
    assert merged[1].original_subject_name == "Polski"
    assert merged[1].original_room_code == "14"
    assert merged[1].original_teacher_name == "Teacher Two"
    assert merged[1].change_reason == "Zastępstwo"


def test_lesson_extra_metadata():
    lesson = Lesson.from_hebe(
        {
            "Id": 200,
            "DateAt": "2026-12-08",
            "TimeSlot": {"Start": "10:00", "End": "10:45", "Position": 3},
            "Subject": {"Name": "Angielski"},
            "TeacherSecondary": {"DisplayName": "Teacher Four"},
            "Distribution": {"Name": "Grupa 1", "Shortcut": "G1"},
            "Event": "Konkurs szkolny",
        }
    )
    assert lesson.event == "Konkurs szkolny"
    assert lesson.secondary_teacher_name == "Teacher Four"
    assert lesson.group_name == "Grupa 1"


def test_merge_schedule_changes_additional_lesson_with_changedate():
    changes = [
        {
            "Id": 999,
            "ScheduleId": None,
            "ChangeDate": {"Date": "2026-12-09"},
            "TimeSlot": {"Start": "11:50", "End": "12:35", "Position": 5},
            "Subject": {"Name": "Kółko matematyczne"},
            "Room": {"Code": "15"},
            "TeacherPrimary": {"DisplayName": "Teacher One"},
            "Change": {"Id": 4, "Type": 2},
            "Reason": "Dodatkowe zajęcia",
        }
    ]
    merged = merge_schedule_changes([], changes)
    assert len(merged) == 1
    assert merged[0].is_added is True
    assert merged[0].is_canceled is False
    assert merged[0].date_at == "2026-12-09"
    assert merged[0].subject_name == "Kółko matematyczne"
    assert merged[0].change_reason == "Dodatkowe zajęcia"


def test_grade_normalization():
    cases = [
        ({"Id": 1, "Content": "[90%]", "Value": None}, 5.4, 0, 0),
        ({"Id": 2, "Content": "5-", "Value": None}, 4.75, 0, 0),
        ({"Id": 3, "Content": "5+", "Value": None}, 5.5, 0, 0),
        ({"Id": 4, "Content": "60", "Value": 60}, 3.6, 0, 0),
        ({"Id": 5, "Content": "1/3", "Value": None}, 2.0, 0, 0),
        ({"Id": 6, "Content": "++", "Value": None}, None, 2, 0),
        ({"Id": 7, "Content": "2x+", "Value": None}, None, 2, 0),
        ({"Id": 8, "Content": "--", "Value": None}, None, 0, 2),
        ({"Id": 9, "Content": "5", "Comment": "-", "Value": None}, 4.75, 0, 0),
    ]
    for raw, exp_val, exp_plus, exp_minus in cases:
        g = Grade.from_hebe(raw)
        assert g.normalized_value == exp_val
        assert g.plus_count == exp_plus
        assert g.minus_count == exp_minus


def test_class_absence_event_replaces_and_collapses_consecutive_lessons():
    raw_schedule = [
        Lesson.from_hebe(
            {
                "Id": 1001,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "08:00", "End": "08:45", "Display": "08:00-08:45", "Position": 1},
                "Subject": {"Name": "Wychowanie fizyczne"},
                "TeacherPrimary": {"DisplayName": "Teacher One"},
                "Clazz": {"DisplayName": "4a"},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 1006,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "12:55", "End": "13:40", "Display": "12:55-13:40", "Position": 6},
                "Subject": {"Name": "Język angielski"},
                "Room": {"Code": "101"},
                "TeacherPrimary": {"DisplayName": "Teacher Two"},
                "Change": {"Id": 2001, "Type": 1},
                "Clazz": {"DisplayName": "4a"},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 1002,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "08:55", "End": "09:40", "Display": "08:55-09:40", "Position": 2},
                "Subject": {"Name": "Zajęcia z wychowawcą"},
                "Room": {"Code": "102"},
                "TeacherPrimary": {"DisplayName": "Teacher Three"},
                "Change": {"Id": 2002, "Type": 4},
                "Clazz": {"DisplayName": "4a"},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 1003,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "09:50", "End": "10:35", "Display": "09:50-10:35", "Position": 3},
                "Subject": {"Name": "Plastyka"},
                "Room": {"Code": "103"},
                "TeacherPrimary": {"DisplayName": "Teacher Four"},
                "Change": {"Id": 2003, "Type": 4},
                "Clazz": {"DisplayName": "4a"},
            }
        ),
    ]
    raw_changes = [
        {"Id": 2101, "ScheduleId": 1006, "DateAt": "2026-12-10", "Change": {"Id": 2101, "Type": 1}},
        {
            "Id": 2102,
            "ScheduleId": 1002,
            "DateAt": "2026-12-10",
            "Change": {"Id": 2102, "Type": 4},
            "Reason": "Wycieczka szkolna",
            "ClassAbsence": True,
        },
        {
            "Id": 2103,
            "ScheduleId": 1003,
            "DateAt": "2026-12-10",
            "Change": {"Id": 2103, "Type": 4},
            "Reason": "Wycieczka szkolna",
            "ClassAbsence": True,
        },
    ]

    merged = merge_schedule_changes(raw_schedule, raw_changes)
    assert len(merged) == 3

    first, trip, canceled = merged
    assert first.subject_name == "Wychowanie fizyczne"
    assert not first.is_canceled and not first.is_added and not first.is_class_absence

    assert trip.subject_name == "Wycieczka szkolna"
    assert trip.start_time == "08:55"
    assert trip.end_time == "10:35"
    assert trip.time_slot_display == "08:55-10:35"
    assert trip.is_class_absence is True
    assert trip.is_substitution is True
    assert trip.is_added is False
    assert trip.is_canceled is False
    assert trip.original_subject_name == "Zajęcia z wychowawcą, Plastyka"

    assert canceled.subject_name == "Język angielski"
    assert canceled.is_canceled is True


def test_single_slot_class_absence_preserves_original_details():
    lesson = Lesson.from_hebe(
        {
            "Id": 101,
            "DateAt": "2026-12-10",
            "TimeSlot": {"Start": "08:55", "End": "09:40", "Position": 2},
            "Subject": {"Name": "Matematyka"},
            "Room": {"Code": "102"},
            "TeacherPrimary": {"DisplayName": "Teacher One"},
            "Change": {"Id": 201, "Type": 4},
        }
    )
    changes = [
        {
            "Id": 201,
            "ScheduleId": 101,
            "DateAt": "2026-12-10",
            "Change": {"Id": 201, "Type": 4},
            "Reason": "Apel szkolny",
            "ClassAbsence": True,
        }
    ]
    merged = merge_schedule_changes([lesson], changes)
    assert len(merged) == 1
    assert merged[0].subject_name == "Apel szkolny"
    assert merged[0].is_class_absence is True
    assert merged[0].is_substitution is True
    assert merged[0].original_subject_name == "Matematyka"
    assert merged[0].original_room_code == "102"
    assert merged[0].original_teacher_name == "Teacher One"


def test_class_absence_without_title_falls_back_to_canceled():
    lesson = Lesson.from_hebe(
        {
            "Id": 101,
            "DateAt": "2026-12-10",
            "TimeSlot": {"Start": "08:55", "End": "09:40", "Position": 2},
            "Subject": {"Name": "Matematyka"},
            "Change": {"Id": 201, "Type": 4},
        }
    )
    changes = [
        {
            "Id": 201,
            "ScheduleId": 101,
            "DateAt": "2026-12-10",
            "Change": {"Id": 201, "Type": 4},
            "Reason": None,
            "ClassAbsence": True,
        }
    ]
    merged = merge_schedule_changes([lesson], changes)
    assert len(merged) == 1
    assert merged[0].subject_name == "Matematyka"
    assert merged[0].is_canceled is True
    assert merged[0].is_substitution is False


def test_non_consecutive_class_absences_do_not_merge():
    lessons = [
        Lesson.from_hebe(
            {
                "Id": 101,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "08:55", "End": "09:40", "Position": 2},
                "Subject": {"Name": "Plastyka"},
                "Change": {"Id": 201, "Type": 4},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 102,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "09:50", "End": "10:35", "Position": 3},
                "Subject": {"Name": "Historia"},
            }
        ),
        Lesson.from_hebe(
            {
                "Id": 103,
                "DateAt": "2026-12-10",
                "TimeSlot": {"Start": "10:45", "End": "11:30", "Position": 4},
                "Subject": {"Name": "Przyroda"},
                "Change": {"Id": 202, "Type": 4},
            }
        ),
    ]
    changes = [
        {"Id": 201, "ScheduleId": 101, "DateAt": "2026-12-10", "Change": {"Id": 201, "Type": 4}, "Reason": "Wycieczka", "ClassAbsence": True},
        {"Id": 202, "ScheduleId": 103, "DateAt": "2026-12-10", "Change": {"Id": 202, "Type": 4}, "Reason": "Wycieczka", "ClassAbsence": True},
    ]
    merged = merge_schedule_changes(lessons, changes)
    assert len(merged) == 3
    assert merged[0].subject_name == "Wycieczka"
    assert merged[1].subject_name == "Historia"
    assert merged[2].subject_name == "Wycieczka"


def test_schedule_change_from_hebe_parses_new_fields():
    ch = ScheduleChange.from_hebe(
        {
            "Id": 2102,
            "ScheduleId": 1002,
            "DateAt": "2026-12-10",
            "ChangeDateAt": None,
            "PupilNote": "Zabrac legitymacje",
            "Reason": "Wycieczka szkolna",
            "Change": {"Id": 2102, "Type": 4},
            "ClassAbsence": True,
        }
    )
    assert ch.lesson_date == "2026-12-10"
    assert ch.change_date == ""
    assert ch.note == "Zabrac legitymacje"
    assert ch.reason == "Wycieczka szkolna"
    assert ch.class_absence is True
    assert ch.change_type == 4


def test_schedule_extra_and_all_day_events_merge_full_schedule():
    regular = [
        Lesson.from_hebe(
            {
                "Id": 100,
                "DateAt": "2026-12-22",
                "TimeSlot": {"Start": "08:00", "End": "08:45", "Display": "08:00-08:45", "Position": 1},
                "Subject": {"Name": "Matematyka"},
                "Room": {"Code": "12"},
                "TeacherPrimary": {"DisplayName": "Teacher One"},
            }
        )
    ]
    extra = [
        ScheduleExtra.from_hebe(
            {
                "Id": 200,
                "ScheduleExtraId": 200,
                "DateAt": "2026-12-22",
                "ExtraDescription": "Kółko szachowe",
                "ScheduleDescription": "Zajęcia dodatkowe",
                "SchedulePupilDescription": "Kółko szachowe",
                "Teacher": {"DisplayName": "Teacher Two"},
                "TimeSlot": {"Start": "14:40", "End": "15:25", "Display": "14:40-15:25", "Position": 8},
                "Room": {"Code": "105"},
                "Substitution": None,
            }
        )
    ]
    vacations = [
        Vacation.from_hebe(
            {
                "Id": 300,
                "Name": "Zimowa przerwa świąteczna",
                "From": "2026-12-23",
                "To": "2026-12-31",
            }
        )
    ]
    trips = [
        Trip.from_hebe(
            {
                "Id": 400,
                "TripId": 400,
                "From": "2026-12-22",
                "To": "2026-12-22",
                "Description": "Wyjście do muzeum",
                "Supervisor": "Teacher Three",
                "Goal": "Wystawa",
                "Route": "Muzeum",
                "Transport": "Autobus",
                "StartTimeslot": None,
                "EndTimeslot": None,
            }
        )
    ]
    user_events = [
        UserEvent.from_hebe(
            {
                "Id": 500,
                "PupilId": 42,
                "Name": "Dzień bez plecaka",
                "Description": "Samorząd uczniowski",
                "DateAt": "2026-12-22",
                "StartTime": "00:00:00",
                "EndTime": "00:00:00",
                "DisplayMode": 0,
                "RepeatMode": 0,
                "EndAt": None,
                "IsOwner": True,
            }
        )
    ]

    merged = merge_full_schedule(
        regular,
        [],
        extra_schedule=extra,
        vacations=vacations,
        trips=trips,
        user_events=user_events,
        date_from=date(2026, 12, 22),
        date_to=date(2026, 12, 24),
    )

    # Dec 22: 2 all-day (trip + user event), 1 regular, 1 extra
    # Dec 23 & Dec 24: 1 vacation each (clamped from Dec 31 to Dec 24)
    assert len(merged) == 6
    dec22 = [item for item in merged if item.date_at == "2026-12-22"]
    assert len(dec22) == 4
    assert dec22[0].is_all_day is True
    assert dec22[1].is_all_day is True
    assert {dec22[0].event_kind, dec22[1].event_kind} == {"trip", "user_event"}
    assert dec22[2].subject_name == "Matematyka"
    assert dec22[2].is_extra is False
    assert dec22[3].subject_name == "Kółko szachowe"
    assert dec22[3].is_extra is True
    assert dec22[3].event_kind == "extra"
    assert dec22[3].room_code == "105"

    vac_days = [item for item in merged if item.event_kind == "vacation"]
    assert [v.date_at for v in vac_days] == ["2026-12-23", "2026-12-24"]
    assert all(v.is_all_day and v.subject_name == "Zimowa przerwa świąteczna" for v in vac_days)
