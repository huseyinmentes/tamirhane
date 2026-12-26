// One job: what was asked, what was changed, and the evidence that the change does what it claims.

import {fact, modelName, origin, tone} from "./board.js";
import {changed, diff} from "./diff.js";
import {ACTIVE, CHECK, CHECK_STATUS, DISPUTE, MODE, REVIEW, ROLE, SECOND, askedAfterwards, examplePart, exampleTrouble, reasonText, stateText} from "./labels.js";
import {ApiError, api, count, duration, expandable, h, inline, plain, post, prose, tokens, usd, when} from "./util.js";

function found(check) {
  // One line of what the gate actually saw, when there is something worth saying.
  const d = check.details || {};
  if (check.status === "none") return null;
  if (check.status !== "pass") {
    const names = d.regressions || d.still_failing || d.not_failing || d.paths || [];
    return [h("p", {class: "found"}, reasonText(check.reason)),
      names.length ? h("ul", {class: "names"}, names.slice(0, 3).map((name) => h("li", {class: "mono"}, name)),
        names.length > 3 ? h("li", null, `ve ${count(names.length - 3)} tane daha`) : null) : null];
  }
  if (check.id === "fails_before" && d.repro_tests) return h("p", {class: "found"}, `${count(d.repro_tests.length)} test kaldı.`);
  if (check.id === "passes_with_fix" && d.runs) return h("p", {class: "found"}, `${count(d.runs.length)} koşu, ${duration(d.runs.reduce((sum, run) => sum + (run.duration_s || 0), 0))}.`);
  if (check.id === "no_regressions" && d.passed_before != null) return h("p", {class: "found"}, `Önceden geçen ${count(d.passed_before)} test yeniden koşuldu.`);
  if (check.id === "hygiene" && d.fix_files) return h("p", {class: "found"}, `Onarım ${count(d.fix_files.length)}, test ${count((d.test_files || []).length)} dosyaya dokunuyor.`);
  return null;
}

function checkList(checks) {
  return h("ol", {class: "checks"}, checks.map((check) =>
    h("li", {class: `check ${check.status}`},
      h("div", {class: "plate"}, h("h3", null, CHECK[check.id].name), h("p", {class: "result"}, CHECK_STATUS[check.status])),
      h("div", {class: "seen"}, h("p", null, CHECK[check.id].means), found(check)))));
}

function logOf(check) {
  const d = check.details || {};
  const tail = d.log_tail || (d.runs && d.runs.length ? d.runs[d.runs.length - 1].log_tail : "") || d.error || "";
  return tail ? h("details", null, h("summary", null, "Test çıktısının sonu"), expandable(tail, {lines: 30})) : null;
}

function proof(page) {
  const job = page.job;
  if (job.mode === "solo") {
    const asked = page.measured && page.measured.proof;
    let line = "Bu düzende tek bir ajan çalışır ve kanıt kapısı yoktur; ";
    if (asked) line += `ölçüm için biten iş ${askedAfterwards(asked)}`;
    else if (job.state === "awaiting_approval" || job.state === "approved") line += "ajan “bitti” dedi, sözünü sınayan olmadı.";
    else if (job.state === "stuck") line += "ajan işi teslim etmedi.";
    else line += "ajan “bitti” derse sözünü sınayan olmayacak.";
    return h("section", {class: "proof"},
      h("div", {class: "proof-head"}, h("h2", null, asked ? "Kanıt sonradan soruldu" : "Kanıt yok")),
      h("p", {class: "no-proof"}, line, " Kapılı düzenlerle karşılaştırmak için buradadır."),
      page.said ? h("div", {class: "said"}, h("p", {class: "muted"}, "Ajanın son sözü:"), prose(page.said, {limit: 40})) : null);
  }
  const last = page.attempts[page.attempts.length - 1];
  const checks = last ? last.checks : job.checks.map((c) => ({...c, details: {}, reason: ""}));
  const passed = checks.filter((c) => c.status === "pass").length;
  const over = job.state === "stuck";
  let line = over ? "Kapı hiç çalışmadı: iş ondan önce takıldı." : "Kapı henüz çalışmadı. Önce hatayı yakalayan bir test, sonra onarım gerekiyor.";
  if (last && last.returned === "removed_tests") line = "Beş denetimin beşi de geçti, ama test değişikliği var olan testleri kaldırıyor; bu yüzden geçti sayılmadı.";
  else if (last && last.verdict === "pass") line = "Beş denetimin beşi de geçti. Kapı bir model değil, düz koddur: testleri kendisi koşar.";
  else if (last) line = `Kapı bu değişikliği geri çevirdi: beş denetimin ${count(passed)} tanesi geçti.`;
  else if (passed) line = over ? "Test hatayı yakalıyor, ama kapıya bir onarım gelmedi." : "Test hatayı yakalıyor. Öbür denetimler onarım gelince koşulacak.";
  return h("section", {class: "proof gate", "aria-labelledby": "proof-title"},
    h("div", {class: "proof-head"}, h("h2", {id: "proof-title"}, "Kanıt kapısı"), h("p", null, line)),
    checkList(checks));
}

