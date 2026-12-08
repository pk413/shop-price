#!/usr/bin/env python3
"""Create a GitHub issue in pk413/shop-price and add it to Project #2 with Status."""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_REPO = "pk413/shop-price"
DEFAULT_OWNER = "pk413"
DEFAULT_PROJECT = 2
VALID_STATUSES = ("Backlog", "Ready")


class GhCliError(RuntimeError):
    """Raised when a GitHub CLI command or Project lookup fails."""


def normalize_status(value: str) -> str:
    """Validate and canonicalize Status column name (Backlog or Ready)."""
    cleaned = value.strip().lower()
    for allowed in VALID_STATUSES:
        if cleaned == allowed.lower():
            return allowed
    raise argparse.ArgumentTypeError(
        f"Invalid status '{value}'. Allowed values: {', '.join(VALID_STATUSES)}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="create_gh_issue.py",
        description=(
            "Create a GitHub issue in pk413/shop-price, attach it to GitHub "
            "Project #2, and set its Status column (Backlog or Ready)."
        ),
    )
    parser.add_argument(
        "--title",
        required=True,
        help="Issue title (e.g. '[FR-03] Enforce math.ceil sub-unit splits').",
    )

    body_group = parser.add_mutually_exclusive_group(required=True)
    body_group.add_argument(
        "--body",
        help="Inline Markdown issue body.",
    )
    body_group.add_argument(
        "--body-file",
        help="Path to a Markdown file containing the issue body (or '-' for stdin).",
    )

    parser.add_argument(
        "--label",
        action="append",
        default=[],
        dest="labels",
        help="Label name to apply to the issue (repeatable).",
    )
    parser.add_argument(
        "--assignee",
        action="append",
        default=[],
        dest="assignees",
        help="GitHub username or '@me' to assign (repeatable).",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"Target repository in OWNER/REPO format (default: {DEFAULT_REPO}).",
    )
    parser.add_argument(
        "--project",
        type=int,
        default=DEFAULT_PROJECT,
        help=f"GitHub Project number (default: {DEFAULT_PROJECT}).",
    )
    parser.add_argument(
        "--owner",
        default=DEFAULT_OWNER,
        help=f"GitHub Project owner (default: {DEFAULT_OWNER}).",
    )
    parser.add_argument(
        "--status",
        type=normalize_status,
        default="Backlog",
        help="Initial Project Status column: Backlog or Ready (default: Backlog).",
    )
    parser.add_argument(
        "--status-field",
        default="Status",
        help="Name of the single-select status field in Project #2 (default: Status).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the exact gh commands without making any live GitHub API calls.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON summary on success.",
    )
    return parser


def resolve_body_args(args: argparse.Namespace) -> list[str]:
    """Return gh issue create body flags and validate --body-file when given."""
    if args.body is not None:
        return ["--body", args.body]

    if args.body_file == "-":
        return ["--body-file", "-"]

    body_path = Path(args.body_file)
    if not body_path.is_file():
        raise GhCliError(f"Body file does not exist or is not a file: {body_path}")
    return ["--body-file", str(body_path)]


def build_issue_create_cmd(args: argparse.Namespace, body_flags: list[str]) -> list[str]:
    cmd = [
        "gh",
        "issue",
        "create",
        "-R",
        args.repo,
        "--title",
        args.title.strip(),
        *body_flags,
    ]
    for label in args.labels:
        if label.strip():
            cmd.extend(["--label", label.strip()])
    for assignee in args.assignees:
        if assignee.strip():
            cmd.extend(["--assignee", assignee.strip()])
    return cmd


