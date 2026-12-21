import os
import zipfile
from datetime import date
from pathlib import Path

import pytest

from pipeline.fetch import (
    extract_zip_from_url,
    gtfs_schedule_url,
    gtfs_version_from_final_url,
    locate_gdb,
    resolve_gtfs_version,
    resolve_rail_network_version,
    timetable_year,
    version_from_last_modified,
)

RUN_NETWORK = os.environ.get("RUN_NETWORK_FETCH")


def test_gtfs_version_from_final_url() -> None:
    url = (
        "https://cdn.example/dx-omd-prod/resources/abc/gtfs_fp2026_20260715.zip"
        "?response-content-disposition=attachment%3B%20filename%3D"
        "gtfs_fp2026_20260715.zip&X-Amz-Expires=60"
    )
    assert gtfs_version_from_final_url(url) == "20260715"


def test_version_from_last_modified() -> None:
    assert version_from_last_modified("Mon, 15 Sep 2025 07:12:05 GMT") == "20250915"


@pytest.mark.parametrize(
    ("service_date", "expected_year"),
    [
        (date(2026, 7, 16), 2026),
        (date(2026, 12, 12), 2026),
        (date(2026, 12, 13), 2027),
        (date(2026, 12, 21), 2027),
        (date(2025, 12, 13), 2025),
        (date(2025, 12, 14), 2026),
        (date(2019, 12, 8), 2019),
        (date(2019, 12, 14), 2019),
        (date(2019, 12, 15), 2020),
    ],
)
def test_timetable_year_turns_on_the_sunday_after_the_second_december_saturday(
    service_date: date, expected_year: int
) -> None:
    assert timetable_year(service_date) == expected_year


def test_gtfs_schedule_url_names_the_timetable_year() -> None:
    assert gtfs_schedule_url(2027) == (
        "https://data.opentransportdata.swiss/dataset/timetable-2027-gtfs2020/permalink"
    )


def test_extract_zip_from_url_reads_a_local_zip(tmp_path: Path) -> None:
    zip_path = tmp_path / "feed.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("feed_info.txt", "feed_version=x")
        archive.writestr("nested/stops.txt", "stop_id\n")

    dest = tmp_path / "out"
    extract_zip_from_url(zip_path.as_uri(), dest)

    assert (dest / "feed_info.txt").read_text() == "feed_version=x"
    assert (dest / "nested" / "stops.txt").exists()


def test_extract_zip_rejects_an_entry_escaping_the_destination(tmp_path: Path) -> None:
    zip_path = tmp_path / "hostile.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("../outside.txt", "escaped")

    dest = tmp_path / "out"
    with pytest.raises(ValueError, match="escapes the destination"):
        extract_zip_from_url(zip_path.as_uri(), dest)

    assert not (tmp_path / "outside.txt").exists()


def test_locate_gdb_finds_the_only_geodatabase(tmp_path: Path) -> None:
    (tmp_path / "schienennetz_2056_de.gdb").mkdir()
    (tmp_path / "readme.txt").write_text("ignored")

    assert locate_gdb(tmp_path) == tmp_path / "schienennetz_2056_de.gdb"


def test_locate_gdb_rejects_when_none(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no .gdb"):
        locate_gdb(tmp_path)


def test_locate_gdb_rejects_when_ambiguous(tmp_path: Path) -> None:
    (tmp_path / "a.gdb").mkdir()
    (tmp_path / "b.gdb").mkdir()

    with pytest.raises(ValueError, match="multiple .gdb"):
        locate_gdb(tmp_path)


@pytest.mark.realdata
@pytest.mark.skipif(not RUN_NETWORK, reason="set RUN_NETWORK_FETCH to hit live hosts")
def test_live_versions_resolve() -> None:
    gtfs_version = resolve_gtfs_version(gtfs_schedule_url(timetable_year(date.today())))
    rail_version = resolve_rail_network_version()
    assert gtfs_version.isdigit() and len(gtfs_version) == 8
    assert rail_version.isdigit() and len(rail_version) == 8
