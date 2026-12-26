// The shell: which page is showing, whether the workshop is up, and the window that opens a job.

import {backstagePage} from "./backstage.js";
import {boardPage} from "./board.js";
import {jobPage} from "./job.js";
import {karnePage} from "./karne.js";
import {ApiError, api, h, plain, post, prose} from "./util.js";

const main = document.getElementById("main");
// What every page is given. `at` moves the mark in the menu once a page knows where its job belongs.
const ctx = {models: new Map(), at: (job) => markMenu(job.bench ? "karne" : "pano")};
let leave = null;  // what the page that is showing has to stop when it is left
let turn = 0;

function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "karne") return {nav: "karne", open: () => karnePage(main, ctx)};
  if (parts[0] === "is" && parts[1] && parts[2] === "perde-arkasi") return {nav: "pano", open: () => backstagePage(main, ctx, parts[1])};
  if (parts[0] === "is" && parts[1]) return {nav: "pano", open: () => jobPage(main, ctx, parts[1])};
  return {nav: "pano", open: () => boardPage(main, ctx)};
}

function markMenu(name) {
  for (const link of document.querySelectorAll("[data-nav]")) {
    if (link.dataset.nav === name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

async function show() {
  const mine = ++turn;
  if (leave) leave();
  leave = null;
  const {nav, open} = route();
  markMenu(nav);
  document.title = "Tamirhane";
  window.scrollTo(0, 0);
  const stop = await open();
  if (mine !== turn) {
    if (stop) stop();  // the visitor moved on while this page was loading
    return;
  }
  leave = stop;
}

// ------------------------------------------------------------ is the workshop up?

const health = document.getElementById("health");

async function checkHealth() {
  try {
    const answer = await api("/api/health");
    if (answer.docker.ok) {
      health.className = "health ok";
      health.textContent = answer.jobs.active ? `Docker hazır, ${answer.jobs.active} iş çalışıyor` : "Docker hazır";
    } else {
      health.className = "health down";
      // A version in the answer means the engine answered and is too old for the way the data is kept.
      health.textContent = answer.docker.version ? "Docker sürümü eski: işler çalışamaz" : "Docker’a ulaşılamıyor: işler çalışamaz";
      health.title = answer.docker.error || "";
    }
  } catch (error) {
    health.className = "health down";
    health.textContent = error.message;
  }
}

// ------------------------------------------------------------ light or dark

const themeButton = document.getElementById("theme");

function nameTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  themeButton.setAttribute("aria-label", dark ? "Açık görünüme geç" : "Koyu görünüme geç");
  themeButton.title = dark ? "Açık görünüm" : "Koyu görünüm";
}

themeButton.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("tamirhane-theme", next);
  } catch { /* the choice then lasts until the page is closed */ }
  nameTheme();
});
nameTheme();

// ------------------------------------------------------------ opening a job

const dialog = document.getElementById("new-job");