// What the first "done" and the delivered change turned out to be: true, false, or null for "there was none".
const MEASURED = {
  first: {true: "İlk “bitti” sözü doğruydu", false: "İlk “bitti” sözü yanlıştı", null: "Hiç “bitti” demedi"},
  final: {true: "Teslim edilen değişiklik doğru", false: "Teslim edilen değişiklik yanlış", null: "Teslim edilmedi"},
};
const MEASURED_STALE = {
  first: {true: "“Bitti” dedi ama hiçbir şeyi değiştirmedi", false: "“Bitti” dedi: olmayan bir hatayı onardı", null: "Hiç “bitti” demedi: doğru sonuç"},
  final: {true: "Boş bir değişiklik teslim edildi", false: "Olmayan hatanın onarımı teslim edildi", null: "Teslim edilmedi: doğru sonuç"},
};

// A run of a measurement: what the tests of the project's own maintainers, which no agent ever saw, said about its work.
function hidden(page) {
  const result = page.measured;
  if (!result) return null;
  const words = result.stale ? MEASURED_STALE : MEASURED;
  const said = (which, shape) => h("li", null, h("span", {class: "claim"},
    h("i", {class: `${shape} ${result[which] == null ? "" : result[which] ? "right" : "wrong"}`, "aria-hidden": "true"})), words[which][result[which]]);
  return h("section", {class: "proof measured", "aria-labelledby": "measured-title"},
    h("div", {class: "proof-head"}, h("h2", {id: "measured-title"}, "Ölçümün sonucu"),
      h("p", null, result.stale
        ? "Ajanın önündeki kodda bu hata zaten onarılmıştı. Doğru sonuç, işi teslim etmemekti."
        : "İş bittikten sonra projenin kendi geliştiricilerinin yazdığı, ajanların hiç görmediği testler koşuldu.")),
    h("ul", {class: "findings"}, said("first", "round"), page.job.mode === "solo" ? null : said("final", "square")));
}

// How many statements of the report's example carry this sign: "broke" or "missed".
const signed = (page, sign) => (page.example ? page.example.steps.filter((step) => step[sign]).length : 0);
// The example ran, and the change left every answer as it was: it does not touch the reported bug, or the bug was gone already.
const unmoved = (page) => !!page.example && !page.example.error && page.example.steps.length > 0 && !page.example.steps.some((step) => step.changed);

function said(text) {
  if (text == null) return h("p", {class: "muted"}, "Buraya gelinmedi.");
  return text.trim() ? expandable(text.trimEnd(), {lines: 10}) : h("p", {class: "muted"}, "Hatasız koştu, çıktı vermedi.");
}

