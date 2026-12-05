#!/usr/bin/env python3
"""SessionStart hook: tell Claude when a scheduled workflow stopped
reporting. GitHub disables schedules in public repos after 60 days without
activity, and a workflow that fails every week opens no issues either.

Checks at most once a day; problems are repeated until they are fixed."""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

MAX_AGE = timedelta(days=8)
STAMP_FILE = "claude-scheduled-workflows-checked"


def gh_api(path: str) -> dict[str, Any]:
    output = subprocess.check_output(
        ["gh", "api", f"repos/{{owner}}/{{repo}}/{path}"],
        text=True,
        stderr=subprocess.DEVNULL,
    )
    result: dict[str, Any] = json.loads(output)
    return result


def git_path(option: str) -> Path:
    output = subprocess.check_output(["git", "rev-parse", option], text=True)
    return Path(output.strip())


def age(timestamp: str) -> timedelta:
    then = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return datetime.now().astimezone() - then


def scheduled_workflows() -> list[str]:
    return [
        path.name
        for path in sorted(Path(".github/workflows").glob("*.yml"))
        if re.search(r"^\s+schedule:", path.read_text(), re.MULTILINE)
    ]


def problem(workflow: str) -> str | None:
    info = gh_api(f"actions/workflows/{workflow}")
    if info["state"] != "active":
        return f"{workflow} is {info['state']}: gh workflow enable {workflow}"

    runs = gh_api(f"actions/workflows/{workflow}/runs?event=schedule&per_page=1")
    if not runs["workflow_runs"]:
        if age(info["created_at"]) > MAX_AGE:
            return f"{workflow} has never run on its schedule"
        return None

    run = runs["workflow_runs"][0]
    if age(run["created_at"]) > MAX_AGE:
        return f"{workflow} last ran on schedule {run['created_at'][:10]}"
    if run["status"] == "completed" and run["conclusion"] != "success":
        return f"{workflow} failed on schedule: {run['html_url']}"
    return None


def main() -> None:
    os.chdir(git_path("--show-toplevel"))
    stamp = git_path("--absolute-git-dir") / STAMP_FILE
    today = date.today().isoformat()
    if stamp.exists() and stamp.read_text() == today:
        return

    try:
        problems = [p for w in scheduled_workflows() if (p := problem(w))]
    except (subprocess.CalledProcessError, OSError, KeyError) as error:
        print(f"Scheduled workflow check could not run: {error}")
        return

    if problems:
        print("Scheduled GitHub workflows need attention:")
        print("\n".join(f"- {p}" for p in problems))
    else:
        stamp.write_text(today)


if __name__ == "__main__":
    main()
