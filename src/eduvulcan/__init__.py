"""Async Python API client for eduVULCAN."""

from eduvulcan.client import EduVulcanClient
from eduvulcan.exceptions import (
    EduVulcanError,
    EndpointNotSupportedError,
    InvalidResponseError,
    ReauthRequiredError,
    SessionNotBootstrappedError,
    VulcanApiError,
)
from eduvulcan.models import (
    ApContent,
    AttendanceRecord,
    Exam,
    Grade,
    Homework,
    Lesson,
    Message,
    MessageFolder,
    Period,
    ScheduleChange,
    SessionData,
    Student,
    merge_schedule_changes,
)
from eduvulcan.poller import EduVulcanEvent, EduVulcanPoller, EventType, PollIntervals
from eduvulcan.storage import (
    CallbackStorage,
    JsonFileStorage,
    MemoryStorage,
    SessionStorage,
)

__all__ = [
    "ApContent",
    "AttendanceRecord",
    "CallbackStorage",
    "EduVulcanClient",
    "EduVulcanError",
    "EduVulcanEvent",
    "EduVulcanPoller",
    "EndpointNotSupportedError",
    "EventType",
    "Exam",
    "Grade",
    "Homework",
    "InvalidResponseError",
    "JsonFileStorage",
    "Lesson",
    "MemoryStorage",
    "Message",
    "MessageFolder",
    "Period",
    "PollIntervals",
    "ReauthRequiredError",
    "ScheduleChange",
    "SessionData",
    "SessionNotBootstrappedError",
    "SessionStorage",
    "Student",
    "VulcanApiError",
    "merge_schedule_changes",
]