async function openDialog() {
  let tasks, recipes, models, state;
  try {
    [tasks, recipes, models, state] = await Promise.all([api("/api/tasks"), api("/api/recipes"), api("/api/models"), api("/api/health")]);
  } catch (error) {
    dialog.replaceChildren(h("form", {method: "dialog"}, h("h2", {id: "new-job-title"}, "Yeni iş açılamıyor"),
      h("p", {class: "form-error"}, error.message), h("div", {class: "form-actions"}, h("button", {class: "button"}, "Kapat"))));
    dialog.showModal();
    return;
  }
  const ready = models.filter((model) => model.ready);
  const needs = [...new Set(models.map((model) => model.needs).filter(Boolean))];
  const login = models.map((model) => model.login).find(Boolean);

  const taskSelect = h("select", {id: "nj-task", name: "task"}, recipes.map((recipe) => {
    const own = tasks.filter((task) => task.recipe === recipe.name);
    return own.length ? h("optgroup", {label: `${recipe.name} (${recipe.language})`}, own.map((task) => h("option", {value: task.id}, plain(task.subject)))) : null;
  }));
  const preview = h("div", {class: "preview"});
  const showTask = () => {
    const task = tasks.find((one) => one.id === taskSelect.value);
    preview.replaceChildren(task ? h("div", {class: "sheet"}, prose(task.statement, {limit: 8})) : "");
  };
  taskSelect.addEventListener("change", showTask);

  const recipeSelect = h("select", {id: "nj-recipe"}, recipes.map((recipe) => h("option", {value: recipe.name}, `${recipe.name} (${recipe.language})`)));
  const commit = h("input", {id: "nj-commit", type: "text", placeholder: "örneğin main ya da bir commit kimliği", autocomplete: "off", spellcheck: "false"});
  const title = h("input", {id: "nj-title", type: "text", autocomplete: "off"});
  const statement = h("textarea", {id: "nj-statement", placeholder: "Ne bekleniyordu, ne oldu, nasıl görülür?"});

  const fromSet = h("div", {class: "source"},
    h("label", {class: "field"}, h("span", null, "Görev"), taskSelect,
      h("small", null, "Gerçek depolardan alınmış, onarımı geri sarılmış hatalar. Ajanlar geliştiricilerin testlerini görmez.")),
    preview);
  const own = h("div", {class: "source", hidden: true},
    h("label", {class: "field"}, h("span", null, "Depo"), recipeSelect, h("small", null, "Tarifi olan depolar. Yenisini eklemek için README’ye bakın.")),
    h("label", {class: "field"}, h("span", null, "Hatanın görüldüğü commit"), commit),
    h("label", {class: "field"}, h("span", null, "Başlık"), title),
    h("label", {class: "field"}, h("span", null, "Hata kaydı"), statement));

  const pick = (value, label, checked) => h("label", {class: "choice"}, h("input", {type: "radio", name: "source", value, checked}), h("span", null, label));
  const sources = h("fieldset", null, h("legend", null, "Ne onarılsın?"),
    tasks.length ? pick("task", "Hazır görevlerden biri", true) : null, pick("own", "Kendi hata kaydım", !tasks.length));
  const sync = () => {
    const chosen = sources.querySelector("input:checked").value;
    fromSet.hidden = chosen !== "task";
    own.hidden = chosen !== "own";
  };
  sources.addEventListener("change", sync);

  const labelled = (model) => model.ready ? model.label : `${model.label} (${model.login ? "giriş yapılmamış" : "anahtarı yok"})`;
  const modelSelect = h("select", {id: "nj-model"}, models.map((model) =>
    h("option", {value: model.id, disabled: !model.ready, selected: ready[0] && model.id === ready[0].id}, labelled(model))));
  const secondSelect = h("select", {id: "nj-second"});
  const listSecond = () => {  // the same model would read the report the same way
    const own = models.find((model) => model.id === modelSelect.value);
    const kept = secondSelect.value;
    secondSelect.replaceChildren(h("option", {value: ""}, "Olmasın"), ...models.map((model) => {
      const same = own && model.model === own.model;
      return h("option", {value: model.id, disabled: !model.ready || same, selected: model.id === kept && !same},
        same ? `${model.label} (işi yapan model)` : labelled(model));
    }));
  };
  modelSelect.addEventListener("change", listSecond);
  listSecond();

  const mode = h("fieldset", null, h("legend", null, "Kim çalışsın?"),
    h("label", {class: "choice"}, h("input", {type: "radio", name: "mode", value: "team", checked: true}),
      h("span", null, "Ekip", h("br"), h("small", null, "Planlayıcı, test yazarı, kodlayıcı, gözden geçirici. İş kanıt kapısından geçmeden önünüze gelmez."))),
    h("label", {class: "choice"}, h("input", {type: "radio", name: "mode", value: "solo+gate"}),
      h("span", null, "Tek ajan, kapılı", h("br"), h("small", null, "Testi de onarımı da tek ajan yazar. Daha hızlıdır, gözden geçiren yoktur; iş yine kanıt kapısından geçer."))),
    h("label", {class: "choice"}, h("input", {type: "radio", name: "mode", value: "solo"}),
      h("span", null, "Tek ajan", h("br"), h("small", null, "Kapı yok, ajanın sözü var. Karşılaştırma içindir."))));

  const error = h("p", {class: "form-error", role: "alert"});
  const submit = h("button", {type: "submit", class: "button primary", disabled: !ready.length}, "İşi aç");
  const form = h("form", {method: "dialog", novalidate: true},
    h("h2", {id: "new-job-title"}, "Yeni iş aç"),
    state.docker.ok ? null : h("p", {class: "notice"}, state.docker.version ? state.docker.error
      : "Docker’a ulaşılamıyor. İş açılır ama Docker gelene kadar çalışamaz: ajanlar yalnızca kum havuzunda çalışır."),
    sources, fromSet, own,
    h("label", {class: "field"}, h("span", null, "Model"), modelSelect,
      !needs.length ? null : ready.length
        ? h("small", null, `Öbür modeller için .env dosyasında şunlardan biri gerekli: ${needs.join("; ")}.`)
        : h("small", {class: "form-error"}, `Hazır model yok. .env dosyasına bir model anahtarı yazıp Tamirhane’yi yeniden başlatın: ${needs.join("; ")}.`),
      login ? h("small", null, "GPT modelleri ChatGPT planınızla çalışır. Bir kez giriş yapmanız yeter; terminalde: ", h("code", null, login)) : null),
    mode,
    h("label", {class: "field"}, h("span", null, "İkinci göz"), secondSelect,
      h("small", null, "Başka bir model aynı hatayı onarımı görmeden yakalar; testi, teslim edilecek onarıma karşı koşulur. İtiraz ederse onay ekranında uyarı görürsünüz, iş durmaz. İkinci bir iş kadar süre ve token ister.")),
    error,
    h("div", {class: "form-actions"},
      h("button", {type: "button", class: "button", onclick: () => dialog.close()}, "Vazgeç"), submit));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const body = {model: modelSelect.value, mode: mode.querySelector("input:checked").value};
    if (secondSelect.value) body.second = secondSelect.value;
    if (sources.querySelector("input:checked").value === "task") body.task_id = taskSelect.value;
    else Object.assign(body, {recipe: recipeSelect.value, base_commit: commit.value, title: title.value, statement: statement.value});
    if (!body.task_id) {
      const empty = [[commit, "commit"], [title, "başlık"], [statement, "hata kaydı"]].filter(([field]) => !field.value.trim());
      if (empty.length) {
        error.textContent = `Eksik: ${empty.map(([, name]) => name).join(", ")}.`;
        empty[0][0].focus();
        return;
      }
    }
    submit.disabled = true;
    error.textContent = "";
    try {
      const job = await post("/api/jobs", body);
      dialog.close();
      location.hash = `#/is/${job.id}`;
    } catch (problem) {
      error.textContent = problem instanceof ApiError ? problem.message : String(problem);
      submit.disabled = false;
    }
  });

  dialog.replaceChildren(form);
  sync();
  showTask();
  dialog.showModal();
}

document.getElementById("open-job").addEventListener("click", openDialog);
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) dialog.close();  // a click on the backdrop
});

// ------------------------------------------------------------ start

async function start() {
  try {
    for (const model of await api("/api/models")) ctx.models.set(model.id, model.label);
  } catch { /* the pages fall back to the model's id */ }
  window.addEventListener("hashchange", show);
  checkHealth();
  setInterval(checkHealth, 15000);
  await show();
}

start();