def run_gh(cmd: list[str]) -> str:
    """Execute a gh CLI command and return stripped stdout."""
    try:
        proc = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise GhCliError("GitHub CLI ('gh') not found in PATH.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        stdout = (exc.stdout or "").strip()
        detail = stderr or stdout or f"exit code {exc.returncode}"
        raise GhCliError(f"Command failed ({' '.join(cmd)}): {detail}") from exc
    return proc.stdout.strip()


def run_gh_json(cmd: list[str]) -> dict:
    """Execute a gh CLI command returning JSON and parse it."""
    raw = run_gh(cmd)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GhCliError(f"Failed to parse JSON from {' '.join(cmd)}: {raw}") from exc
    if not isinstance(data, dict):
        raise GhCliError(f"Unexpected JSON type from {' '.join(cmd)}: {type(data).__name__}")
    return data


def find_status_field_and_option(
    field_list_payload: dict,
    field_name: str,
    target_status: str,
) -> tuple[str, str]:
    """Locate the Status field ID and matching single-select option ID."""
    fields = field_list_payload.get("fields", [])
    if not isinstance(fields, list):
        raise GhCliError("Project field-list JSON missing 'fields' list.")

    target_field: dict | None = None
    for field in fields:
        if isinstance(field, dict) and str(field.get("name", "")).strip().lower() == field_name.strip().lower():
            target_field = field
            break

    if target_field is None:
        available = [f.get("name") for f in fields if isinstance(f, dict)]
        raise GhCliError(
            f"Project field '{field_name}' not found. Available fields: {available}"
        )

    field_id = target_field.get("id")
    options = target_field.get("options") or []
    if not field_id or not isinstance(options, list):
        raise GhCliError(
            f"Project field '{field_name}' is missing 'id' or single-select 'options'."
        )

    for opt in options:
        if isinstance(opt, dict) and str(opt.get("name", "")).strip().lower() == target_status.lower():
            opt_id = opt.get("id")
            if opt_id:
                return str(field_id), str(opt_id)

    option_names = [opt.get("name") for opt in options if isinstance(opt, dict)]
    raise GhCliError(
        f"Status option '{target_status}' not found in '{field_name}'. "
        f"Available options: {option_names}"
    )


def print_dry_run(args: argparse.Namespace, issue_cmd: list[str]) -> None:
    """Display planned gh commands without touching live GitHub."""
    planned = [
        issue_cmd,
        [
            "gh",
            "project",
            "view",
            str(args.project),
            "--owner",
            args.owner,
            "--format",
            "json",
        ],
        [
            "gh",
            "project",
            "item-add",
            str(args.project),
            "--owner",
            args.owner,
            "--url",
            "<CREATED_ISSUE_URL>",
            "--format",
            "json",
        ],
        [
            "gh",
            "project",
            "field-list",
            str(args.project),
            "--owner",
            args.owner,
            "--format",
            "json",
        ],
        [
            "gh",
            "project",
            "item-edit",
            "--id",
            "<PROJECT_ITEM_ID>",
            "--project-id",
            "<PROJECT_ID>",
            "--field-id",
            f"<FIELD_ID:{args.status_field}>",
            "--single-select-option-id",
            f"<OPTION_ID:{args.status}>",
        ],
    ]
    if args.json_output:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "repo": args.repo,
                    "project": args.project,
                    "owner": args.owner,
                    "status": args.status,
                    "commands": planned,
                },
                indent=2,
            )
        )
        return

    print("[dry-run] Planned GitHub CLI workflow (no live calls made):")
    for idx, cmd in enumerate(planned, start=1):
        print(f"  {idx}. {shlex.join(cmd)}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.title.strip():
        parser.error("--title must not be empty.")

    try:
        body_flags = resolve_body_args(args)
        issue_cmd = build_issue_create_cmd(args, body_flags)

        if args.dry_run:
            print_dry_run(args, issue_cmd)
            return 0

        if shutil.which("gh") is None:
            raise GhCliError("GitHub CLI ('gh') is not installed or not in PATH.")

        # 1. Create issue in target repository
        issue_output = run_gh(issue_cmd)
        issue_url = issue_output.splitlines()[-1].strip() if issue_output else ""
        if not issue_url.startswith("http"):
            raise GhCliError(f"Expected issue URL from 'gh issue create', got: {issue_output!r}")

        # 2. Fetch Project GraphQL ID
        project_info = run_gh_json(
            [
                "gh",
                "project",
                "view",
                str(args.project),
                "--owner",
                args.owner,
                "--format",
                "json",
            ]
        )
        project_id = project_info.get("id")
        if not project_id:
            raise GhCliError("Project JSON response missing 'id'.")

        # 3. Add created issue to Project #2
        item_info = run_gh_json(
            [
                "gh",
                "project",
                "item-add",
                str(args.project),
                "--owner",
                args.owner,
                "--url",
                issue_url,
                "--format",
                "json",
            ]
        )
        item_id = item_info.get("id")
        if not item_id:
            raise GhCliError("Project item-add JSON response missing 'id'.")

        # 4. Query Project fields dynamically to resolve Status field & option IDs
        field_payload = run_gh_json(
            [
                "gh",
                "project",
                "field-list",
                str(args.project),
                "--owner",
                args.owner,
                "--format",
                "json",
            ]
        )
        field_id, option_id = find_status_field_and_option(
            field_payload,
            args.status_field,
            args.status,
        )

        # 5. Update Status column via gh project item-edit
        run_gh(
            [
                "gh",
                "project",
                "item-edit",
                "--id",
                str(item_id),
                "--project-id",
                str(project_id),
                "--field-id",
                field_id,
                "--single-select-option-id",
                option_id,
            ]
        )

        result = {
            "repo": args.repo,
            "issue_url": issue_url,
            "project": args.project,
            "project_id": project_id,
            "item_id": item_id,
            "status_field": args.status_field,
            "status": args.status,
            "field_id": field_id,
            "option_id": option_id,
        }
        if args.json_output:
            print(json.dumps(result, indent=2))
        else:
            print(f"Created issue: {issue_url}")
            print(f"Added to Project #{args.project} ({args.owner}) item={item_id}")
            print(f"Set {args.status_field} -> {args.status}")
        return 0

    except GhCliError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
