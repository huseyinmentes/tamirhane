"""Finished jobs kept as files: one by one, and all jobs of a measurement run in one archive."""

import json
import zipfile

import pytest

from tamirhane.records import as_record, keep_run, packed, unpack
from tamirhane.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "home" / "events.db")


def finished(store, title="A bug", state="awaiting_approval"):
    job = store.create_job(title=title, recipe="toy", base_commit="abc", statement="It breaks.", config={"model": "m", "bench": "ilk"})
    store.add(job.id, "coder", "limit", {"utilization": 0.82, "type": "seven_day"})
    store.add(job.id, "coder", "message", {"text": "done"})
    store.set_state(job.id, state)
    return job.id


def test_a_record_leaves_out_how_much_of_its_owners_plan_is_used(store):
    job = finished(store)
    store.add(job, "system", "note", {"text": f"kept in {store.path.parent}/runs"})
    record = as_record(store, job, store.path.parent)
    assert [event["kind"] for event in record["events"]] == ["state", "message", "state", "note"]
    assert record["events"][-1]["data"] == {"text": "kept in <veri>/runs"}
    assert as_record(store, "no-such-job", store.path.parent) is None


def test_every_run_of_a_measurement_is_kept_in_one_archive(store, tmp_path):
    first, second = finished(store), finished(store, "Another bug", "stuck")
    sheet = tmp_path / "runs" / "ilk" / "kayitlar.zip"
    assert keep_run(sheet, [first, second], store, store.path.parent) == []
    assert packed(sheet) == {first, second}
    record = unpack(sheet, second)
    assert record["job"]["title"] == "Another bug" and record["job"]["state"] == "stuck"
    assert "utilization" not in json.dumps(record)
    assert unpack(sheet, "no-such-job") is None


def test_the_same_runs_give_the_same_archive_so_that_git_sees_no_change(store, tmp_path):
    jobs = [finished(store), finished(store)]
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    keep_run(a, jobs, store, store.path.parent)
    keep_run(b, jobs[::-1], store, store.path.parent)
    assert a.read_bytes() == b.read_bytes()


def test_a_run_measured_on_another_machine_keeps_its_record(store, tmp_path):
    there, here, gone, replaced = finished(store), finished(store), "0000000000", finished(store)
    sheet = tmp_path / "kayitlar.zip"
    keep_run(sheet, [there, replaced], store, store.path.parent)
    other = Store(tmp_path / "other" / "events.db")
    other.import_job(as_record(store, here, store.path.parent))
    assert keep_run(sheet, [there, here, gone], other, tmp_path / "other") == [gone]  # what neither the archive nor this machine has
    assert packed(sheet) == {there, here}  # a run that the results no longer name is let go


def test_a_job_that_is_not_over_is_not_kept(store, tmp_path):
    job = finished(store, state="fixing")
    assert keep_run(tmp_path / "kayitlar.zip", [job], store, store.path.parent) == [job]
    assert not (tmp_path / "kayitlar.zip").exists()  # an archive without a record says nothing


@pytest.mark.parametrize("content", [None, b"", b"this is no archive", b"PK\x03\x04 torn"])
def test_a_missing_or_damaged_archive_holds_nothing(tmp_path, content):
    sheet = tmp_path / "kayitlar.zip"
    if content is not None:
        sheet.write_bytes(content)
    assert packed(sheet) == frozenset() and unpack(sheet, "any") is None


def test_a_damaged_record_in_an_archive_is_no_record(tmp_path):
    sheet = tmp_path / "kayitlar.zip"
    with zipfile.ZipFile(sheet, "w") as archive:
        archive.writestr("torn.json", '{"job": ')
        archive.writestr("other.json", "[]")
        archive.writestr("OKU.txt", "not a record")
    assert packed(sheet) == {"torn", "other"}
    assert unpack(sheet, "torn") is None and unpack(sheet, "other") is None
