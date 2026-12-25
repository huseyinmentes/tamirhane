"""Finished jobs kept as files, so that a run can be opened on a machine that never ran it.

One job is one JSON file (`tamirhane record`). The jobs of a measurement run
are kept together in one archive beside its results: every mark on the report
card then leads to what the agents really did.
"""

from __future__ import annotations

import json
import zipfile
import zlib
from collections.abc import Iterable
from pathlib import Path

from tamirhane.store import OVER, Store

ARCHIVE = "kayitlar.zip"  # in the folder of a measurement run, one <job id>.json for each run
PRIVATE = ("limit",)  # events that say how much of the owner's plan is used
_NO_DATE = (1980, 1, 1, 0, 0, 0)  # the same runs give the same archive, byte for byte, whenever it is written


def as_record(store: Store, job_id: str, home: Path) -> dict | None:
    """A job and its events as they may be shown to anyone: this machine's data folder is `<veri>`, the owner's plan is left out."""
    record = store.export_job(job_id)
    if record is None:
        return None
    record["job"]["config"] = {key: value for key, value in record["job"]["config"].items() if key != "recorded"}
    record["events"] = [event for event in record["events"] if event["kind"] not in PRIVATE]
    here = json.dumps(str(home), ensure_ascii=False)[1:-1]
    return json.loads(json.dumps(record, ensure_ascii=False).replace(here, "<veri>"))


def packed(archive: Path) -> frozenset[str]:
    """The jobs that an archive holds. One that is missing or damaged holds none."""
    try:
        with zipfile.ZipFile(archive) as sheets:
            return frozenset(name.removesuffix(".json") for name in sheets.namelist() if name.endswith(".json"))
    except (OSError, zipfile.BadZipFile):
        return frozenset()


def unpack(archive: Path, job_id: str) -> dict | None:
    try:
        with zipfile.ZipFile(archive) as sheets:
            record = json.loads(sheets.read(f"{job_id}.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, zlib.error):
        return None
    return record if isinstance(record, dict) else None


def keep_run(archive: Path, jobs: Iterable[str], store: Store, home: Path) -> list[str]:
    """Write the records of a run's jobs into its archive and return the jobs whose record is nowhere to be found.

    A job that ran on this machine comes from its store, one that ran elsewhere from the archive as it was. A job that is
    no longer named is let go.
    """
    records, lost = {}, []
    for job_id in sorted(set(jobs)):
        job = store.job(job_id)
        record = as_record(store, job_id, home) if job is not None and job.state in OVER else unpack(archive, job_id)
        if record is None:
            lost.append(job_id)
        else:
            records[job_id] = json.dumps(record, ensure_ascii=False)
    if records:
        archive.parent.mkdir(parents=True, exist_ok=True)
        unfinished = archive.with_name(archive.name + ".tmp")
        with zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as sheets:
            for job_id, text in records.items():
                sheet = zipfile.ZipInfo(f"{job_id}.json", _NO_DATE)
                sheet.external_attr = 0o644 << 16
                sheets.writestr(sheet, text, zipfile.ZIP_DEFLATED, 9)
        unfinished.replace(archive)
    return lost
