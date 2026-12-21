"""Fetches the public GTFS and BAV rail-network sources into a VersionedArchive.

Both are public open-data endpoints, so their URLs are code defaults; the GTFS
feed is published once per timetable year, so its URL follows the service day.
The version is resolved cheaply (without downloading the payload) before
deciding whether a download is needed."""

import calendar
import re
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from pipeline.archive import VersionedArchive

RAIL_NETWORK_URL = (
    "https://data.geo.admin.ch/ch.bav.schienennetz/schienennetz/"
    "schienennetz_2056_de.gdb.zip"
)

_TIMEOUT_SECONDS = 120
_USER_AGENT = "in-time-pipeline"
_GTFS_VERSION = re.compile(r"gtfs_fp\d+_(\d{8})")


def timetable_year(service_date: date) -> int:
    """The Swiss timetable year changes at midnight after the second Saturday
    of December; the days from then on belong to the following year's feed."""
    if service_date >= _timetable_change_day(service_date.year):
        return service_date.year + 1
    return service_date.year


def _timetable_change_day(year: int) -> date:
    first_of_december = date(year, 12, 1)
    days_until_first_saturday = (calendar.SATURDAY - first_of_december.weekday()) % 7
    second_saturday = first_of_december + timedelta(days=days_until_first_saturday + 7)
    return second_saturday + timedelta(days=1)


def gtfs_schedule_url(year: int) -> str:
    return (
        "https://data.opentransportdata.swiss/dataset/"
        f"timetable-{year}-gtfs2020/permalink"
    )


def _request(url: str, method: str = "GET") -> urllib.request.Request:
    return urllib.request.Request(
        url, method=method, headers={"User-Agent": _USER_AGENT}
    )


def gtfs_version_from_final_url(url: str) -> str:
    match = _GTFS_VERSION.search(url)
    if match is None:
        raise ValueError(f"no GTFS version in {url}")
    return match.group(1)


def version_from_last_modified(last_modified: str) -> str:
    return parsedate_to_datetime(last_modified).strftime("%Y%m%d")


def extract_zip_from_url(url: str, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(_request(url), timeout=_TIMEOUT_SECONDS) as response:
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as buffer:
            shutil.copyfileobj(response, buffer)
            zip_path = Path(buffer.name)
    try:
        with zipfile.ZipFile(zip_path) as archive:
            _extract_refusing_escapes(archive, dest_dir)
    finally:
        zip_path.unlink(missing_ok=True)


def _extract_refusing_escapes(archive: zipfile.ZipFile, dest_dir: Path) -> None:
    # extractall silently trims a member path that points outside the
    # destination; a source that ever did that would be tampered with, so it must
    # abort the fetch rather than land somewhere trimmed.
    root = dest_dir.resolve()
    for member in archive.infolist():
        target = (dest_dir / member.filename).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"zip entry escapes the destination: {member.filename}")
        if member.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(member) as source, open(target, "wb") as sink:
            shutil.copyfileobj(source, sink)


def resolve_gtfs_version(url: str) -> str:
    # The permalink redirects to gtfs_fp<year>_<yyyymmdd>.zip; the final URL
    # carries the version, so we never read the (large) body.
    with urllib.request.urlopen(_request(url), timeout=_TIMEOUT_SECONDS) as response:
        return gtfs_version_from_final_url(response.geturl())


def resolve_rail_network_version(url: str = RAIL_NETWORK_URL) -> str:
    with urllib.request.urlopen(
        _request(url, method="HEAD"), timeout=_TIMEOUT_SECONDS
    ) as response:
        last_modified = response.headers.get("Last-Modified")
    if not last_modified:
        raise ValueError(f"no Last-Modified for {url}")
    return version_from_last_modified(last_modified)


def gtfs_archive(archive_root: Path, url: str) -> VersionedArchive:
    return VersionedArchive(
        archive_root,
        resolve_version=lambda: resolve_gtfs_version(url),
        download=lambda _version, dest: extract_zip_from_url(url, dest),
    )


def rail_network_archive(
    archive_root: Path, url: str = RAIL_NETWORK_URL
) -> VersionedArchive:
    return VersionedArchive(
        archive_root,
        resolve_version=lambda: resolve_rail_network_version(url),
        download=lambda _version, dest: extract_zip_from_url(url, dest),
    )


def locate_gdb(archive_dir: Path) -> Path:
    geodatabases = sorted(archive_dir.glob("*.gdb"))
    if not geodatabases:
        raise ValueError(f"no .gdb in {archive_dir}")
    if len(geodatabases) > 1:
        raise ValueError(f"multiple .gdb in {archive_dir}")
    return geodatabases[0]
