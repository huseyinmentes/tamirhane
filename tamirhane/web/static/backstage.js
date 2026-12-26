// Behind the scenes of one job: what every role was shown, every tool it called, every call the rules stopped.

import {origin, strip} from "./board.js";
import {diff} from "./diff.js";
import {ACTIVE, CHECK, CHECK_IDS, DELIVERED, DISPUTE, REVIEW, ROLE, SECOND, STATE_TEXT, STATION_NAME, STOP, examplePart, forShow, reasonText} from "./labels.js";
import {api, clip, count, duration, expandable, h, inline, plain, stopwatch, tokens} from "./util.js";

const FILTERS = [
  ["all", "Hepsi"], ["planner", "Planlayıcı"], ["test_author", "Test yazarı"], ["coder", "Kodlayıcı"],
  ["reviewer", "Gözden geçirici"], ["second", "İkinci göz"], ["gate", "Kanıt kapısı"], ["refused", "Kuralın durdurdukları"],
];
const NOTE = {
  no_plan: "Plan çıkmadı. Plan kanıt değil öneridir; iş plansız sürüyor.",
  last_call: "Turları bitti. Yalnızca teslim araçları açıkken bir kez daha soruldu: biten iş teslim edilsin, bitmeyenin nedeni yazılsın.",
  removed_tests_unknown: "Test değişikliğinin var olan testleri kaldırıp kaldırmadığı belirlenemedi.",
  second_look: "Kapı geçti, ama kaydın kendi örneğinde göze çarpan bir yanıt var. İş, teslimden önce bir kez daha bakılması için geri verildi.",
};
const PATCH = {test: "Test değişikliği kayda geçti", first_fix: "Kodlayıcının ilk “bitti” dediği onarım kayda geçti", fix: "Kapıdan geçen onarım kayda geçti"};
const TERMINAL = ["submit_plan", "submit_test", "submit_fix", "submit_review", "submit_solo", "dispute_test", "give_up"];

function brief(args) {
  // The arguments of a call on one line: enough to see what was asked.
  return Object.entries(args || {}).map(([key, value]) => {
    const text = typeof value === "string" ? value : JSON.stringify(value);
    return `${key}: ${clip(text, 70)}`;
  }).join(", ");
}

function lazy(summary, build) {
  // Long content is only built when somebody opens it.
  const box = h("details", null, h("summary", null, summary));
  box.addEventListener("toggle", () => {
    if (box.open && box.childElementCount === 1) box.append(...[build()].flat(Infinity).filter(Boolean));
  });
  return box;
}

function row(event, start, classes, ...body) {
  return h("li", {class: [`r-${event.role}`, ...classes].filter(Boolean).join(" "), dataset: {role: event.role}},
    h("span", {class: "t"}, stopwatch(event.ts - start)),
    h("span", {class: "who"}, ROLE[event.role] || event.role),
    h("div", {class: "body"}, body));
}

class Stream {
  constructor(list, job, onCount) {
    this.list = list;
    this.forShow = forShow(job);
    this.onCount = onCount;
    this.reset();
    this.filter = "all";
  }

  reset() {
    this.list.replaceChildren();
    this.start = null;
    this.open = new Map();  // role -> the call that still waits for its hook and its result
    this.hooks = {allowed: 0, refused: []};
    this.usage = new Map();
    this.requests = 0;
  }

  show(item) {
    const role = item.dataset.role;
    item.hidden = !(this.filter === "all" || this.filter === role || (this.filter === "refused" && item.classList.contains("refused")));
  }

  setFilter(filter) {
    this.filter = filter;
    for (const item of this.list.children) this.show(item);
  }

  put(item) {
    this.show(item);
    this.list.append(item);
  }

