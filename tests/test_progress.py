from tamirhane.progress import describe
from tamirhane.store import Event


def line(role, kind, data):
    return describe(Event(seq=1, job_id="j", ts=0.0, role=role, kind=kind, data=data))


def test_state_changes_read_like_the_board():
    assert line("system", "state", {"from": "queued", "to": "planning", "detail": ""}) == "== Planlanıyor"
    assert line("system", "state", {"from": "fixing", "to": "fixing", "detail": "2. deneme"}) == "== Onarılıyor (2. deneme)"
    assert line("system", "state", {"from": "gating", "to": "stuck", "detail": "Kodlayıcı işi bıraktı"}) == "== Takıldı: Kodlayıcı işi bıraktı"
    assert line("system", "state", {"from": "reviewing", "to": "awaiting_approval", "detail": "fine"}) == "== Onayınızı bekliyor: fine"


def test_tool_calls_and_results_are_one_line_each():
    assert line("coder", "tool_call", {"tool": "run_tests", "args": {"files": ["tests/test_x.py"]}}) == \
        '[Kodlayıcı] run_tests {"files": ["tests/test_x.py"]}'
    long = line("coder", "tool_call", {"tool": "write_file", "args": {"path": "a.py", "content": "x" * 500}})
    assert len(long) < 220 and long.endswith("...")
    assert line("coder", "tool_result", {"tool": "run_tests", "ok": True, "text": "completed in 3 s: 2 tests\nmore"}) == \
        "[Kodlayıcı]   -> completed in 3 s: 2 tests"
    assert line("coder", "tool_result", {"tool": "read_file", "ok": False, "text": "error: no such file"}) == \
        "[Kodlayıcı]   -> error: no such file"


def test_only_refusals_of_the_rules_are_shown():
    assert line("coder", "hook", {"tool": "read_file", "allowed": True, "reason": ""}) is None
    assert line("coder", "hook", {"tool": "write_file", "allowed": False, "reason": "tests are read-only for the coder"}) == \
        "[Kodlayıcı] KURAL: write_file reddedildi (tests are read-only for the coder)"


def test_gate_and_review_lines():
    assert line("gate", "gate", {"stage": "repro", "check": {"id": "fails_before", "status": "pass", "reason": ""},
                                 "repro_tests": ["a::b"]}) == "[Kapı] test bozuk kodda kalıyor: 1 test"
    assert line("gate", "gate", {"stage": "repro", "check": {"id": "fails_before", "status": "fail", "reason": "repro_passes_on_base"},
                                 "repro_tests": []}) == "[Kapı] test kabul edilmedi: repro_passes_on_base"
    passed = {"verdict": "pass", "checks": [{"id": "hygiene", "status": "pass", "reason": ""}], "duration_s": 12.3}
    assert line("gate", "gate", {"stage": "full", "report": passed}) == "[Kapı] GEÇTİ (12 sn)"
    failed = {"verdict": "fail", "duration_s": 5.0, "checks": [
        {"id": "hygiene", "status": "pass", "reason": ""}, {"id": "passes_with_fix", "status": "fail", "reason": "repro_still_fails"}]}
    assert line("gate", "gate", {"stage": "full", "report": failed}) == "[Kapı] RET: passes_with_fix (repro_still_fails) (5 sn)"
    assert line("reviewer", "review", {"round": 1, "verdict": "approve", "reasons": "good"}) == "[Gözden geçirici] karar: approve. good"


def test_talk_waiting_and_quiet_events():
    assert line("planner", "message", {"text": "I will look at the parser.\nThen plan."}) == "[Planlayıcı] I will look at the parser. Then plan."
    assert line("coder", "retry", {"status": 429, "wait_s": 21.5, "text": "quota"}) == "[Kodlayıcı] uç nokta bekletiyor (429), 22 sn sonra yeniden"
    assert line("coder", "error", {"status": 400, "text": "bad request"}) == "[Kodlayıcı] uç nokta hatası (400): bad request"
    assert line("coder", "result", {"stop": "submitted", "submission": {}, "error": "", "usage": {}}) is None
    assert line("coder", "result", {"stop": "max_turns", "submission": None, "error": "", "usage": {}}) == "[Kodlayıcı] teslim etmeden durdu: max_turns"
    for kind in ("usage", "prompt", "outcome", "patch"):
        assert line("coder", kind, {"text": "x"}) is None
    assert line("system", "note", {"code": "no_plan", "stop": "gave_up"}) == "not: no_plan"
    assert line("someone", "unheard_of", {"a": 1}) is None


def test_plan_limit_warnings_are_shown():
    warning = {"status": "allowed_warning", "type": "five_hour", "utilization": 0.91, "resets_at": 1798200000}
    assert line("coder", "limit", warning) == "[Kodlayıcı] plan sınırı uyarısı (five_hour): %91 kullanıldı"
    assert line("coder", "limit", {"status": "rejected", "type": "seven_day", "utilization": None, "resets_at": None}) == \
        "[Kodlayıcı] plan sınırı doldu (seven_day)"


def test_objection_to_a_test_is_told_in_two_lines():
    assert line("coder", "result", {"stop": "disputed", "submission": {"tool": "dispute_test", "args": {"reason": "The test expects hallo."}}}) == \
        "[Kodlayıcı] teste itiraz etti: The test expects hallo."
    assert line("system", "dispute", {"objection": "The test expects hallo.", "verdict": "changed", "answer": "Right, corrected."}) == \
        "[Sistem] itiraz üzerine test yazarı testi değiştirdi: Right, corrected."
    assert line("system", "dispute", {"objection": "x", "verdict": "kept", "answer": "The report says hallo."}) == \
        "[Sistem] itiraz üzerine test yazarı testi olduğu gibi bıraktı: The report says hallo."
    assert line("system", "dispute", {"by": "example", "objection": "greet()", "verdict": "changed", "answer": "Added the case."}) == \
        "[Sistem] kaydın örneği üzerine test yazarı testi değiştirdi: Added the case."


def test_a_sandbox_fault_is_named_as_one():
    fault = "EnvError: prepare for loguru failed (exit code 1): Permission denied: '/env/include'"
    assert line("test_author", "result", {"stop": "fault", "submission": None, "error": fault, "usage": {}}) == \
        f"[Test yazarı] durduruldu, kum havuzu çalışmadı: {fault}"


def test_the_second_eye_is_told_in_a_terminal():
    def told(**data):
        return line("second", "second_eye", {"model": "other", "verdict": "none", "tests": [], "failing": [], "reason": "", **data})

    assert told(verdict="objects", tests=["t::a", "t::b"], failing=["t::b"]) == "[İkinci göz] UYARI: other modelinin yazdığı 2 testten 1 tanesi bu onarımla kalıyor: t::b"
    assert told(verdict="agrees", tests=["t::a"]) == "[İkinci göz] other modelinin yazdığı 1 test bu onarımla geçiyor"
    assert told(reason="no key") == "[İkinci göz] yanıt yok: no key"
    assert line("second", "second_gate", {"attempt": 1, "report": {"verdict": "pass", "checks": [], "duration_s": 4}}) == "[İkinci göz] kendi testiyle kapıdan geçti (4 sn)"
