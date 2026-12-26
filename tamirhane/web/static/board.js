// The board: every job on the same line of seven stations, sorted by what it needs.

import {ACTIVE, CHECK, CHECK_STATUS, MODE, STATION_NAME, STATIONS, forShow, stateText} from "./labels.js";
import {api, clip, count, duration, h, inline, tokens} from "./util.js";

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

const CHECK_CELLS = (row) => row.checks.map((c) => h("i", {class: c.status, title: `${CHECK[c.id].name}: ${CHECK_STATUS[c.status]}`}));

// The way a job has come: the seven stations as one bar. The gate's part of it is cut into its five checks.
function rail(row) {
  const at = row.path.findIndex((step) => step.status === "current" || step.status === "stuck");
  const parts = row.path.map((step, index) => {
    const gate = step.station === "gating" && row.mode !== "solo";
    let status = step.status;
    if (status === "current" && ACTIVE.includes(row.state)) status = "working";
    if (index === row.path.length - 1 && (row.state === "approved" || (status === "current" && forShow(row)))) status = "done";  // decided, or nobody's to decide
    return h("span", {class: `part ${gate ? "gate" : ""} ${status}`, title: STATION_NAME[step.station]}, gate ? CHECK_CELLS(row) : null);
  });
  const passed = row.checks.filter((c) => c.status === "pass").length;
  const place = at === -1 ? "hattın sonunda" : `${STATION_NAME[row.path[at].station]} durağında`;
  return h("span", {class: "rail", role: "img",
    "aria-label": `Yeri: ${place}.${row.mode === "solo" ? " Kanıt kapısı yok." : ` Kapının beş denetiminden ${passed} tanesi geçti.`}`}, parts);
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

const SECOND_LOOK = "ikinci göz";  // the detail of a job whose change waits for the second model's test

function says(row) {
  // The gate counts the fixes it has judged; while the coder is at it again, the fix in the making is one more.
  const attempt = row.rounds.gate + (row.state === "fixing" || row.state === "gating" ? 1 : 0);
  const again = !ACTIVE.includes(row.state) ? "" : row.state === "reviewing"
    ? (row.rounds.review > 1 ? `, ${row.rounds.review}. tur` : "") : attempt > 1 && row.state !== "planning" ? `, ${attempt}. deneme` : "";
  const said = row.state === "stuck" ? row.detail : row.state === "awaiting_approval" && row.mode === "solo" ? "Kanıt yok: tek ajanın sözü." : "";
  const look = row.state === "reviewing" && row.detail === SECOND_LOOK ? `, ${SECOND_LOOK}` : "";
  const objects = row.state === "awaiting_approval" && row.second === "objects" ? h("b", {class: "objects"}, "ikinci göz itiraz ediyor") : null;
  return h("span", {class: "job-says"}, h("b", {class: "state"}, stateText(row), again, look), objects, said ? h("span", {class: "said", title: said}, clip(said, 150)) : null);
}

function cost(row, now) {
  const running = ACTIVE.includes(row.state);
  const seconds = row.seconds ?? (row.started ? ((running ? now : row.ended || row.updated) - row.started) : null);
  const spent = row.usage.input_tokens + row.usage.output_tokens;
  return h("span", {class: "job-cost"},
    h("b", null, seconds == null ? "" : duration(seconds)),
    spent ? h("span", null, `${tokens(spent)} token`) : "");
}

function jobRow(row, models, now) {
  const shown = row.bench ? ["ölçüm", "Bir ölçüm koşusu"] : row.recorded ? ["kayıt", "Daha önce koşmuş bir işin kaydı"] : null;
  return h("a", {class: `job ${tone(row)}`.trim(), href: `#/is/${row.id}`},
    h("span", {class: "job-what"},
      h("span", {class: "job-title"}, inline(row.title)),
      h("span", {class: "facts"}, fact(row.recipe), fact(modelName(row, models)), fact(MODE[row.mode] || row.mode),
        shown ? h("span", {class: "fact", title: shown[1]}, shown[0]) : null)),
    h("span", {class: "job-way"}, rail(row), says(row)), cost(row, now));
}

// The board is read from what needs somebody down to what is over.
const SHELVES = [
  ["yours", "Kararınızı bekleyenler", (job) => job.state === "awaiting_approval" && !forShow(job)],
  ["running", "Çalışanlar", (job) => ACTIVE.includes(job.state) || job.state === "queued"],
  ["done", "Kapıdan geçenler", (job) => job.mode !== "solo" && (job.state === "approved" || job.state === "awaiting_approval")],
  ["unproven", "Kanıtsız bitenler", (job) => job.state === "approved" || job.state === "awaiting_approval"],
  ["stuck", "Takılanlar", () => true],
];

export async function boardPage(main, ctx) {
  const turn = h("div", {class: "turn"});
  const trouble = h("div");
  const list = h("div", {class: "shelves"});
  const elsewhere = h("div");
  main.replaceChildren(
    h("header", {class: "wall board-head"},
      h("div", null,
        h("h1", null, "İş panosu"),
        h("p", {class: "lede"}, "Her iş aynı hattan, aynı sırayla geçer. Kanıt kapısından geçemeyen iş önünüze “bitti” diye gelmez.")),
      turn),
    trouble, list, elsewhere);
  api("/api/health").then(({jobs}) => {
    if (jobs.measured) elsewhere.replaceChildren(h("p", {class: "elsewhere"}, `Bu bilgisayarda biten ${count(jobs.measured)} ölçüm koşusu burada durmaz; `,
      h("a", {href: "#/karne"}, "Karnede"), " sonuçlarıyla birlikte görünür."));
  }).catch(() => {});  // the board itself says when the server is gone

  const rows = new Map();  // job id -> [signature, element]
  const shelves = new Map(SHELVES.map(([id, name]) => {
    const size = h("span", {class: "size"});
    const jobs = h("ul");
    return [id, {size, jobs, section: h("section", {class: `shelf ${id}`, "aria-label": name}, h("h2", null, name, " ", size), jobs)}];
  }));
  const head = h("div", {class: "stations", "aria-hidden": "true"}, h("span"),
    h("span", {class: "rail"}, STATIONS.map((station) => h("span", {class: station === "gating" ? "gate" : null}, STATION_NAME[station]))), h("span"));

  const settle = (box, wanted) => {
    if (box.children.length !== wanted.length || wanted.some((element, index) => box.children[index] !== element)) box.replaceChildren(...wanted);
  };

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
    const waiting = jobs.filter((job) => job.state === "awaiting_approval" && !forShow(job));
    turn.replaceChildren(waiting.length
      ? h("div", {class: "tag"}, h("p", {class: "tag-title"}, `${count(waiting.length)} iş kararınızı bekliyor`), h("p", null, inline(waiting[0].title)),
          h("a", {class: "button primary", href: `#/is/${waiting[0].id}`}, waiting.length === 1 ? "Kanıtına bakın" : "İlkinin kanıtına bakın"))
      : "");
    if (!jobs.length) {
      list.replaceChildren(h("div", {class: "empty"},
        h("p", null, h("strong", null, "Panoda henüz iş yok.")),
        h("p", null, "Bir hata kaydı seçip ekibe vermek için “Yeni iş aç”a basın. İş açılınca hattaki yerini buradan izlersiniz.")));
      rows.clear();
      return 5000;
    }
    const filled = new Map(SHELVES.map(([id]) => [id, []]));
    for (const job of jobs) {
      const signature = JSON.stringify(job) + (ACTIVE.includes(job.state) ? Math.floor(now) : "") + ctx.models.size;
      const kept = rows.get(job.id);
      const element = kept && kept[0] === signature ? kept[1] : h("li", null, jobRow(job, ctx.models, now));
      rows.set(job.id, [signature, element]);
      filled.get(SHELVES.find(([, , holds]) => holds(job))[0]).push(element);
    }
    for (const id of [...rows.keys()]) if (!jobs.some((job) => job.id === id)) rows.delete(id);
    for (const [id, own] of filled) {
      settle(shelves.get(id).jobs, own);
      shelves.get(id).size.textContent = count(own.length);
    }
    settle(list, [head, ...SHELVES.filter(([id]) => filled.get(id).length).map(([id]) => shelves.get(id).section)]);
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