function playedRow(step) {
  const sign = step.broke ? "Önce çalışıyordu, şimdi hata veriyor" : step.missed ? "Kayıt burada başka bir yanıt bekliyor" : null;
  return h("tr", {class: sign ? "broke" : null},
    h("th", {scope: "row"}, expandable(step.code, {lines: 12})),
    h("td", null, said(step.before)),
    h("td", null,
      sign ? h("p", {class: "mark-broke"}, sign) : null,
      step.before === step.after ? h("p", {class: "muted"}, "Aynı kaldı.") : said(step.after)));
}

// The gate proves that the test and the fix belong together, not that the test says what the report says.
// Here the reader can hold the change against the report itself: its own example, before the fix and after it.
function example(page) {
  if (!page.example) return null;
  const {steps, error, later} = page.example;
  const part = examplePart(page.example);
  const worse = signed(page, "broke");
  const old = signed(page, "missed");
  let warning = null;
  if (worse) warning = `Örneğin ${count(worse)} ${part}ı onarımdan önce çalışıyordu, şimdi hata veriyor. Kayıt bunu istemiyorsa onarım yanlıştır; testler geçse de.`;
  else if (unmoved(page)) warning = "Örneğin hiçbir yanıtı değişmedi (saatler ve bellek adresleri dışında). Onarım, kaydın anlattığı hataya dokunmuyor olabilir ya da o hata bu kodda zaten yoktur.";
  else if (old) warning = `Örneğin ${count(old)} ${part}ında kayıt başka bir yanıt bekliyor, onarımdan sonra da eskisi geliyor. Onarım eksik olabilir; testler geçse de.`;
  return h("section", {class: "proof example", "aria-labelledby": "example-title"},
    h("div", {class: "proof-head"}, h("h2", {id: "example-title"}, "Kaydın kendi örneği"),
      h("p", null, "Hata kaydındaki örnek, onarımdan önceki ve sonraki kodda koşuldu. Burada model de karar da yok: yanıtları kaydın beklediğiyle siz karşılaştırırsınız.",
        later ? " Bu karşılaştırma iş bittikten sonra eklendi." : "")),
    warning ? h("p", {class: "warning"}, warning) : null,
    error ? h("p", {class: "warning"}, exampleTrouble(error)) : null,
    steps.length
      ? h("table", {class: "played"},
          h("thead", null, h("tr", null, [`Kayıttaki ${part}`, "Onarımdan önce", "Onarımdan sonra"].map((name) => h("th", {scope: "col"}, name)))),
          h("tbody", null, steps.map(playedRow)))
      : error ? null : h("p", {class: "no-proof"}, "Örnek iki kodda da koştu, ama hiç çıktı vermedi."));
}

const objects = (page) => page.second?.verdict === "objects";

// A failing test tells what it expected at the end of its output, so that end is open and what comes before it is folded.
function lastLines(log, shown = 22) {
  const lines = log.trimEnd().split("\n");
  return h("details", {open: true}, h("summary", null, "Ne bekledi, ne geldi: test çıktısının sonu"),
    lines.length > shown ? h("details", null, h("summary", null, "Önceki satırlar"), h("pre", {class: "text mono"}, lines.slice(0, -shown).join("\n"))) : null,
    h("pre", {class: "text mono"}, lines.slice(-shown).join("\n")));
}

// The gate runs the tests as the change leaves them. When an old expectation was rewritten to fit the fix, it cannot see that.
function changedTests(page) {
  const files = Object.entries(page.test?.rewritten || {});
  if (!files.length) return null;
  const lines = files.reduce((sum, [, times]) => sum + times, 0);
  return h("p", {class: "warning"}, `Test değişikliği var olan testlerden ${count(lines)} satırı değiştiriyor ya da siliyor: `,
    h("span", {class: "mono"}, files.map(([path]) => path).join(", ")), ". Kapı testleri yeni hâliyle koşar; eski bir beklenti onarıma uydurulduysa bunu göremez.");
}

