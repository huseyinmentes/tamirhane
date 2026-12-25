// Small helpers shared by every page. Text from jobs and models only ever enters the page as text nodes.

const SVG = "http://www.w3.org/2000/svg";

function fill(el, attrs, kids) {
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value == null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "dataset") Object.assign(el.dataset, value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false || kid === "") continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

export const h = (tag, attrs, ...kids) => fill(document.createElement(tag), attrs, kids);
export const s = (tag, attrs, ...kids) => fill(document.createElementNS(SVG, tag), attrs, kids);

export class ApiError extends Error {}

export async function api(path, options) {
  let answer;
  try {
    answer = await fetch(path, options);
  } catch {
    throw new ApiError("Sunucuya ulaşılamadı. Tamirhane çalışıyor mu?");
  }
  if (!answer.ok) {
    let detail = `${answer.status} ${answer.statusText}`;
    try {
      detail = (await answer.json()).detail || detail;
    } catch { /* the plain status line will do */ }
    throw new ApiError(detail);
  }
  return answer.json();
}

export const post = (path, body) =>
  api(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});

const number = new Intl.NumberFormat("tr-TR");
const oneDecimal = new Intl.NumberFormat("tr-TR", {maximumFractionDigits: 1});
const money = new Intl.NumberFormat("tr-TR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const clock = new Intl.DateTimeFormat("tr-TR", {day: "numeric", month: "long", hour: "2-digit", minute: "2-digit"});

export const count = (n) => number.format(n);
export const usd = (n) => `${money.format(n)} USD`;

export function tokens(n) {
  if (n >= 1_000_000) return `${oneDecimal.format(n / 1_000_000)} milyon`;
  if (n >= 10_000) return `${number.format(Math.round(n / 1000))} bin`;
  return number.format(n);
}

export function duration(seconds) {
  if (seconds == null) return "";
  const total = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(total / 60);
  if (minutes >= 60) return `${Math.floor(minutes / 60)} sa ${minutes % 60} dk`;
  return minutes ? `${minutes} dk ${total % 60} sn` : `${total} sn`;
}

export const when = (ts) => clock.format(new Date(ts * 1000));

export function stopwatch(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

export function clip(text, limit = 160) {
  const flat = String(text ?? "").replace(/\s+/g, " ").trim();
  return flat.length > limit ? flat.slice(0, limit) + "…" : flat;
}

// A block of text that is shown short and opened on request.
export function expandable(text, {lines = 12, mono = true} = {}) {
  const body = String(text ?? "");
  const rows = body.split("\n");
  const pre = h("pre", {class: mono ? "text mono" : "text"}, rows.length > lines ? rows.slice(0, lines).join("\n") : body);
  if (rows.length <= lines) return pre;
  const more = h("button", {type: "button", class: "link", onclick: () => {
    pre.textContent = body;
    more.remove();
  }}, `Tamamını göster (${count(rows.length)} satır)`);
  return h("div", {class: "expandable"}, pre, more);
}

// `code`, **bold** and a heading line. Asterisks that are not wrapped around words, as in 2 ** 3, stay as they are.
const MARKS = /`([^`\n]+)`|(?<![^\s(])\*\*(?=\S)([^\n]*?\S)\*\*(?![^\s.,:;!?)])|^#{1,6} +([^\n]+)$/gm;

export function inline(text) {
  const out = [];
  let last = 0;
  for (const match of text.matchAll(MARKS)) {
    if (match.index > last) out.push(text.slice(last, match.index));
    out.push(match[1] ? h("code", null, match[1]) : h("strong", null, inline(match[2] || match[3])));
    last = match.index + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// The same words where no element can stand: the title of the window, a choice of a list.
export const plain = (text) => text.replace(/`([^`\n]+)`/g, "$1");

// Text written by a model or a maintainer, with the bits of markdown that matter for reading it: fenced code and
// the marks above. Everything still enters the page as text.
export function prose(text, {limit = 0} = {}) {
  const body = String(text ?? "").replace(/\r\n/g, "\n").trim();
  const box = h("div", {class: "prose"});
  const draw = (source) => {
    box.replaceChildren();
    source.split(/^```[^\n]*$/m).forEach((part, index) => {
      if (index % 2) {
        box.append(h("pre", {class: "code mono"}, part.replace(/^\n|\n$/g, "")));
        return;
      }
      for (const block of part.split(/\n{2,}/)) {
        if (block.trim()) box.append(h("p", null, inline(block.trim())));
      }
    });
  };
  const rows = body.split("\n");
  if (!limit || rows.length <= limit) {
    draw(body);
    return box;
  }
  draw(rows.slice(0, limit).join("\n"));
  const more = h("button", {type: "button", class: "link", onclick: () => {
    draw(body);
  }}, `Tamamını göster (${count(rows.length)} satır)`);
  box.append(more);
  return box;
}
