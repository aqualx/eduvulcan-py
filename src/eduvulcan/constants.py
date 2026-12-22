"""Protocol constants and endpoint definitions for eduVULCAN mobile API."""

APP_NAME = "DzienniczekPlus 3.0"
APP_VERSION = "25.02.14 (G)"
USER_AGENT = "Dart/3.3 (dart:io)"
OPERATING_SYSTEM = "Android"
DEVICE_MODEL = "eduvulcan-py (Python)"
VERSION_CODE = "621"
VAPI = "1"

HEBE_BASE_URL = "https://lekcjaplus.vulcan.net.pl"
AP_URL = "https://eduvulcan.pl/api/ap"
ROUTING_RULES_URL = "https://komponenty.vulcan.net.pl/UonetPlusMobile/RoutingRules.txt"

TENANT_HOST_OVERRIDES: dict[str, str] = {
    "lublin": "https://uonetplus-komunikacja.edu.lublin.eu",
}

ENDPOINTS = {
    "REGISTER_JWT": "api/mobile/register/jwt",
    "REGISTER_HEBE": "api/mobile/register/hebe",
    "GRADE": "api/mobile/grade/byPupil",
    "GRADE_SUMMARY": "api/mobile/grade/summary/byPupil",
    "GRADE_AVERAGE": "api/mobile/grade/average/byPupil",
    "EXAM": "api/mobile/exam/byPupil",
    "HOMEWORK": "api/mobile/homework/byPupil",
    "SCHEDULE": "api/mobile/schedule/byPupil",
    "SCHEDULE_CHANGES": "api/mobile/schedule/changes/byPupil",
    "SCHEDULE_EXTRA": "api/mobile/schedule/extra/withchanges/byPupil",
    "VACATION": "api/mobile/school/vacation",
    "TRIPS": "api/mobile/trips/byPupil",
    "USER_EVENTS": "api/mobile/userEvents/byPupil",
    "ATTENDANCE": "api/mobile/lesson/byPupil",
    "LUCKY_NUMBER": "api/mobile/school/lucky",
    "MESSAGES_RECEIVED": "api/mobile/messages/received/byBox",
    "MESSAGEBOX": "api/mobile/messagebox/byPerson",
    "ADDRESSBOOK": "api/mobile/addressbook/byPerson",
    "INTERNAL_TIME": "api/mobile/internal/time",
}
