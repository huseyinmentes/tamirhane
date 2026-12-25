// The board: every job on the same line of seven stations.

import {ACTIVE, CHECK, CHECK_IDS, CHECK_STATUS, MODE, STATION_NAME, STATIONS, forShow, stateText} from "./labels.js";
import {api, clip, count, duration, h, inline, s, tokens} from "./util.js";

const CROSS = () => s("svg", {viewBox: "0 0 22 22", "aria-hidden": "true"},
  s("path", {d: "M6.5 6.5l9 9M15.5 6.5l-9 9", stroke: "#fff", "stroke-width": "2.6", "stroke-linecap": "square", fill: "none"}));
const TICK = () => s("svg", {viewBox: "0 0 22 22", "aria-hidden": "true"},
  s("path", {d: "M5.5 11.5l3.8 3.8 7.4-8", stroke: "#fff", "stroke-width": "2.6", "stroke-linecap": "square", fill: "none"}));

export function strip(checks) {
  const passed = checks.filter((c) => c.status === "pass").length;
  const ran = checks.some((c) => c.status !== "none");
  const label = ran ? `Kanıt: 5 denetimin ${passed} tanesi geçti` : "Kanıt: denetimler henüz koşulmadı";
  return h("span", {class: "strip", role: "img", "aria-label": label},
    checks.map((c) => h("i", {class: c.status, title: `${CHECK[c.id].name}: ${CHECK_STATUS[c.status]}`})));
}

export function modelName(row, models) {
  return models.get(row.model) || row.model || "model belirtilmemiş";
}

// One small fact about a job, such as its repository or its model.
export const fact = (...what) => h("span", {class: "fact"}, what);

function stops(row) {
  const approved = row.state === "approved";
  const at = row.path.findIndex((step) => step.status === "current" || step.status === "stuck");
  const reached = at === -1 ? row.path.length - 1 : at;
  // The gate counts the fixes it has judged; while the coder is at it again, the fix in the making is one more.
  const attempt = row.rounds.gate + (row.state === "fixing" || row.state === "gating" ? 1 : 0);
  return row.path.map((step, index) => {
    const last = index === row.path.length - 1;
    const classes = ["stop", index === 0 && "first", last && "last", index <= reached && "in", index < reached && "out"];
    let mark = h("span", {class: `mark ${step.status}`});
    if (step.status === "stuck") mark = h("span", {class: "mark stuck"}, CROSS());
    else if (approved && last) mark = h("span", {class: "mark approved"}, TICK());
    else if (step.status === "current" && last && forShow(row)) mark = h("span", {class: "mark done"});  // nobody's decision is waited for
    else if (step.status === "current" && ACTIVE.includes(row.state)) mark = h("span", {class: "mark current working"});
    let under = null;
    if (step.station === "gating" && row.mode !== "solo" && row.checks.some((c) => c.status !== "none")) under = strip(row.checks);
    else if (step.station === "fixing" && attempt > 1) under = h("span", {class: "round"}, `${attempt}. deneme`);
    else if (step.station === "reviewing" && row.rounds.review > 1) under = h("span", {class: "round"}, `${row.rounds.review}. tur`);
    return h("span", {class: classes.filter(Boolean).join(" "), role: "cell"}, mark, under);
  });
}

// Where a job's pages lead back to: a run of a measurement was opened from the report card.
export const origin = (job) => (job.bench ? h("a", {href: "#/karne"}, "Karne") : h("a", {href: "#/"}, "İş panosu"));

// The word the page's paint hangs on: whose turn it is, or how the job ended.
export function tone(job) {
  if (job.state === "awaiting_approval") return forShow(job) ? "" : "is-yours";
  if (job.state === "stuck") return "is-stuck";
  if (job.state === "approved") return "is-approved";
  return ACTIVE.includes(job.state) ? "is-running" : "";
}

function says(row) {
  const state = h("span", {class: "state"}, stateText(row));
  if (row.state === "stuck") return [state, row.detail ? h("span", {class: "said", title: row.detail}, clip(row.detail, 150)) : null];
  if (row.state === "awaiting_approval" && row.mode === "solo") return [state, h("span", {class: "said"}, "Kanıt yok: tek ajanın sözü.")];
  return [state];
}

function cost(row, now) {
  const running = ACTIVE.includes(row.state);
  const seconds = row.seconds ?? (row.started ? ((running ? now : row.ended || row.updated) - row.started) : null);
  const spent = row.usage.input_tokens + row.usage.output_tokens;
  return h("span", {class: "job-cost", role: "cell"},
    h("b", null, seconds == null ? "" : duration(seconds)),
    spent ? `${tokens(spent)} token` : "",
    row.usage.cost_usd != null ? h("span", null, h("br"), `yaklaşık ${row.usage.cost_usd.toFixed(2)} USD`) : null);
}