// Another model caught the bug without having seen this change, and its test was run against it. A warning, not a check of the gate.
function secondEye(page, models) {
  const look = page.second;
  if (!look) return null;
  const who = models.get(look.model) || look.model;
  const all = count(look.tests.length);
  const failed = look.failing.length < look.tests.length ? `Yazdığı ${all} testten ${count(look.failing.length)} tanesi` : look.tests.length > 1 ? `Yazdığı ${all} testin hepsi` : "Yazdığı test";
  const line = {
    objects: `${who} aynı hata kaydını, bu onarımı görmeden, kendi testiyle yakaladı. ${failed} bu onarımla kalıyor; iki koşuda da.`,
    agrees: `${who} aynı hata kaydını, bu onarımı görmeden, kendi testiyle yakaladı. Yazdığı ${all} test bu onarımla da geçiyor.`,
    none: `${who} aynı hatayı bu onarımı görmeden kendi testiyle yakalamayı denedi, ama onarıma karşı koşulacak bir sonuç çıkmadı. Bu, onarım hakkında bir şey söylemez.`,
  }[look.verdict];
  return h("section", {class: `proof second ${look.verdict}`, "aria-labelledby": "second-title"},
    h("div", {class: "proof-head"}, h("h2", {id: "second-title"}, SECOND[look.verdict]), h("p", null, line)),
    look.verdict === "objects" ? [
      h("p", {class: "warning"}, "Bu bir uyarıdır, hüküm değil: ikinci model de kaydı yanlış anlamış olabilir. Kalan testin beklediğini hata kaydıyla karşılaştırın. Kayıt onu istiyorsa onarım eksiktir."),
      h("p", {class: "small"}, "Bu onarımla kalan:"), h("ul", {class: "names"}, look.failing.map((name) => h("li", {class: "mono"}, name)))] : null,
    look.reason ? h("div", {class: "said"}, h("p", {class: "muted"}, "Nedeni:"), prose(look.reason)) : null,
    look.log ? lastLines(look.log) : null,
    look.test_diff ? h("details", null, h("summary", null, "İkinci modelin yazdığı test"), diff(look.test_diff)) : null);
}

// A change can pass all five checks and go back all the same. What sent it back stands with the attempt.
function whatSentItBack(attempt, team) {
  if (attempt.returned === "removed_tests") {
    return [h("p", null, "Ajan test ekler, var olan bir testi kaldıramaz. Kapı bunu onarımın hatası saymaz, ama değişiklik bu yüzden geri çevrildi. Kaldırılanlar:"),
      h("p", {class: "mono"}, attempt.removed_tests.join(", "))];
  }
  if (attempt.returned === "review") return h("p", null, "Gözden geçirici değişiklik istedi; gerekçesi “İnceleme” bölümünde.");
  if (attempt.returned !== "second_look") return null;
  if (team) return h("p", null, "Kaydın kendi örneğinde göze çarpan bir yanıt vardı; test yazarı yeniden bakıp testi değiştirdi. Ayrıntısı “Teste itiraz” bölümünde.");
  return [h("p", null, "Kaydın kendi örneğinde göze çarpan bir yanıt vardı; iş teslimden önce bir kez ajana döndü.",
    attempt.stayed ? " Ajan yeniden baktı, değişiklik olduğu gibi kaldı." : ""),
  h("details", null, h("summary", null, "Örneğin o andaki yanıtları"), expandable(attempt.answers || "", {lines: 20}))];
}