  add(event) {
    if (this.start == null) this.start = event.ts;
    const data = event.data;
    const kind = event.kind;
    if (kind === "state") {
      if (data.to === "queued") return;
      const shown = data.to === "awaiting_approval" && this.forShow;  // nobody's decision was waited for
      const name = shown ? DELIVERED : ACTIVE.includes(data.to) ? STATION_NAME[data.to] : (STATE_TEXT[data.to] || data.to);
      const tone = shown ? null : {stuck: "bad", awaiting_approval: "yours", approved: "good"}[data.to];
      const item = h("li", {class: tone ? `station ${tone}` : "station", dataset: {role: "system"}},
        h("span", {class: "t"}, stopwatch(event.ts - this.start)),
        h("span", {class: "name"}, name, data.to === "stuck" && data.detail ? h("span", {class: "detail"}, ` ${data.detail}`) : null));
      this.put(item);
    } else if (kind === "prompt") {
      const lines = data.text.split("\n").length;
      this.put(row(event, this.start, ["given"], "Bu role verilen bağlamın tamamı: ", `${count(lines)} satır. `,
        lazy("Bağlamı aç", () => expandable(data.text, {lines: 400, mono: false}))));
    } else if (kind === "message") {
      this.put(row(event, this.start, [], expandable(data.text, {lines: 8, mono: false})));
    } else if (kind === "tool_call") {
      // The line itself opens the whole call: what was sent and what came back.
      const answer = h("span", {class: "answer"}, "yanıt bekleniyor");
      const line = [h("span", {class: "call"}, data.tool), " ", h("span", {class: "args"}, brief(data.args)), answer];
      const item = row(event, this.start, [TERMINAL.includes(data.tool) ? "handin" : null], lazy(line, () => [
        h("p", {class: "small"}, "Gönderilen:"), h("pre", {class: "text mono"}, JSON.stringify(data.args, null, 2)),
        item.result != null ? [h("p", {class: "small"}, "Dönen:"), expandable(item.result, {lines: 60})] : null]));
      item.answer = answer;
      this.open.set(event.role, item);
      this.put(item);
    } else if (kind === "hook") {
      const item = this.open.get(event.role);
      if (data.allowed) this.hooks.allowed += 1;
      else {
        this.hooks.refused.push({role: event.role, tool: data.tool, reason: data.reason, at: event.ts - this.start});
        if (item) {
          item.classList.add("refused");
          item.answer.before(h("strong", {class: "ruled"}, " Kural bu çağrıyı durdurdu. "));
          this.show(item);
        }
      }
      this.onCount();
    } else if (kind === "tool_result") {
      const item = this.open.get(event.role);
      if (!item) return;
      item.result = data.text || "";
      const first = item.result.trim().split("\n")[0];
      item.answer.textContent = clip(first, 200) || "(boş yanıt)";
      if (!data.ok && !item.classList.contains("refused")) item.classList.add("failed");
      this.open.delete(event.role);
    } else if (kind === "usage") {
      const sum = this.usage.get(event.role) || {input_tokens: 0, output_tokens: 0, requests: 0};
      for (const key of Object.keys(sum)) sum[key] += data[key] || 0;
      this.usage.set(event.role, sum);
      this.onCount();
    } else if (kind === "retry") {
      this.put(row(event, this.start, ["trouble"], `Model uç noktası bekletiyor (${data.status}). ${count(Math.round(data.wait_s || 0))} sn sonra yeniden denenecek.`));
    } else if (kind === "limit") {
      const used = data.utilization != null ? ` Kullanılan: %${Math.round(data.utilization * 100)}.` : "";
      this.put(row(event, this.start, ["trouble"], data.status === "rejected" ? `Plan sınırı doldu (${data.type}).` : `Plan sınırı uyarısı (${data.type}).${used}`));
    } else if (kind === "error") {
      this.put(row(event, this.start, ["trouble"], `Model uç noktası hata verdi (${data.status ?? "bağlantı"}). `,
        lazy("Hatanın metni", () => expandable(String(data.text || ""), {lines: 30}))));
    } else if (kind === "result") {
      const used = data.usage ? ` Bu turda ${count(data.usage.requests)} istek, ${tokens(data.usage.input_tokens + data.usage.output_tokens)} token.` : "";
      if (data.stop === "submitted") this.put(row(event, this.start, ["turn-end"], `Teslim etti.${used}`));
      else if (data.stop === "gave_up") this.put(row(event, this.start, ["turn-end", "trouble"], `İşi bıraktığını söyledi.${used}`));
      else if (data.stop === "disputed") this.put(row(event, this.start, ["turn-end"], `Teste itiraz etti. Testi kendisi değiştiremez; test yazarı yeniden bakacak.${used}`));
      else if (data.stop === "fault") this.put(row(event, this.start, ["turn-end", "trouble"], `Durduruldu: kum havuzu çalışmadı. Bu, ajanın değil kurulumun arızasıdır; iş sonuç sayılmaz.${used}`, data.error ? ` ${clip(data.error, 300)}` : ""));
      else this.put(row(event, this.start, ["turn-end", "trouble"], `Teslim etmeden durdu: ${STOP[data.stop] || data.stop}.${used}`, data.error ? ` ${clip(data.error, 200)}` : ""));
    } else if (kind === "gate" && data.stage === "repro") {
      const ok = data.check.status === "pass";
      this.put(row(event, this.start, [ok ? "gate-pass" : "gate-fail"], h("span", {class: "stamp"}, ok ? "TEST KABUL" : "TEST RET"),
        ok ? `Yeni test onarılmamış kodda kalıyor (${count((data.repro_tests || []).length)} test). Hatayı yakaladığı kanıtlandı.` : reasonText(data.check.reason)));
    } else if (kind === "gate") {
      const report = data.report;
      const gone = report.checks.flatMap((c) => c.details?.removed_by_test_patch || []);
      const ok = report.verdict === "pass" && !gone.length;
      const checks = CHECK_IDS.map((id) => report.checks.find((c) => c.id === id) || {id, status: "none"});
      const failed = report.checks.find((c) => c.status === "fail" || c.status === "error");
      this.put(row(event, this.start, [ok ? "gate-pass" : "gate-fail"], h("span", {class: "stamp"}, ok ? "GEÇTİ" : "RET"), strip(checks), " ",
        ok ? `Beş denetimin beşi de geçti (${duration(report.duration_s)}).`
          : gone.length && !failed ? `Beş denetimin beşi de geçti (${duration(report.duration_s)}), ama test değişikliği var olan ${count(gone.length)} testi kaldırıyor; bu yüzden geçti sayılmadı.`
          : `“${CHECK[failed?.id]?.name || "?"}” denetimi geçmedi (${duration(report.duration_s)}). ${reasonText(failed?.reason)}`,
        data.attempt > 1 ? ` ${data.attempt}. deneme.` : ""));
    } else if (kind === "second_gate") {
      const ok = data.report.verdict === "pass";
      const failed = data.report.checks.find((c) => c.status === "fail" || c.status === "error");
      this.put(row(event, this.start, [], ok ? `Kendi testi ve kendi onarımı kapıdan geçti (${duration(data.report.duration_s)}). Testi şimdi teslim edilecek onarıma karşı koşulacak; onarımı atılır.`
        : `Kendi testi ve kendi onarımı kapıdan döndü: “${CHECK[failed?.id]?.name || "?"}” (${duration(data.report.duration_s)}). ${reasonText(failed?.reason)}`));
    } else if (kind === "second_eye") {
      this.put(row(event, this.start, [data.verdict === "objects" ? "gate-fail" : data.verdict === "agrees" ? "gate-pass" : "trouble"],
        h("strong", null, `${SECOND[data.verdict]}. `), data.verdict === "none" ? data.reason : "Ayrıntısı kanıt sayfasında."));
    } else if (kind === "patch") {
      const what = data.kind === "test" && data.revised ? "İtirazdan sonra düzeltilen test kayda geçti" : PATCH[data.kind] || data.kind;
      this.put(row(event, this.start, [], `${what}. `, lazy("Değişikliği aç", () => diff(data.diff))));
    } else if (kind === "dispute") {
      this.put(row(event, this.start, [], h("strong", null, `${DISPUTE[data.verdict] || data.verdict}. `),
        lazy("İtirazı ve yanıtı aç", () => [h("p", {class: "small"}, data.by === "example" ? "Örneğin yanıtları:" : "Kodlayıcının itirazı:"),
          expandable(data.objection || "", {lines: 30, mono: data.by === "example"}),
          h("p", {class: "small"}, "Test yazarının yanıtı:"), expandable(data.answer || "", {lines: 30, mono: false})])));
    } else if (kind === "review") {
      this.put(row(event, this.start, [data.verdict === "approve" ? "gate-pass" : "gate-fail"],
        h("strong", null, `${REVIEW[data.verdict] || data.verdict}. `), data.reasons));
    } else if (kind === "example") {
      this.put(row(event, this.start, [], data.steps.length
        ? `Kaydın kendi örneği onarımdan önceki ve sonraki kodda koştu, ${count(data.steps.length)} ${examplePart(data)}ı yanıt verdi. Yanıtlar kanıt sayfasında.`
        : "Kaydın kendi örneğinden yanıt alınamadı."));
    } else if (kind === "note") {
      this.put(row(event, this.start, ["trouble"], NOTE[data.code] || data.code));
    } else if (kind === "decision") {
      this.put(row(event, this.start, [data.action === "approve" ? "gate-pass" : "gate-fail"],
        h("strong", null, data.action === "approve" ? "Onayladınız. " : "Geri gönderdiniz. "), data.note || ""));
    }
  }
}