function jobRow(row, models, now) {
  const shown = row.bench ? ["ölçüm", "Bir ölçüm koşusu"] : row.recorded ? ["kayıt", "Daha önce koşmuş bir işin kaydı"] : null;
  return h("a", {class: `job ${tone(row)}`.trim(), href: `#/is/${row.id}`, role: "row"},
    h("span", {class: "job-what", role: "cell"},
      h("span", {class: "job-title"}, inline(row.title)),
      h("span", {class: "facts"}, fact(row.recipe), fact(modelName(row, models)), fact(MODE[row.mode] || row.mode),
        shown ? h("span", {class: "fact recorded", title: shown[1]}, shown[0]) : null),
      h("span", {class: "job-says"}, says(row)),
      h("span", {class: "job-narrow"}, row.mode !== "solo" && row.checks.some((c) => c.status !== "none") ? strip(row.checks) : null)),
    stops(row), cost(row, now));
}

export async function boardPage(main, ctx) {
  const list = h("div", {class: "line-board", role: "table", "aria-label": "İşler"});
  const turn = h("div");
  const trouble = h("div");
  const elsewhere = h("div");
  main.replaceChildren(
    h("div", {class: "board-head"},
      h("div", null,
        h("h1", null, "İş panosu"),
        h("p", {class: "lede"}, "Her iş aynı hattan, aynı sırayla geçer. Kanıt kapısından geçemeyen iş önünüze “bitti” diye gelmez."))),
    turn, trouble, list, elsewhere);
  api("/api/health").then(({jobs}) => {
    if (jobs.measured) elsewhere.replaceChildren(h("p", {class: "elsewhere"}, `Bu bilgisayarda biten ${count(jobs.measured)} ölçüm koşusu burada durmaz; `,
      h("a", {href: "#/karne"}, "Karnede"), " sonuçlarıyla birlikte görünür."));
  }).catch(() => {});  // the board itself says when the server is gone

  const rows = new Map();  // job id -> [signature, element]
  const head = h("div", {class: "stations", role: "row"},
    h("span", {role: "columnheader"}, "İş"),
    STATIONS.map((station) => h("span", {role: "columnheader", class: station === "gating" ? "gate-name" : null}, STATION_NAME[station])),
    h("span", {role: "columnheader"}, "Süre ve harcama"));

  async function refresh() {
    let jobs;
    try {
      jobs = await api("/api/jobs");
      trouble.replaceChildren();
    } catch (error) {
      trouble.replaceChildren(h("p", {class: "notice", role: "alert"}, error.message));
      return 4000;
    }
    const now = Date.now() / 1000;
    const waiting = jobs.filter((job) => job.state === "awaiting_approval" && !job.recorded);
    turn.replaceChildren(waiting.length
      ? h("p", {class: "your-turn"}, `Onayınızı bekleyen ${count(waiting.length)} iş var.`,
          h("a", {class: "button", href: `#/is/${waiting[0].id}`}, waiting.length === 1 ? "Kanıtına bakın" : "İlkinin kanıtına bakın"))
      : "");
    if (!jobs.length) {
      list.replaceChildren(h("div", {class: "empty"},
        h("p", null, h("strong", null, "Panoda henüz iş yok.")),
        h("p", null, "Bir hata kaydı seçip ekibe vermek için “Yeni iş aç”a basın. İş açılınca hattaki yerini buradan izlersiniz.")));
      rows.clear();
      return 5000;
    }
    const wanted = jobs.map((job) => {
      const active = ACTIVE.includes(job.state);
      const signature = JSON.stringify(job) + (active ? Math.floor(now) : "") + ctx.models.size;
      const kept = rows.get(job.id);
      const element = kept && kept[0] === signature ? kept[1] : jobRow(job, ctx.models, now);
      rows.set(job.id, [signature, element]);
      return element;
    });
    for (const id of [...rows.keys()]) if (!jobs.some((job) => job.id === id)) rows.delete(id);
    const current = [...list.children];
    if (current[0] !== head || current.length !== wanted.length + 1 || wanted.some((element, index) => current[index + 1] !== element)) {
      list.replaceChildren(head, ...wanted);
    }
    return jobs.some((job) => ACTIVE.includes(job.state) || job.state === "queued") ? 1000 : 6000;
  }

  let timer = null;
  let stopped = false;
  async function loop() {
    const wait = await refresh();
    if (!stopped) timer = setTimeout(loop, wait);
  }
  await loop();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