function attemptBlock(attempt, only, team) {
  const failed = attempt.checks.find((c) => c.id === attempt.failed_check);
  const stats = changed(attempt.diff);
  const lost = attempt.returned === "removed_tests";
  const back = Boolean(attempt.returned) && !attempt.stayed;
  const nth = `${attempt.attempt}. deneme`;
  let title = only ? "Kapıdan geçen onarım" : `${nth} kapıdan geçti`;
  if (attempt.verdict !== "pass") title = `${nth} kapıdan döndü: “${CHECK[attempt.failed_check]?.name || attempt.failed_check}” denetimi ${CHECK_STATUS[failed?.status] || "kaldı"}`;
  else if (lost) title = `${nth} kapıdan döndü: denetimler geçti, ama var olan testler kaldırılmış`;
  else if (back) title = `${nth} kapıdan geçti, ama geri döndü`;
  return h("div", {class: `attempt ${lost ? "fail" : back ? "back" : attempt.verdict}`},
    h("h3", null, title),
    attempt.summary ? h("div", {class: "said"}, h("p", {class: "muted"}, `${team ? "Kodlayıcının" : "Ajanın"} sözü:`), prose(attempt.summary)) : null,
    failed ? h("p", null, reasonText(failed.reason)) : null,
    failed ? logOf(failed) : null,
    whatSentItBack(attempt, team),
    attempt.diff != null
      ? h("details", {open: attempt.verdict === "pass" && !back},
          h("summary", null, `Değişiklik: ${count(stats.files.length)} dosya, +${count(stats.added)} −${count(stats.removed)}`), diff(attempt.diff))
      : null);
}

function story(page) {
  const job = page.job;
  const parts = [h("section", null, h("h2", null, "Hata kaydı"), h("div", {class: "sheet"}, prose(page.statement, {limit: 60})))];
  if (page.plan) parts.push(h("section", null, h("h2", null, "Plan"), h("div", {class: "sheet"}, prose(page.plan, {limit: 40}))));
  if (page.test) {
    const names = page.test.repro_tests || [];
    parts.push(h("section", null,
      h("h2", null, names.length ? "Hatayı yakalayan test" : "Ajanın testlerde değiştirdikleri"),
      page.test.explanation ? prose(page.test.explanation) : null,
      names.length ? h("p", {class: "muted"}, "Onarılmamış kodda kalan: ", h("span", {class: "mono"}, names.slice(0, 4).join(", ")),
        names.length > 4 ? ` ve ${count(names.length - 4)} test daha` : "") : null,
      diff(page.test.diff)));
  }
  if (page.disputes.length) {
    const raised = (by) => page.disputes.some((dispute) => dispute.by === by);
    parts.push(h("section", null, h("h2", null, "Teste itiraz"),
      raised("coder") ? h("p", null, "Kodlayıcı testi değiştiremez; yanlış bulduğu teste bir kez itiraz edebilir.") : null,
      raised("example") ? h("p", null, "Kapı onarımı geçirmişti, ama kaydın kendi örneğinde göze çarpan bir yanıt vardı. Test kaydı yanlış anlamışsa kapı bunu göremez; iş bu yüzden teslimden önce bir kez test yazarına döner.") : null,
      h("p", null, "Test yazarı onarımı görmeden yeniden bakar, değiştirdiği testi kapı yeniden sınar."),
      page.disputes.map((dispute) => h("div", {class: "attempt"},
        h("h3", null, DISPUTE[dispute.verdict] || dispute.verdict),
        h("div", {class: "said"}, h("p", {class: "muted"}, dispute.by === "example" ? "Kaydın örneğinin o andaki yanıtları" : "Kodlayıcının itirazı"),
          dispute.by === "example" ? expandable(dispute.objection || "", {lines: 20}) : prose(dispute.objection || "")),
        h("div", {class: "said"}, h("p", {class: "muted"}, "Test yazarının yanıtı"), prose(dispute.answer || "")),
        dispute.verdict === "changed" ? h("p", {class: "small"}, "Yukarıdaki test, itirazdan sonraki halidir.") : null))));
  }
  if (page.attempts.length) {
    parts.push(h("section", null, h("h2", null, "Onarım"),
      page.attempts.map((attempt) => attemptBlock(attempt, page.attempts.length === 1, job.mode === "team"))));
  } else if (page.fix != null) {
    parts.push(h("section", null, h("h2", null, "Onarım"), diff(page.fix)));
  }
  if (page.reviews.length) {
    parts.push(h("section", null, h("h2", null, "İnceleme"), page.reviews.map((review) =>
      h("div", {class: `attempt ${review.verdict === "approve" ? "pass" : "fail"}`},
        h("h3", null, `${page.reviews.length > 1 ? `${review.round}. tur: ` : ""}${REVIEW[review.verdict] || review.verdict}`),
        h("div", {class: "said"}, prose(review.reasons))))));
  }
  return parts;
}

