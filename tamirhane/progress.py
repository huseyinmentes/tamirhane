"""One line of Turkish text per event, for watching a job from a terminal."""

from __future__ import annotations

import json

from tamirhane.store import Event

STATE_LABELS = {
    "queued": "Sırada", "planning": "Planlanıyor", "reproducing": "Hata yakalanıyor", "fixing": "Onarılıyor",
    "gating": "Kanıt kapısında", "reviewing": "İncelemede", "awaiting_approval": "Onayınızı bekliyor",
    "approved": "Onaylandı", "stuck": "Takıldı",
}
ROLE_LABELS = {"planner": "Planlayıcı", "test_author": "Test yazarı", "coder": "Kodlayıcı", "reviewer": "Gözden geçirici",
               "solo": "Tek ajan", "second": "İkinci göz", "gate": "Kapı", "system": "Sistem", "human": "İnsan"}
LINE = 160  # most characters of a tool call or a result shown


def _clip(text: str, limit: int = LINE) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."


def describe(event: Event) -> str | None:
    """The event as one line, or None for events that would only be noise in a terminal."""
    data, who = event.data, f"[{ROLE_LABELS.get(event.role, event.role)}]"
    kind = event.kind
    if kind == "state":
        label, detail = STATE_LABELS.get(data["to"], data["to"]), data.get("detail", "")
        if not detail:
            return f"== {label}"
        return f"== {label}: {detail}" if data["to"] in ("stuck", "awaiting_approval", "approved") else f"== {label} ({detail})"
    if kind == "tool_call":
        return f"{who} {data['tool']} {_clip(json.dumps(data.get('args', {}), ensure_ascii=False))}"
    if kind == "tool_result":
        return f"{who}   -> {_clip((data.get('text') or '').strip().split(chr(10))[0])}"
    if kind == "hook":
        return None if data.get("allowed") else f"{who} KURAL: {data['tool']} reddedildi ({data.get('reason', '')})"
    if kind == "message":
        return f"{who} {_clip(data.get('text', ''), 300)}"
    if kind == "retry":
        return f"{who} uç nokta bekletiyor ({data.get('status')}), {data.get('wait_s', 0):.0f} sn sonra yeniden"
    if kind == "limit":
        if data.get("status") == "rejected":
            return f"{who} plan sınırı doldu ({data.get('type')})"
        used = f": %{data['utilization'] * 100:.0f} kullanıldı" if data.get("utilization") is not None else ""
        return f"{who} plan sınırı uyarısı ({data.get('type')}){used}"
    if kind == "error":
        return f"{who} uç nokta hatası ({data.get('status')}): {_clip(str(data.get('text', '')))}"
    if kind == "result":
        if data.get("stop") == "disputed":
            return f"{who} teste itiraz etti: {_clip(str((data.get('submission') or {}).get('args', {}).get('reason', '')), 300)}"
        if data.get("stop") == "fault":
            return f"{who} durduruldu, kum havuzu çalışmadı: {_clip(str(data.get('error', '')), 300)}"
        return None if data.get("stop") in ("submitted", "gave_up") else f"{who} teslim etmeden durdu: {data.get('stop')}"
    if kind == "dispute":
        did = "testi değiştirdi" if data.get("verdict") == "changed" else "testi olduğu gibi bıraktı"
        what = "kaydın örneği" if data.get("by") == "example" else "itiraz"
        return f"{who} {what} üzerine test yazarı {did}: {_clip(data.get('answer', ''), 300)}"
    if kind == "gate" and data.get("stage") == "repro":
        check = data["check"]
        if check["status"] == "pass":
            return f"{who} test bozuk kodda kalıyor: {len(data.get('repro_tests', []))} test"
        return f"{who} test kabul edilmedi: {check['reason']}"
    if kind == "gate":
        report = data["report"]
        took = f"({report.get('duration_s', 0):.0f} sn)"
        if report["verdict"] == "pass":
            return f"{who} GEÇTİ {took}"
        failed = next((c for c in report["checks"] if c["status"] in ("fail", "error")), {"id": "?", "reason": ""})
        return f"{who} RET: {failed['id']} ({failed['reason']}) {took}"
    if kind == "second_gate":
        report = data["report"]
        said = "kendi testiyle kapıdan geçti" if report["verdict"] == "pass" else "kendi testiyle kapıdan geçemedi"
        return f"{who} {said} ({report.get('duration_s', 0):.0f} sn)"
    if kind == "second_eye":
        count = len(data["tests"])
        if data["verdict"] == "objects":
            return f"{who} UYARI: {data['model']} modelinin yazdığı {count} testten {len(data['failing'])} tanesi bu onarımla kalıyor: {_clip(', '.join(data['failing']), 300)}"
        if data["verdict"] == "agrees":
            return f"{who} {data['model']} modelinin yazdığı {count} test bu onarımla geçiyor"
        return f"{who} yanıt yok: {_clip(data['reason'], 300)}"
    if kind == "review":
        return f"{who} karar: {data.get('verdict')}. {_clip(data.get('reasons', ''), 300)}"
    if kind == "note":
        return f"not: {data.get('code', '')}"
    return None
