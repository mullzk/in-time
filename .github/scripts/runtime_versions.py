#!/usr/bin/env python3
"""Open or update one issue per pinned tool when a newer release is
available in the line the project follows. Set DRY_RUN=true to only print."""

import json
import os
import subprocess
from pathlib import Path

LABEL = "runtime-version"
LABEL_STYLE = ("--color", "FBCA04", "--description", "A newer runtime release exists")
DRY_RUN = os.environ.get("DRY_RUN") == "true"


def query(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()


def change(*args: str) -> None:
    if DRY_RUN:
        print("  would run:", " ".join(args))
    else:
        query(*args)


def pinned_tools() -> dict[str, str]:
    tools = json.loads(query("mise", "ls", "--current", "--json"))
    # Tools from the user's global config would otherwise show up locally.
    return {
        tool: entries[0]["requested_version"]
        for tool, entries in sorted(tools.items())
        if Path(entries[0]["source"]["path"]).is_relative_to(Path.cwd())
    }


def release_line(tool: str, pinned: str) -> str:
    major, minor, *_ = pinned.split(".")
    match tool:
        case "ruby" | "python":
            return f"{tool}@{major}.{minor}"
        case "node":
            return f"{tool}@{major}"
        case "uv" | "biome":
            return tool
        case _:
            raise SystemExit(f"no rule for {tool}")


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def open_issue(tool: str) -> str | None:
    output = query("gh", "issue", "list", "--label", LABEL, "--json", "number,title")
    for issue in json.loads(output):
        if issue["title"].startswith(f"{tool}:"):
            return str(issue["number"])
    return None


def report(tool: str, pinned: str, wanted: str, newest: str, issue: str | None) -> None:
    title = f"{tool}: {pinned} → {wanted}"
    body = (
        f"{tool} {wanted} is available; the project pins {pinned}.\n\n"
        f"Newest {tool} release overall: {newest}.\n\n"
        "Update the pin, then deploy to integration before production."
    )
    if issue:
        command = ["edit", issue]
    else:
        command = ["create", "--label", LABEL]
    change("gh", "issue", *command, "--title", title, "--body", body)


def main() -> None:
    tools = pinned_tools()
    if not tools:
        raise SystemExit("no pinned tools found")

    change("gh", "label", "create", LABEL, "--force", *LABEL_STYLE)
    for tool, pinned in tools.items():
        wanted = query("mise", "latest", release_line(tool, pinned))
        newest = query("mise", "latest", tool)
        issue = open_issue(tool)
        print(f"{tool}: pinned {pinned}, line {wanted}, newest {newest}")

        if version_key(wanted) > version_key(pinned):
            report(tool, pinned, wanted, newest, issue)
        elif issue:
            change("gh", "issue", "close", issue, "--comment", "The pin is current.")


if __name__ == "__main__":
    main()