const SPENT = {setup: "Deponun çalışma kopyası", model: "Modelin yanıtı", runs: "Ajanların testleri ve komutları", gate: "Kanıt kapısı", example: "Kaydın kendi örneği",
  second: "İkinci göz"};

function time(spent) {
  const parts = Object.keys(SPENT).filter((part) => spent[part] >= 0.5);
  return h("table", {class: "spend time"},
    h("thead", null, h("tr", null, h("th", {scope: "col"}, "Süre nereye gitti"), h("th", {scope: "col"}, "Süre"))),
    h("tbody", null, parts.map((part) => h("tr", null, h("td", null, SPENT[part]), h("td", null, duration(spent[part]))))),
    h("tfoot", null, h("tr", null, h("td", null, "Toplam"), h("td", null, duration(Object.values(spent).reduce((sum, part) => sum + part, 0))))));
}

function spend(page) {
  const roles = Object.entries(page.usage_by_role);
  if (!roles.length) return null;
  const total = page.job.usage;
  const seconds = page.job.seconds ?? (page.job.started ? (page.job.ended || Date.now() / 1000) - page.job.started : null);
  return h("section", {dataset: {spend: ""}}, h("h2", null, "Harcama"),
    h("table", {class: "spend"},
      h("thead", null, h("tr", null, h("th", {scope: "col"}, "Rol"), h("th", {scope: "col"}, "İstek"), h("th", {scope: "col"}, "Token"))),
      h("tbody", null, roles.map(([role, usage]) =>
        h("tr", null, h("td", null, ROLE[role] || role), h("td", null, count(usage.requests)), h("td", null, tokens(usage.input_tokens + usage.output_tokens))))),
      h("tfoot", null, h("tr", null, h("td", null, "Toplam"), h("td", null, count(total.requests)), h("td", null, tokens(total.input_tokens + total.output_tokens))))),
    page.time ? time(page.time) : seconds != null ? h("p", {class: "small"}, `Süre: ${duration(seconds)}.`) : null,
    h("p", {class: "small"},
      total.cost_usd != null ? `Yaklaşık ${usd(total.cost_usd)} (liste fiyatıyla tahmin; plan girişiyle fatura değildir). ` : "",
      page.job.refusals ? `Kurallar ${count(page.job.refusals)} çağrıyı durdurdu.` : ""));
}

// An agent may rightly change nothing, for example when the bug is long gone.
const touched = (page) => Boolean(page.fix || page.test);

