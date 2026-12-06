#!/usr/bin/env python3
"""Open or update one issue per pinned tool when a newer release is
available in the line the project follows, or when a newer release line
exists. Set DRY_RUN=true to only print."""

import json
import os
import subprocess
from pathlib import Path

LABEL = "runtime-version"
LABEL_STYLE = ("--color", "FBCA04", "--description", "A newer runtime release exists")
DRY_RUN = os.environ.get("DRY_RUN") == "true"
NODE_RELEASES = "https://nodejs.org/dist/index.json"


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


def release_line(tool: str, version: str) -> str:
    major, minor, *_ = version.split(".")
    match tool:
        case "ruby" | "python":
            return f"{tool}@{major}.{minor}"
        case "node":
            return f"{tool}@{major}"
        case "uv" | "biome":
            return tool
        case _:
            raise SystemExit(f"no rule for {tool}")


def newest_release(tool: str) -> str:
    if tool != "node":
        return query("mise", "latest", tool)
    # Only LTS lines are worth moving to, and mise's lts alias lags behind.
    releases = json.loads(query("curl", "-fsSL", NODE_RELEASES))
    newest: str = next(r["version"] for r in releases if r["lts"])
    return newest.removeprefix("v")


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def open_issue(tool: str) -> str | None:
    output = query("gh", "issue", "list", "--label", LABEL, "--json", "number,title")
    for issue in json.loads(output):
        if issue["title"].startswith(f"{tool}:"):
            return str(issue["number"])
    return None


def report(
    tool: str, pinned: str, in_line: str, new_line: str | None, issue: str | None
) -> None:
    paragraphs = []
    if version_key(in_line) > version_key(pinned):
        title = f"{tool}: {pinned} → {in_line}"
        paragraphs.append(f"{tool} {in_line} is available; the project pins {pinned}.")
    else:
        title = f"{tool}: {pinned} → {new_line} (new release line)"
    if new_line:
        paragraphs.append(
            f"A newer release line exists: {tool} {new_line}. "
            "Moving to it is a planned upgrade, not a routine bump."
        )
    paragraphs.append("Update the pin, then deploy to integration before production.")
    if issue:
        command = ["edit", issue]
    else:
        command = ["create", "--label", LABEL]
    body = "\n\n".join(paragraphs)
    change("gh", "issue", *command, "--title", title, "--body", body)


def newer_line(tool: str, pinned: str) -> str | None:
    newest = newest_release(tool)
    if release_line(tool, newest) == release_line(tool, pinned):
        return None
    if version_key(newest) < version_key(pinned):
        return None
    return newest


def main() -> None:
    tools = pinned_tools()
    if not tools:
        raise SystemExit("no pinned tools found")

    change("gh", "label", "create", LABEL, "--force", *LABEL_STYLE)
    for tool, pinned in tools.items():
        in_line = query("mise", "latest", release_line(tool, pinned))
        new_line = newer_line(tool, pinned)
        issue = open_issue(tool)
        print(f"{tool}: pinned {pinned}, line {in_line}, newer line {new_line}")

        if version_key(in_line) > version_key(pinned) or new_line:
            report(tool, pinned, in_line, new_line, issue)
        elif issue:
            change("gh", "issue", "close", issue, "--comment", "The pin is current.")


if __name__ == "__main__":
    main()
