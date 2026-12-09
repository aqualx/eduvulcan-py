"""Minimal CLI for bootstrapping and smoke-testing eduVULCAN sessions."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import date, timedelta
from pathlib import Path

from eduvulcan.auth.browser import capture_ap_via_browser
from eduvulcan.client import EduVulcanClient
from eduvulcan.exceptions import EndpointNotSupportedError, VulcanApiError
from eduvulcan.storage import JsonFileStorage, write_sensitive_text


async def _run_bootstrap(ap_file: Path, session_file: Path) -> None:
    ap_raw = ap_file.read_text(encoding="utf-8")
    async with EduVulcanClient(storage=JsonFileStorage(session_file)) as client:
        students = await client.bootstrap(ap_raw)
        print(f"Bootstrapped {len(students)} student(s):")
        for s in students:
            print(f"  - [{s.pupil_id}] {s.first_name} {s.last_name} ({s.class_name}, {s.unit_name})")


async def _run_browser_bootstrap(
    session_file: Path, save_ap: Path | None, timeout: float
) -> None:
    print("Opening browser at https://eduvulcan.pl — please log in normally...")
    ap_raw = await capture_ap_via_browser(timeout_seconds=timeout)
    if save_ap is not None:
        write_sensitive_text(save_ap, ap_raw)
        print(f"Saved /api/ap payload to {save_ap}")

    async with EduVulcanClient(storage=JsonFileStorage(session_file)) as client:
        students = await client.bootstrap(ap_raw)
        print(f"Bootstrapped {len(students)} student(s):")
        for s in students:
            print(f"  - [{s.pupil_id}] {s.first_name} {s.last_name} ({s.class_name}, {s.unit_name})")


async def _run_students(session_file: Path) -> None:
    async with EduVulcanClient(storage=JsonFileStorage(session_file)) as client:
        students = await client.get_students()
        for s in students:
            print(f"[{s.pupil_id}] {s.first_name} {s.last_name} - {s.class_name}")


def _summarize_schema(obj: object, depth: int = 0) -> object:
    if hasattr(obj, "raw"):
        obj = obj.raw
    if depth > 3:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: _summarize_schema(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, list):
        if not obj:
            return []
        return [_summarize_schema(obj[0], depth + 1)]
    return type(obj).__name__


async def _run_smoke(
    session_file: Path,
    ap_file: Path | None,
    use_browser: bool,
    pupil_id: int | None,
    show_schema: bool = False,
) -> None:
    storage = JsonFileStorage(session_file)
    async with EduVulcanClient(storage=storage) as client:
        if use_browser:
            print("Opening browser at https://eduvulcan.pl — please log in normally...")
            ap_raw = await capture_ap_via_browser()
            students = await client.bootstrap(ap_raw)
        elif ap_file is not None:
            print(f"Bootstrapping from {ap_file}...")
            students = await client.bootstrap(ap_file.read_text(encoding="utf-8"))
        else:
            await client.ensure_valid_tokens()
            students = await client.get_students()

        if not students:
            print("No students found on this account.")
            return

        student = await client.resolve_student(pupil_id)
        print(
            f"Testing pupil [{student.pupil_id}] {student.first_name} {student.last_name} "
            f"({student.class_name}, {student.unit_name}) @ {student.rest_url}"
        )

        today = date.today()
        week_ahead = today + timedelta(days=7)
        week_ago = today - timedelta(days=7)

        checks = [
            ("grades", lambda: client.get_grades(student.pupil_id)),
            ("grades_summary", lambda: client.get_grades_summary(student.pupil_id)),
            ("grades_average", lambda: client.get_grades_average(student.pupil_id)),
            ("schedule", lambda: client.get_schedule(student.pupil_id, today, week_ahead)),
            ("schedule_changes", lambda: client.get_schedule_changes(student.pupil_id, today, week_ahead)),
            ("homework", lambda: client.get_homework(student.pupil_id, today, week_ahead)),
            ("exams", lambda: client.get_exams(student.pupil_id, today, week_ahead)),
            ("attendance", lambda: client.get_attendance(student.pupil_id, week_ago, today)),
            ("messages", lambda: client.get_messages(student.pupil_id)),
            ("lucky_number", lambda: client.get_lucky_number(student.pupil_id, today)),
            ("addressbook", lambda: client.get_addressbook(student.pupil_id)),
        ]

        for name, call in checks:
            try:
                result = await call()
                if isinstance(result, list):
                    print(f"  [OK] {name}: {len(result)} item(s)")
                    if show_schema and result:
                        print(f"       schema: {json.dumps(_summarize_schema(result[0]), ensure_ascii=False)}")
                else:
                    print(f"  [OK] {name}: {type(result).__name__}")
                    if show_schema and result is not None:
                        print(f"       schema: {json.dumps(_summarize_schema(result), ensure_ascii=False)}")
            except EndpointNotSupportedError:
                print(f"  [404] {name}: not supported on this tenant backend")
            except VulcanApiError as err:
                print(f"  [API ERROR] {name}: {err}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="eduvulcan", description="eduVULCAN Python API CLI")
    parser.add_argument(
        "--session",
        type=Path,
        default=Path("debug_output/session.json"),
        help="Path to session JSON file (default: debug_output/session.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    boot = sub.add_parser("bootstrap", help="Register device from saved /api/ap HTML or JSON")
    boot.add_argument("ap_file", type=Path, help="Path to saved /api/ap content")

    b_boot = sub.add_parser(
        "browser-bootstrap",
        help="Open a visible browser for login and automatically capture /api/ap",
    )
    b_boot.add_argument(
        "--save-ap",
        type=Path,
        default=None,
        help="Optional path to also save the captured /api/ap payload",
    )
    b_boot.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="Login timeout in seconds (default: 300)",
    )

    sub.add_parser("students", help="List registered students")

    smoke = sub.add_parser("smoke", help="Run live read checks against all endpoints")
    smoke.add_argument("--ap-file", type=Path, default=None, help="Optional /api/ap file to bootstrap first")
    smoke.add_argument(
        "--browser",
        action="store_true",
        help="Open visible browser to capture /api/ap and bootstrap before running smoke checks",
    )
    smoke.add_argument("--pupil-id", type=int, default=None, help="Optional pupilId (defaults to first)")
    smoke.add_argument(
        "--schema",
        action="store_true",
        help="Print JSON field-type schema of the first item from each endpoint (no values)",
    )

    args = parser.parse_args()
    if args.command == "bootstrap":
        asyncio.run(_run_bootstrap(args.ap_file, args.session))
    elif args.command == "browser-bootstrap":
        asyncio.run(_run_browser_bootstrap(args.session, args.save_ap, args.timeout))
    elif args.command == "students":
        asyncio.run(_run_students(args.session))
    elif args.command == "smoke":
        asyncio.run(_run_smoke(args.session, args.ap_file, args.browser, args.pupil_id, args.schema))


if __name__ == "__main__":
    main()