export async function backstagePage(main, ctx, jobId) {
  let job;
  try {
    job = (await api(`/api/jobs/${jobId}`)).job;
  } catch (error) {
    main.replaceChildren(h("nav", {class: "crumbs"}, h("a", {href: "#/"}, "İş panosu")), h("p", {class: "notice", role: "alert"}, error.message));
    return null;
  }
  document.title = `Perde arkası: ${plain(job.title)} · Tamirhane`;
  ctx.at(job);

  const list = h("ol", {class: "stream", "aria-label": "Olay akışı"});
  const rules = h("div");
  const spend = h("div");
  const status = h("span", {role: "status"});
  const replayButton = h("button", {type: "button", class: "button"}, "Baştan oynat");
  const chips = FILTERS.filter(([id]) => id !== "second" || job.asked_second).map(([id, label]) => h("button", {type: "button", class: "chip", "aria-pressed": id === "all" ? "true" : "false", dataset: {filter: id}}, label));

  const stream = new Stream(list, job, () => { dirty = true; });
  let dirty = true;

  function drawAside() {
    if (!dirty) return;
    dirty = false;
    const refused = stream.hooks.refused;
    rules.replaceChildren(
      h("div", {class: "pair"},
        h("div", null, h("div", {class: "figure"}, count(stream.hooks.allowed)), h("span", null, "çağrıya izin verildi")),
        h("div", {class: refused.length ? "bad" : null}, h("div", {class: "figure"}, count(refused.length)), h("span", null, "çağrı durduruldu"))),
      refused.length
        ? h("ul", {class: "hooks"}, refused.map((hook) => h("li", null,
            h("b", null, `${ROLE[hook.role] || hook.role}: `, h("span", {class: "mono"}, hook.tool)),
            `${stopwatch(hook.at)}, modele dönen yanıt: `, h("span", {class: "mono"}, hook.reason))))
        : h("p", {class: "small"}, "Her araç çağrısı çalışmadan önce rolün kurallarından geçer. Bu işte durdurulan çağrı olmadı."));
    const roles = [...stream.usage.entries()];
    const total = roles.reduce((sum, [, usage]) => ({requests: sum.requests + usage.requests, tokens: sum.tokens + usage.input_tokens + usage.output_tokens}), {requests: 0, tokens: 0});
    spend.replaceChildren(roles.length
      ? h("table", {class: "spend"},
          h("thead", null, h("tr", null, h("th", {scope: "col"}, "Rol"), h("th", {scope: "col"}, "İstek"), h("th", {scope: "col"}, "Giriş"), h("th", {scope: "col"}, "Çıkış"))),
          h("tbody", null, roles.map(([role, usage]) => h("tr", null, h("td", null, ROLE[role] || role), h("td", null, count(usage.requests)),
            h("td", null, tokens(usage.input_tokens)), h("td", null, tokens(usage.output_tokens))))),
          h("tfoot", null, h("tr", null, h("td", null, "Toplam"), h("td", null, count(total.requests)), h("td", {colspan: "2"}, `${tokens(total.tokens)} token`))))
      : h("p", {class: "small"}, "Henüz model isteği yok."));
  }

  main.replaceChildren(h("article", {class: "backstage"},
    h("header", {class: "wall"},
      h("nav", {class: "crumbs", "aria-label": "Konum"}, origin(job), h("a", {href: `#/is/${job.id}`}, inline(job.title)), h("span", null, "Perde arkası")),
      h("h1", null, "Perde arkası"),
      h("p", {class: "lede"}, "Rollerin gördüğü bağlam, çağırdıkları her araç, kuralların durdurduğu her adım ve kapının her kararı; oluş sırasıyla."),
      h("div", {class: "tools", role: "group", "aria-label": "Akışı süz"}, chips, h("span", {class: "gap"}), status, replayButton)),
    h("div", {class: "cols"},
      h("div", null, list),
      h("aside", {class: "desk", "aria-label": "Kurallar ve harcama"},
        h("section", null, h("h2", null, "Kurallar"), rules),
        h("section", null, h("h2", null, "Harcama"), spend)))));

  for (const chip of chips) {
    chip.addEventListener("click", () => {
      for (const other of chips) other.setAttribute("aria-pressed", String(other === chip));
      stream.setFilter(chip.dataset.filter);
    });
  }

  let events = [];
  let source = null;
  let stopped = false;
  let replaying = null;
  const painter = setInterval(drawAside, 400);
  const nearBottom = () => window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 240;

  function take(event) {
    events.push(event);
    if (replaying) return;
    const follow = nearBottom();
    stream.add(event);
    if (follow && source) window.scrollTo(0, document.documentElement.scrollHeight);
  }

  function live(isLive) {
    status.replaceChildren(isLive ? h("span", {class: "live"}, "Canlı") : "");
    replayButton.hidden = isLive;
  }

  function stopReplay() {
    if (!replaying) return;
    clearTimeout(replaying.timer);
    const rest = events.slice(replaying.at);
    replaying = null;
    for (const event of rest) stream.add(event);
    replayButton.textContent = "Baştan oynat";
    status.replaceChildren();
    dirty = true;
  }

  function replay() {
    if (replaying) return stopReplay();
    stream.reset();
    dirty = true;
    replaying = {at: 0, timer: null};
    replayButton.textContent = "Oynatmayı bitir";
    status.replaceChildren(h("span", {class: "live"}, "Kayıttan oynatılıyor"));
    const step = () => {
      if (!replaying) return;
      if (replaying.at >= events.length) return stopReplay();
      const event = events[replaying.at];
      const next = events[replaying.at + 1];
      stream.add(event);
      replaying.at += 1;
      window.scrollTo(0, document.documentElement.scrollHeight);
      // Real pauses, forty times faster, never longer than half a second.
      const wait = next ? Math.min(500, Math.max(25, (next.ts - event.ts) * 25)) : 0;
      replaying.timer = setTimeout(step, wait);
    };
    step();
  }
  replayButton.addEventListener("click", replay);

  try {
    for (const event of await api(`/api/jobs/${jobId}/trace`)) take(event);
  } catch (error) {
    list.before(h("p", {class: "notice", role: "alert"}, error.message));
  }
  if (!events.length) list.append(h("li", {class: "station"}, h("span", {class: "t"}, ""), h("span", {class: "name"}, "Bu iş henüz başlamadı.")));
  drawAside();

  const moving = ACTIVE.includes(job.state) || job.state === "queued";
  live(moving);
  if (moving && !stopped) {
    const last = events.length ? events[events.length - 1].seq : 0;
    source = new EventSource(`/api/jobs/${jobId}/events?after=${last}`);
    source.onmessage = (message) => take(JSON.parse(message.data));
    source.addEventListener("end", () => {
      source.close();
      source = null;
      live(false);
    });
  }

  return () => {
    stopped = true;
    clearInterval(painter);
    if (replaying) clearTimeout(replaying.timer);
    if (source) source.close();
  };
}
