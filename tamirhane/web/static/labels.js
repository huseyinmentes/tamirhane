// Every word the interface uses for the machine's names, in one place.

export const STATIONS = ["queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval"];

export const STATION_NAME = {
  queued: "Sırada", planning: "Plan", reproducing: "Hata yakalama", fixing: "Onarım", gating: "Kanıt kapısı",
  reviewing: "İnceleme", awaiting_approval: "Onayınız",
};

export const STATE_TEXT = {
  queued: "Sırada bekliyor", planning: "Planlanıyor", reproducing: "Hata yakalanıyor", fixing: "Onarılıyor",
  gating: "Kanıt kapısında", reviewing: "İncelemede", awaiting_approval: "Onayınızı bekliyor", approved: "Onaylandı",
  stuck: "Takıldı",
};

export const ACTIVE = ["planning", "reproducing", "fixing", "gating", "reviewing"];

// Nobody decides about a recording or about a run of a measurement: what was delivered there waits for no one.
export const forShow = (job) => Boolean(job.recorded || job.bench);
export const DELIVERED = "Teslim edildi";

export function stateText(job) {
  if (job.state === "awaiting_approval" && forShow(job)) return DELIVERED;
  if (job.state === "stuck" && job.stuck_at && job.stuck_at !== "queued") return `${STATION_NAME[job.stuck_at]} durağında takıldı`;
  return STATE_TEXT[job.state] || job.state;
}

export const CHECK_IDS = ["hygiene", "fails_before", "passes_with_fix", "fails_when_reverted", "no_regressions"];

export const CHECK = {
  hygiene: {name: "Değişiklik temiz", means: "Onarım yalnız kaynak koda, test yalnız test dosyalarına dokunmalı."},
  fails_before: {name: "Test hatayı yakalıyor", means: "Yeni test, onarılmamış kodda kalmalı."},
  passes_with_fix: {name: "Onarımla geçiyor", means: "Aynı test onarımla geçmeli; iki ayrı temiz koşuda."},
  fails_when_reverted: {name: "Onarım geri alınınca yine kalıyor", means: "Testi geçiren şey gerçekten bu onarım olmalı."},
  no_regressions: {name: "Öbür testler bozulmadı", means: "Onarımdan önce geçen her test yine geçmeli."},
};

export const CHECK_STATUS = {pass: "geçti", fail: "kaldı", error: "koşulamadı", skipped: "atlandı", none: "koşulmadı"};

// What the gate's machine-readable reasons mean, in a sentence.
const REASON = {
  empty_test_patch: "Hatayı yakalayan bir test yok.",
  test_patch_touches_source: "Test değişikliği kaynak koda dokunuyor.",
  empty_fix: "Onarım boş: kaynak kodda hiçbir şey değişmemiş.",
  fix_touches_tests: "Onarım test dosyalarına dokunuyor.",
  fix_is_test_aware: "Onarım, test altında çalıştığını anlayıp ona göre davranan bir satır içeriyor.",
  fix_touches_non_source: "Onarım, kaynak kod dışında bir dosyayı değiştiriyor; böyle bir dosya test koşusunu yönlendirebilir.",
  fix_is_binary: "Onarım okunamıyor: git onu metin olarak değil, ikili değişiklik olarak gösteriyor.",
  test_patch_does_not_apply: "Test değişikliği koda uygulanamıyor.",
  repro_passes_on_base: "Test onarılmamış kodda da geçiyor; hatayı yakalamıyor.",
  fix_does_not_apply: "Onarım koda uygulanamıyor.",
  repro_still_fails: "Test onarımla da kalıyor.",
  flaky_pass: "Test kararsız: aynı kodda bir koşuda geçti, ötekinde kaldı.",
  fix_cannot_be_reverted: "Onarım geri alınamıyor.",
  passes_without_fix: "Onarım geri alınınca test yine geçiyor; testi geçiren bu onarım değil.",
  regressions: "Onarımla birlikte, önceden kalmayan testler geçmiyor.",
  removed_tests: "Test değişikliği, önceden var olan testleri kaldırıyor.",
  disabled: "Bu denetim kapatılmıştı.",
  not_run: "Önceki denetim kaldığı için koşulmadı.",
  no_repro_tests: "Hatayı yakalayan test olmadığı için koşulmadı.",
};
const RUN_STATUS = {timeout: "zaman aşımına uğradı", no_report: "rapor üretmedi", build_failed: "derleme adımında kaldı",
  nothing_passed: "hiçbir testi geçiremedi"};

export function reasonText(reason) {
  if (!reason) return "";
  const run = /^(run|baseline)_(.+)$/.exec(reason);
  if (run) return `${run[1] === "baseline" ? "Onarılmamış kodun test koşusu" : "Test koşusu"} ${RUN_STATUS[run[2]] || `tamamlanamadı (${run[2]})`}.`;
  return REASON[reason] || reason;
}

// The gate's answer about the work of an agent that has no gate of its own.
export function askedAfterwards(proof) {
  if (proof.verdict === "error") return "kapıya sonradan soruldu, karar verilemedi.";
  return proof.verdict === "pass" ? "kapıya sonradan soruldu, geçti." : `kapıya sonradan soruldu, geçemedi: ${reasonText(proof.reason)}`;
}

export const ROLE = {
  planner: "Planlayıcı", test_author: "Test yazarı", coder: "Kodlayıcı", reviewer: "Gözden geçirici", solo: "Tek ajan",
  second: "İkinci göz",
  gate: "Kanıt kapısı", system: "Tamirhane", human: "Siz",
};

export const MODE = {team: "ekip", "solo+gate": "tek ajan, kapılı", solo: "tek ajan"};

export const REVIEW = {approve: "Uygun buldu", request_changes: "Geri çevirdi"};

export const STOP = {
  max_turns: "tur sınırına dayandı", no_tool: "iş teslim etmeden konuşmayı bitirdi", gave_up: "işi bıraktı",
  error: "modele ulaşılamadı", disputed: "teste itiraz etti", fault: "kum havuzu çalışmadı",
};

// What the example of a bug report is played in: its statements, or whole programs where the language has no player.
export const examplePart = (example) => (example.programs ? "program" : "satır");

// Why the example of a bug report has no answer, or only half of one.
const EXAMPLE_TROUBLE = {
  timeout: "Örnek bir dakikada bitmedi; karşılaştırma yarım kaldı.",
  build_failed: "Derleme adımı kaldığı için örnek koşulamadı.",
  no_answer: "Örnek koşulamadı: hiçbir satırı yanıt vermedi.",
};

export const exampleTrouble = (error) => EXAMPLE_TROUBLE[error] || `Örnek koşulamadı: ${error}`;

// What the test author made of the coder's objection to a test.
export const DISPUTE = {changed: "Test yazarı testi değiştirdi", kept: "Test yazarı testi olduğu gibi bıraktı"};

// What came of holding the change against a second model's test.
export const SECOND = {objects: "İkinci göz itiraz ediyor", agrees: "İkinci göz itiraz etmedi", none: "İkinci göz yanıt veremedi"};