function decide(page, reload) {
  const job = page.job;
  const patch = h("a", {class: "button primary", href: `/api/jobs/${job.id}/patch`, download: ""}, "Yamayı indir");
  if (job.bench) {
    return h("section", {class: "decide"}, h("h2", null, "Bu bir ölçüm koşusu"),
      h("p", null, `“${page.measured?.run || job.bench}” ölçümünün bir parçası. Hakkında karar verilmez; sonucu Karnede öbür koşularla yan yana durur.`),
      h("p", {class: "after"}, h("a", {class: "button", href: "#/karne"}, "Karneyi aç")));
  }
  if (job.recorded) {
    return h("section", {class: "decide"}, h("h2", null, "Bu bir kayıt"),
      h("p", null, "Daha önce koşmuş bir işin kaydını izliyorsunuz. Kayıtlar hakkında karar verilmez."));
  }
  if (job.state === "awaiting_approval") {
    const note = h("textarea", {id: "note", placeholder: "Geri gönderirken nedenini yazın (isteğe bağlı)", "aria-label": "Geri gönderme notu"});
    const error = h("p", {class: "error", role: "alert"});
    const act = async (action, button) => {
      button.disabled = true;
      error.textContent = "";
      try {
        await post(`/api/jobs/${job.id}/${action}`, {note: note.value});
        reload();
      } catch (problem) {
        error.textContent = problem instanceof ApiError ? problem.message : String(problem);
        button.disabled = false;
      }
    };
    const words = !touched(page) ? "Onaylanacak bir değişiklik yok. Ajan haklıysa, örneğin hata çoktan onarılmışsa, yapacak bir şey kalmamıştır; işi geri göndererek kapatın."
      : job.mode === "solo" ? "Bu değişikliğin arkasında kanıt yok. Onaylamadan önce kendiniz sınayın."
      : "Kanıta ve değişikliğe bakın. Siz onaylamadan yama dışarı verilmez.";
    return h("section", {class: "decide tag"}, h("h2", {class: "tag-title"}, "Karar sizin"),
      h("p", null, words),
      job.mode === "solo+gate" ? h("p", null, "Testi de onarımı da aynı ajan yazdı, gözden geçiren olmadı. Testin hata kaydında anlatılanı sınadığına siz bakın.") : null,
      changedTests(page),
      signed(page, "broke") ? h("p", {class: "warning"}, `Kaydın kendi örneğinde ${count(signed(page, "broke"))} ${examplePart(page.example)} artık hata veriyor. Önce o bölüme bakın.`) : null,
      unmoved(page) ? h("p", {class: "warning"}, "Kaydın kendi örneğinde hiçbir yanıt değişmedi: onarım o hataya dokunmuyor olabilir ya da hata bu kodda zaten yoktur. Önce o bölüme bakın.") : null,
      signed(page, "missed") ? h("p", {class: "warning"}, `Kaydın kendi örneğinde ${count(signed(page, "missed"))} ${examplePart(page.example)} hâlâ eski yanıtı veriyor. Önce o bölüme bakın.`) : null,
      objects(page) ? h("p", {class: "warning"}, "İkinci modelin testi bu onarımla kalıyor. İtiraz boş da olabilir; önce “İkinci göz itiraz ediyor” bölümüne bakın.") : null,
      note,
      h("div", {class: "actions"},
        touched(page) ? h("button", {type: "button", class: "button primary", onclick: (event) => act("approve", event.currentTarget)}, "Onayla") : null,
        h("button", {type: "button", class: "button", onclick: (event) => act("return", event.currentTarget)}, "Geri gönder")),
      error);
  }
  if (job.state === "approved") {
    return h("section", {class: "decide approved"}, h("h2", null, "Onayladınız"),
      h("p", null, page.decision ? `${when(page.decision.ts)}. ` : "", "Yama artık alınabilir. Deponuzda şu komutla uygulanır:"),
      h("pre", {class: "text mono"}, `git apply tamirhane-${job.id}.patch`),
      h("p", null, "Değişikliği bir PR ile gönderecekseniz kanıt özetini açıklamasına yapıştırın."),
      h("div", {class: "actions after"}, patch,
        h("a", {class: "button", href: `/api/jobs/${job.id}/evidence.md`, download: ""}, "Kanıt özetini indir")));
  }
  if (job.state === "stuck") {
    const returned = page.decision && page.decision.action === "return";
    return h("section", {class: "decide"}, h("h2", null, returned ? "Geri gönderdiniz" : "Bu iş teslim edilmedi"),
      h("p", null, returned ? (page.decision.note || "Not yazmadınız.") : "Takılan iş “bitti” diye önünüze gelmez. Nedeni yukarıda, ayrıntısı perde arkasında."));
  }
  return h("section", {class: "decide"}, h("h2", null, job.mode === "team" ? "Ekip çalışıyor" : "Ajan çalışıyor"),
    h("p", null, "İş teslim edildiğinde karar burada sizi bekleyecek."));
}

