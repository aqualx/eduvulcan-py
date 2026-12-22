# eduvulcan-api (Python)

> **Language / Język:** English | [Polski](#wersja-polska)

Async Python client for the **eduVULCAN** mobile Hebe API, designed to power native Home Assistant integrations and standalone async scripts.

> **Disclaimer:** Unofficial client, not affiliated with or endorsed by VULCAN sp. z o.o. Use only to read your own student/parent data in accordance with eduVULCAN terms. Never commit credential or debug files. Store sensitive files under `debug_output/`; they contain private keys and session tokens.

## Installation

```bash
cd eduvulcan-py
python -m pip install -e .
```

Optional extras:
- **Browser capture** (semi-automated `/api/ap` extraction via Playwright):
  ```bash
  python -m pip install -e ".[browser]"
  python -m playwright install chromium
  ```
- **Development / tests**:
  ```bash
  python -m pip install -e ".[dev]"
  ```

---

## How to Get Tokens (One-Time Device Registration)

eduVULCAN does not provide a public OAuth/password API. Like the official mobile app, `eduvulcan-py` generates a local RSA-2048 keypair + X.509 certificate and registers it as a trusted device using a short-lived payload from `https://eduvulcan.pl/api/ap`.

Once registered (`bootstrap()`), the device keypair works long-term and `EduVulcanClient` **automatically refreshes expired JWTs** via `Bearer AccessToken`—you only need `/api/ap` once (unless the session is revoked).

### Option A: Manual Browser Copy (No Extra Dependencies)
1. Log in to `https://eduvulcan.pl` in your browser (including any 2FA/passkey).
2. In the same logged-in browser, open `https://eduvulcan.pl/api/ap` (the page looks blank because the payload is in a hidden `<input>`). Press `Ctrl+U` (**View Page Source**), copy everything (`Ctrl+A`, `Ctrl+C`), and save it to `debug_output/ap.txt`.
3. Register immediately (the `/api/ap` token expires after a few minutes):
   ```bash
   python -m eduvulcan.cli bootstrap debug_output/ap.txt
   ```

### Option B: Semi-Automated Browser Capture (Playwright)
Opens a visible Chromium window so you can log in normally (including 2FA/passkeys), then automatically captures `/api/ap` and registers the device:

```bash
python -m eduvulcan.cli browser-bootstrap --save-ap debug_output/ap.txt
```

Or in Python:
```python
from eduvulcan.auth.browser import capture_ap_via_browser

ap_raw = await capture_ap_via_browser()
students = await client.bootstrap(ap_raw)
```

---

## Supported APIs (`EduVulcanClient`)

All methods are `async` and accept an optional `pupil_id: int | None = None` (defaults to the first student on the account).

| Method | Underlying Endpoint | Notes |
| :--- | :--- | :--- |
| `bootstrap(ap_raw)` | `register/jwt`, `register/hebe` | One-time device registration from `/api/ap` HTML/JSON/dict |
| `ensure_valid_tokens()` | `https://eduvulcan.pl/api/ap` | Automatically checks JWT `exp` and refreshes if needed |
| `get_students(refresh=False)` | `register/hebe?mode=2` | Lists registered `Student` objects |
| `get_grades(pupil_id, period_id=None)` | `grade/byPupil` | Current period grades |
| `get_grades_summary(pupil_id, period_id=None)` | `grade/summary/byPupil` | Official predicted/final term grades per subject |
| `get_grades_average(pupil_id, period_id=None)` | `grade/average/byPupil` | Official calculated subject averages |
| `get_schedule(pupil_id, date_from=None, date_to=None)` | `schedule/byPupil` | Timetable (defaults to today); use `merge_schedule_changes()` or `merge_full_schedule()` to merge changes, extra classes, and events |
| `get_schedule_changes(pupil_id, date_from=None, date_to=None)` | `schedule/changes/byPupil` | Substitutions, cancellations, and timetable changes (`ScheduleChange`) |
| `get_schedule_extra(pupil_id, date_from=None, date_to=None)` | `schedule/extra/withchanges/byPupil` | Additional / extracurricular classes (`ScheduleExtra`) with substitution handling |
| `get_vacations(pupil_id, date_from=None, date_to=None)` | `school/vacation` | School holidays, breaks, and free days (`Vacation`) |
| `get_trips(pupil_id, date_from=None, date_to=None)` | `trips/byPupil` | School trips (`Trip`) |
| `get_user_events(pupil_id)` | `userEvents/byPupil` | User-created calendar events (`UserEvent`) |
| `get_homework(pupil_id, date_from=None, date_to=None)` | `homework/byPupil` | Homework assignments |
| `get_exams(pupil_id, date_from=None, date_to=None)` | `exam/byPupil` | Exams and quizzes |
| `get_attendance(pupil_id, date_from=None, date_to=None)` | `lesson/byPupil` | Attendance records and lesson topics |
| `get_messages(pupil_id, folder=MessageFolder.RECEIVED)` | `messages/received/byBox` | `RECEIVED (1)`, `SENT (2)`, `DELETED (3)` |
| `get_lucky_number(pupil_id, day=None)` | `school/lucky` | Raises `EndpointNotSupportedError` on HTTP 404 (e.g. Lublin) |
| `get_addressbook(pupil_id)` | `addressbook/byPerson` | Raises `EndpointNotSupportedError` on HTTP 404 (e.g. Lublin) |
| `get_messageboxes(pupil_id)` | `messagebox/byPerson` | Lists message boxes for the account |
| `get_internal_time(pupil_id)` | `internal/time` | Server time synchronization |

---

## How to Use

### 1. Basic Async Client

```python
import asyncio
from datetime import date, timedelta
from eduvulcan import EduVulcanClient, JsonFileStorage

async def main() -> None:
    storage = JsonFileStorage("debug_output/session.json")
    async with EduVulcanClient(storage=storage) as client:
        # First run only:
        # await client.bootstrap(ap_html_or_json)

        students = await client.get_students()
        pupil_id = students[0].pupil_id

        grades = await client.get_grades(pupil_id)
        schedule = await client.get_schedule(
            pupil_id,
            date_from=date.today(),
            date_to=date.today() + timedelta(days=7),
        )
        print(f"Grades: {len(grades)}, Lessons: {len(schedule)}")

asyncio.run(main())
```

### 2. Polling & Event Subscriptions (`EduVulcanPoller`)

```python
import asyncio
from eduvulcan import EduVulcanClient, EduVulcanPoller, EventType, JsonFileStorage, PollIntervals

async def main() -> None:
    storage = JsonFileStorage("debug_output/session.json")
    async with EduVulcanClient(storage=storage) as client:
        poller = EduVulcanPoller(
            client,
            intervals=PollIntervals(grades=900, schedule=900, messages=600),
        )

        poller.subscribe(EventType.GRADE_ADDED, lambda e: print("New grade:", e.data))
        poller.subscribe(EventType.SCHEDULE_CHANGED, lambda e: print("Schedule change:", e.data))
        poller.subscribe(EventType.AUTH_REAUTH_REQUIRED, lambda e: print("Reauth needed:", e.data))

        poller.start()
        await asyncio.sleep(3600)
        await poller.stop()

asyncio.run(main())
```

Available `EventType` values:
`GRADE_ADDED`, `GRADE_UPDATED`, `SCHEDULE_CHANGED`, `HOMEWORK_ADDED`, `EXAM_ADDED`, `ATTENDANCE_UPDATED`, `MESSAGE_RECEIVED`, `LUCKY_NUMBER_UPDATED`, `AUTH_REAUTH_REQUIRED`.

### 3. Home Assistant Integration Pattern

Use `CallbackStorage` + Home Assistant's shared `aiohttp.ClientSession` (`async_get_clientsession(hass)`), and catch `ReauthRequiredError` to trigger `ConfigEntryAuthFailed`:

```python
from eduvulcan import CallbackStorage, EduVulcanClient, ReauthRequiredError

storage = CallbackStorage(
    loader=lambda: store.async_load(),
    saver=lambda data: store.async_save(data),
)
client = EduVulcanClient(
    storage=storage,
    http_session=async_get_clientsession(hass),
)
```

### 4. CLI Commands

```bash
# Register device from saved /api/ap file
python -m eduvulcan.cli bootstrap debug_output/ap.txt

# Register device via visible Chromium login
python -m eduvulcan.cli browser-bootstrap --save-ap debug_output/ap.txt

# List registered students
python -m eduvulcan.cli students

# Run live read smoke test against all endpoints
python -m eduvulcan.cli smoke
python -m eduvulcan.cli smoke --browser
```

---

## Testing

Run test commands from the repository root (the directory containing `pyproject.toml`).

### Linux / macOS (`bash`)

```bash
# Unit tests (mocked HTTP, no account needed)
python -m pytest --ignore=tests/test_live_integration.py -v

# Live integration test against a real account
EDUVULCAN_AP_FILE="$PWD/debug_output/ap.txt" EDUVULCAN_SESSION_FILE="$PWD/debug_output/session.json" python -m pytest tests/test_live_integration.py -v
```

### Windows PowerShell (`pwsh`)

```powershell
# Unit tests (mocked HTTP, no account needed)
python -m pytest --ignore=tests/test_live_integration.py -v

# Live integration test against a real account
$env:EDUVULCAN_AP_FILE = ".\debug_output\ap.txt"
$env:EDUVULCAN_SESSION_FILE = ".\debug_output\session.json"
python -m pytest tests/test_live_integration.py -v
```

Live integration tests write one credential-protected JSON file per student:

- Default directory: `debug_output/`
- Session file: `debug_output/session.json`
- Default filename pattern: `sessions_<account-username>_<pupil-id>.json`
- Optional override: set `EDUVULCAN_DEBUG_DIR` to an absolute or relative directory before running the live test.

These files contain personal school data and are intentionally excluded from Git. Keep
them outside shared folders and delete them when debugging is complete.

---

## Acknowledgements

This project was inspired by:
- **[09kz/eduvulcan-api](https://github.com/09kz/eduvulcan-api)** — TypeScript REST API for eduVULCAN
- **[kapi2289/vulcan-api](https://github.com/kapi2289/vulcan-api)** — Unofficial Python API for UONET+

---

## Other Projects

- **[Brainstorm.place](https://brainstorm.place)** — A cognitive assessment and brain-training platform where users practice timed IQ, aptitude, and employer-style tests (such as PwC, Deloitte, and Goldman Sachs tracks), play logic and memory puzzles, and track their performance analytics.

---

# Wersja polska

Asynchroniczny klient Python dla mobilnego API **eduVULCAN** (Hebe), zaprojektowany do zasilania natywnych integracji Home Assistant oraz samodzielnych skryptów asynchronicznych.

> **Zastrzeżenie:** Nieoficjalny klient, niepowiązany ani niewspierany przez VULCAN sp. z o.o. Używaj wyłącznie do odczytu własnych danych ucznia/rodzica zgodnie z regulaminem eduVULCAN. Nigdy nie dodawaj plików z danymi uwierzytelniającymi ani plików debugowania do repozytorium Git. Przechowuj poufne pliki w katalogu `debug_output/` — zawierają one klucze prywatne i tokeny sesji.

## Instalacja

```bash
cd eduvulcan-py
python -m pip install -e .
```

Opcjonalne dodatki:
- **Przechwytywanie przez przeglądarkę** (półautomatyczne pobranie `/api/ap` przez Playwright):
  ```bash
  python -m pip install -e ".[browser]"
  python -m playwright install chromium
  ```
- **Środowisko deweloperskie / testy**:
  ```bash
  python -m pip install -e ".[dev]"
  ```

## Jak uzyskać tokeny (jednorazowa rejestracja urządzenia)

eduVULCAN nie udostępnia publicznego API OAuth ani logowania hasłem. Podobnie jak oficjalna aplikacja mobilna, `eduvulcan-py` generuje lokalną parę kluczy RSA-2048 + certyfikat X.509 i rejestruje ją jako zaufane urządzenie za pomocą krótkotrwałej zawartości ze strony `https://eduvulcan.pl/api/ap`.

Po jednorazowej rejestracji (`bootstrap()`) klucz urządzenia działa długoterminowo, a `EduVulcanClient` **automatycznie odświeża wygasłe tokeny JWT** przy użyciu `Bearer AccessToken` — `/api/ap` jest potrzebne tylko raz (chyba że sesja zostanie unieważniona).

### Opcja A: Ręczne skopiowanie w przeglądarce (bez dodatkowych zależności)
1. Zaloguj się na `https://eduvulcan.pl` w przeglądarce (wraz z ewentualnym 2FA/passkey).
2. W tej samej zalogowanej przeglądarce otwórz `https://eduvulcan.pl/api/ap` (strona wygląda na pustą, ponieważ dane znajdują się w ukrytym polu `<input>`). Naciśnij `Ctrl+U` (**Pokaż źródło strony**), skopiuj wszystko (`Ctrl+A`, `Ctrl+C`) i zapisz do `debug_output/ap.txt`.
3. Zarejestruj urządzenie od razu (token `/api/ap` wygasa po kilku minutach):
   ```bash
   python -m eduvulcan.cli bootstrap debug_output/ap.txt
   ```

### Opcja B: Półautomatyczne przechwytywanie w przeglądarce (Playwright)
Otwiera widoczne okno Chromium, w którym logujesz się normalnie (w tym 2FA/passkey), a następnie automatycznie przechwytuje `/api/ap` i rejestruje urządzenie:

```bash
python -m eduvulcan.cli browser-bootstrap --save-ap debug_output/ap.txt
```

## Obsługiwane API (`EduVulcanClient`)

Wszystkie metody są asynchroniczne (`async`) i przyjmują opcjonalny parametr `pupil_id: int | None = None` (domyślnie pierwszy uczeń na koncie).

| Metoda | Endpoint API | Opis |
| :--- | :--- | :--- |
| `bootstrap(ap_raw)` | `register/jwt`, `register/hebe` | Jednorazowa rejestracja urządzenia z HTML/JSON/dict `/api/ap` |
| `ensure_valid_tokens()` | `https://eduvulcan.pl/api/ap` | Automatycznie sprawdza ważność JWT i odświeża tokeny |
| `get_students(refresh=False)` | `register/hebe?mode=2` | Lista zarejestrowanych obiektów `Student` |
| `get_grades(pupil_id, period_id=None)` | `grade/byPupil` | Oceny z bieżącego okresu |
| `get_grades_summary(pupil_id, period_id=None)` | `grade/summary/byPupil` | Oficjalne oceny przewidywane i końcowe |
| `get_grades_average(pupil_id, period_id=None)` | `grade/average/byPupil` | Oficjalne średnie z przedmiotów |
| `get_schedule(pupil_id, date_from=None, date_to=None)` | `schedule/byPupil` | Plan lekcji; użyj `merge_schedule_changes()` lub `merge_full_schedule()` do połączenia zmian, zajęć dodatkowych i wydarzeń |
| `get_schedule_changes(pupil_id, date_from=None, date_to=None)` | `schedule/changes/byPupil` | Zastępstwa, odwołania i zmiany w planie (`ScheduleChange`) |
| `get_schedule_extra(pupil_id, date_from=None, date_to=None)` | `schedule/extra/withchanges/byPupil` | Zajęcia dodatkowe (`ScheduleExtra`) wraz z obsługą zastępstw |
| `get_vacations(pupil_id, date_from=None, date_to=None)` | `school/vacation` | Dni wolne, święta i ferie (`Vacation`) |
| `get_trips(pupil_id, date_from=None, date_to=None)` | `trips/byPupil` | Wycieczki szkolne (`Trip`) |
| `get_user_events(pupil_id)` | `userEvents/byPupil` | Własne wydarzenia kalendarzowe (`UserEvent`) |
| `get_homework(pupil_id, date_from=None, date_to=None)` | `homework/byPupil` | Zadania domowe |
| `get_exams(pupil_id, date_from=None, date_to=None)` | `exam/byPupil` | Sprawdziany i kartkówki |
| `get_attendance(pupil_id, date_from=None, date_to=None)` | `lesson/byPupil` | Frekwencja i tematy lekcji |
| `get_messages(pupil_id, folder=MessageFolder.RECEIVED)` | `messages/received/byBox` | Wiadomości: `RECEIVED (1)`, `SENT (2)`, `DELETED (3)` |
| `get_lucky_number(pupil_id, day=None)` | `school/lucky` | Zgłasza `EndpointNotSupportedError` przy HTTP 404 (np. Lublin) |
| `get_addressbook(pupil_id)` | `addressbook/byPerson` | Zgłasza `EndpointNotSupportedError` przy HTTP 404 (np. Lublin) |
| `get_messageboxes(pupil_id)` | `messagebox/byPerson` | Lista skrzynek wiadomości |
| `get_internal_time(pupil_id)` | `internal/time` | Synchronizacja czasu serwera |

## Testowanie

```bash
# Testy jednostkowe (bez konta)
python -m pytest --ignore=tests/test_live_integration.py -v

# Test integracyjny na żywym koncie (Linux/macOS)
EDUVULCAN_SESSION_FILE="$PWD/debug_output/session.json" python -m pytest tests/test_live_integration.py -v
```

```powershell
# Test integracyjny na żywym koncie (Windows PowerShell)
$env:EDUVULCAN_SESSION_FILE = ".\debug_output\session.json"
python -m pytest tests/test_live_integration.py -v
```

Pliki wyjściowe w `debug_output/` zawierają dane osobowe i są wykluczone z Gita — usuń je po zakończeniu debugowania.

## Podziękowania i inne projekty

- Inspiracje: **[09kz/eduvulcan-api](https://github.com/09kz/eduvulcan-api)** oraz **[kapi2289/vulcan-api](https://github.com/kapi2289/vulcan-api)**.
- **[Brainstorm.place](https://brainstorm.place)** — platforma do treningu poznawczego i przygotowania do testów logicznych, IQ oraz rekrutacyjnych (np. PwC, Deloitte, Goldman Sachs) z analizą postępów.
