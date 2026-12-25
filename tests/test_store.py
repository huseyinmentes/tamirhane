import threading

import pytest

from tamirhane.store import STATES, Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "db" / "tamirhane.sqlite")


def new_job(store, title="a bug"):
    return store.create_job(title=title, recipe="toy", base_commit="abc123", statement="it breaks")


def test_job_is_created_queued_and_read_back(store):
    job = store.create_job(title="5 PM", recipe="loguru", base_commit="abc", statement="çöküyor", task_id="loguru-1",
                           mode="solo", config={"model": "m", "limits": {"fix": 3}})
    same = store.job(job.id)
    assert same == job
    assert (same.state, same.detail, same.task_id, same.mode) == ("queued", "", "loguru-1", "solo")
    assert same.config == {"model": "m", "limits": {"fix": 3}} and same.statement == "çöküyor"
    assert store.job("missing") is None


def test_jobs_are_listed_newest_first(store):
    first, second, third = new_job(store, "1"), new_job(store, "2"), new_job(store, "3")
    assert [j.id for j in store.jobs()] == [third.id, second.id, first.id]


def test_events_come_back_in_order_and_after_a_point(store):
    job = new_job(store)
    start = store.events(job.id)[-1].seq
    seqs = [store.add(job.id, "coder", "message", {"text": f"step {i}", "nested": {"ü": [1, 2]}}) for i in range(3)]
    assert seqs == sorted(seqs) and seqs[0] > start
    events = store.events(job.id, after=start)
    assert [(e.seq, e.role, e.kind, e.data["text"]) for e in events] == [(s, "coder", "message", f"step {i}") for i, s in enumerate(seqs)]
    assert events[0].data["nested"] == {"ü": [1, 2]} and events[0].ts > 0
    assert [e.seq for e in store.events(job.id, after=seqs[0])] == seqs[1:]
    assert [e.seq for e in store.events(job.id, after=start, limit=2)] == seqs[:2]


def test_events_of_all_jobs_can_be_read_together(store):
    one, two = new_job(store), new_job(store)
    a = store.add(one.id, "planner", "message", {})
    b = store.add(two.id, "planner", "message", {})
    assert [(e.seq, e.job_id) for e in store.events(after=a - 1)] == [(a, one.id), (b, two.id)]


def test_changing_state_is_recorded_as_an_event(store):
    job = new_job(store)
    store.set_state(job.id, "planning")
    store.set_state(job.id, "stuck", "kapıdan geçemedi")
    after = store.job(job.id)
    assert (after.state, after.detail) == ("stuck", "kapıdan geçemedi") and after.updated >= job.updated
    changes = [e.data for e in store.events(job.id) if e.kind == "state"]
    assert changes == [
        {"from": None, "to": "queued", "detail": ""},
        {"from": "queued", "to": "planning", "detail": ""},
        {"from": "planning", "to": "stuck", "detail": "kapıdan geçemedi"},
    ]


def test_unknown_state_or_job_is_refused(store):
    job = new_job(store)
    with pytest.raises(ValueError):
        store.set_state(job.id, "finished")
    with pytest.raises(KeyError):
        store.set_state("missing", "planning")
    with pytest.raises(KeyError):
        store.add("missing", "coder", "message", {})
    assert store.job(job.id).state == "queued"


def test_events_from_several_threads_are_all_kept(store):
    job = new_job(store)
    seqs: list[int] = []

    def work(name):
        for i in range(100):
            seqs.append(store.add(job.id, name, "message", {"i": i}))

    threads = [threading.Thread(target=work, args=(name,)) for name in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(seqs)) == 200
    assert len([e for e in store.events(job.id, limit=10_000) if e.kind == "message"]) == 200


def test_jobs_cut_off_mid_flight_become_stuck_and_so_do_the_ones_that_were_waiting(store):
    # The queue of waiting jobs lived in the server that is gone: nobody would ever start them.
    waiting, running, fixing, done = (new_job(store, name) for name in ("waiting", "running", "fixing", "done"))
    store.set_state(running.id, "planning")
    store.set_state(fixing.id, "fixing")
    store.set_state(done.id, "awaiting_approval")
    assert store.interrupt_running() == 3
    states = {j.title: (j.state, j.detail) for j in store.jobs()}
    assert states == {"waiting": ("stuck", "interrupted"), "running": ("stuck", "interrupted"), "fixing": ("stuck", "interrupted"),
                      "done": ("awaiting_approval", "")}
    assert store.events(waiting.id)[-1].data == {"from": "queued", "to": "stuck", "detail": "interrupted"}
    assert store.interrupt_running() == 0


def test_data_survives_reopening(store, tmp_path):
    job = new_job(store)
    store.add(job.id, "coder", "message", {"text": "hi"})
    again = Store(tmp_path / "db" / "tamirhane.sqlite")
    assert again.job(job.id) == job and again.events(job.id)[-1].data == {"text": "hi"}


def test_states_cover_the_whole_journey():
    assert STATES == ("queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval", "approved", "stuck")


def test_events_can_be_narrowed_to_kinds(store):
    job = new_job(store)
    store.add(job.id, "coder", "message", {"text": "hi"})
    store.add(job.id, "gate", "gate", {"stage": "full"})
    store.set_state(job.id, "fixing")
    assert [e.kind for e in store.events(job.id, kinds=("state", "gate"))] == ["state", "gate", "state"]
    assert [e.kind for e in store.events(job.id, kinds=("gate",), after=0, limit=5)] == ["gate"]


def test_job_can_be_taken_out_and_put_into_another_store(store, tmp_path):
    job = store.create_job(title="5 PM", recipe="loguru", base_commit="abc", statement="çöküyor", task_id="loguru-1",
                           config={"model": "m"})
    store.set_state(job.id, "fixing", "2. deneme")
    store.add(job.id, "coder", "message", {"text": "merhaba"})
    store.set_state(job.id, "awaiting_approval", "fine")
    record = store.export_job(job.id)
    assert record["job"]["id"] == job.id and [e["kind"] for e in record["events"]] == ["state", "state", "message", "state"]

    other = Store(tmp_path / "other.sqlite")
    older = new_job(other, "already here")
    assert other.import_job(record) is True
    copy = other.job(job.id)
    assert (copy.title, copy.state, copy.detail, copy.config, copy.created) == ("5 PM", "awaiting_approval", "fine", {"model": "m", "recorded": True}, job.created)
    assert [(e.role, e.kind, e.data, e.ts) for e in other.events(job.id)] == [(e.role, e.kind, e.data, e.ts) for e in store.events(job.id)]
    assert [j.id for j in other.jobs()] == [job.id, older.id]

    assert other.import_job(record) is False  # a job that is already there is left as it is
    assert len(other.events(job.id)) == 4 and store.export_job("missing") is None


def test_imported_job_that_was_cut_off_is_not_shown_as_running(store, tmp_path):
    job = new_job(store)
    store.set_state(job.id, "fixing")
    other = Store(tmp_path / "other.sqlite")
    other.import_job(store.export_job(job.id))
    assert other.interrupt_running() == 1 and other.job(job.id).state == "stuck"