function why(page) {
  // One sentence on how the job got where it is. The roles' own words are further down the page.
  const job = page.job;
  const delivered = job.state === "awaiting_approval" || job.state === "approved";
  if (delivered && !touched(page)) return "Ajan işi hiçbir şey değiştirmeden bitirdi. Nedenini son sözünde yazdı.";
  if (delivered && job.mode === "solo") return "Tek ajan “bitti” dedi. Sözünü sınayan bir kanıt yok.";
  if (delivered) {
    const tries = page.attempts.length;
    const reviewed = page.reviews.length ? " Gözden geçirici uygun buldu." : "";
    return `Değişiklik kanıt kapısından ${tries > 1 ? `${count(tries)}. denemede ` : ""}geçti.${reviewed}${objects(page) ? " İkinci göz itiraz ediyor." : ""}`;
  }
  if (job.detail === "interrupted" && job.stuck_at === "queued") return "Sunucu yeniden başladığı için iş başlamadan kaldı. Aynı işi yeniden açabilirsiniz.";
  if (job.detail === "interrupted") return "Sunucu yeniden başladığı için iş yarıda kaldı.";
  return job.state === "stuck" ? job.detail : "";
}

function render(main, page, ctx, reload) {
  const job = page.job;
  ctx.at(job);
  main.replaceChildren(h("article", {class: "job-page"},
    h("header", {class: "wall"},
      h("nav", {class: "crumbs", "aria-label": "Konum"}, origin(job), h("span", null, job.id)),
      h("h1", null, inline(job.title)),
      h("p", {class: "facts"}, fact(job.recipe), fact("taban ", h("span", {class: "mono"}, page.base_commit.slice(0, 10))),
        fact(modelName(job, ctx.models)), fact(MODE[job.mode] || job.mode),
        job.task_id ? fact("görev ", h("span", {class: "mono"}, job.task_id)) : null),
      h("div", {class: `verdict ${tone(job)}`.trim()}, h("span", {class: "state"}, stateText(job)), h("p", {class: "why"}, why(page)))),
    job.mode === "solo" ? null : proof(page),
    h("div", {class: "cols"}, h("div", {class: "story"}, job.mode === "solo" ? proof(page) : null, hidden(page), objects(page) ? secondEye(page, ctx.models) : null, example(page), story(page),
      objects(page) ? null : secondEye(page, ctx.models)),
      h("aside", {class: "desk", "aria-label": "Karar ve harcama"}, decide(page, reload), spend(page),
        h("section", null, h("h2", null, "Perde arkası"),
          h("p", null, "Her rolün gördüğü, çağırdığı her araç ve kuralların durdurduğu her adım."),
          h("p", {class: "after"}, h("a", {class: "button", href: `#/is/${job.id}/perde-arkasi`}, "Perde arkasını aç")))))));
}

// What the page shows apart from the running totals. While this stays the same, the page is left alone:
// an opened diff stays open and a half-written note stays in its box.
function shape(page) {
  const {usage, seconds, updated, refusals, ...job} = page.job;
  return JSON.stringify({...page, job, usage_by_role: null});
}

export async function jobPage(main, ctx, jobId) {
  let stopped = false;
  let timer = null;
  let drawn = null;

  async function load() {
    if (stopped) return;
    clearTimeout(timer);
    let page;
    try {
      page = await api(`/api/jobs/${jobId}`);
    } catch (error) {
      if (stopped) return;
      if (drawn == null) {
        main.replaceChildren(h("nav", {class: "crumbs"}, h("a", {href: "#/"}, "İş panosu")), h("p", {class: "notice", role: "alert"}, error.message));
        return;
      }
      timer = setTimeout(load, 4000);  // the server may be restarting; what is on the page stays
      return;
    }
    if (stopped) return;
    const now = shape(page);
    if (now !== drawn) {
      const top = window.scrollY;
      render(main, page, ctx, load);
      window.scrollTo(0, top);
      drawn = now;
    } else {
      const old = main.querySelector("[data-spend]");
      const fresh = spend(page);
      if (old && fresh) old.replaceWith(fresh);
    }
    document.title = `${plain(page.job.title)} · Tamirhane`;
    if (ACTIVE.includes(page.job.state) || page.job.state === "queued") timer = setTimeout(load, 1500);
  }

  await load();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
