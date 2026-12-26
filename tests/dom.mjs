// A stand-in for the browser, just big enough for the page scripts: a document that can be drawn on, pressed and read.
// tests/pages.py runs it in node. What a page script needs and this does not have fails loudly; add it here then.

import {readFileSync} from "node:fs";

export const STATIC = new URL("../tamirhane/web/static/", import.meta.url);

class Node {
  parent = null;

  remove() {
    if (this.parent) this.parent.kids.splice(this.parent.kids.indexOf(this), 1);
    this.parent = null;
  }

  before(...nodes) { this.parent.insert(nodes, this); }
  after(...nodes) { this.parent.insert(nodes, this.parent.kids[this.parent.kids.indexOf(this) + 1]); }
  replaceWith(...nodes) { this.before(...nodes); this.remove(); }
}

class Text extends Node {
  nodeType = 3;

  constructor(text) { super(); this.textContent = String(text); }
  seen() { return this.textContent; }
}

export class Element extends Node {
  nodeType = 1;
  scrollHeight = 0;
  attrs = {};
  kids = [];
  heard = {};

  constructor(tag) { super(); this.tag = tag; }

  insert(nodes, next) {
    for (const one of nodes) {
      const node = one instanceof Node ? one : new Text(one);
      node.remove();
      this.kids.splice(next ? this.kids.indexOf(next) : this.kids.length, 0, node);
      node.parent = this;
    }
  }

  append(...nodes) { this.insert(nodes); }
  replaceChildren(...nodes) { [...this.kids].forEach((kid) => kid.remove()); this.insert(nodes); }

  get children() { return this.kids.filter((kid) => kid.nodeType === 1); }
  get childElementCount() { return this.children.length; }
  get textContent() { return this.kids.map((kid) => kid.textContent).join(""); }
  set textContent(text) { this.replaceChildren(text); }

  setAttribute(name, value) { this.attrs[name] = String(value); }
  removeAttribute(name) { delete this.attrs[name]; }
  get dataset() {
    return new Proxy({}, {get: (_, name) => this.attrs[`data-${name}`], set: (_, name, value) => { this.setAttribute(`data-${name}`, value); return true; }});
  }
  get classList() {
    const names = () => (this.attrs.class || "").split(" ").filter(Boolean);
    return {contains: (name) => names().includes(name), add: (name) => { this.attrs.class = [...new Set([...names(), name])].join(" "); }};
  }

  within() { return this.children.flatMap((kid) => [kid, ...kid.within()]); }
  querySelectorAll(selector) {
    const [, tag, attr, checked] = /^(\w*)(?:\[([\w-]+)\])?(:checked)?$/.exec(selector);
    return this.within().filter((one) => (!tag || one.tag === tag) && (!attr || attr in one.attrs) && (!checked || one.checked));
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }

  addEventListener(kind, handler) { (this.heard[kind] ||= []).push(handler); }
  fire(kind) {
    for (let at = this; at; at = at.parent) {
      for (const handler of at.heard[kind] || []) handler({target: this, currentTarget: at, preventDefault() {}});
    }
  }
  showModal() { this.open = true; }
  close() { this.open = false; }
  focus() {}

  seen() { return {tag: this.tag, ...this.attrs, kids: this.kids.map((kid) => kid.seen())}; }
}

for (const name of ["hidden", "open", "disabled", "checked"]) {
  Object.defineProperty(Element.prototype, name, {
    get() { return name in this.attrs; },
    set(on) { if (on) this.attrs[name] = ""; else delete this.attrs[name]; },
  });
}
for (const [name, attr] of [["className", "class"], ["title", "title"]]) {
  Object.defineProperty(Element.prototype, name, {get() { return this.attrs[attr] || ""; }, set(text) { this.setAttribute(attr, text); }});
}
Object.defineProperty(Element.prototype, "value", {
  get() {
    if (this.tag !== "select") return this.attrs.value || "";
    const options = this.querySelectorAll("option");
    return (options.find((one) => "selected" in one.attrs) || options[0])?.value || "";
  },
  set(text) { this.setAttribute("value", text); },
});

const body = new Element("body");
globalThis.document = {
  title: "",
  documentElement: new Element("html"),
  createElement: (tag) => new Element(tag),
  createElementNS: (_, tag) => new Element(tag),
  createTextNode: (text) => new Text(text),
  getElementById: (id) => body.within().find((one) => one.attrs.id === id) || null,
  querySelectorAll: (selector) => body.querySelectorAll(selector),
};

// Opens the interface that is served at `base` as a browser would, at this address, and gives a visitor's hands and eyes.
export async function browse(base, address) {
  const moved = [];
  globalThis.window = {scrollY: 0, innerHeight: 800, scrollTo() {}, addEventListener: (kind, handler) => kind === "hashchange" && moved.push(handler)};
  globalThis.location = {
    get hash() { return address; },
    set hash(to) { address = to; moved.forEach((handler) => handler()); },
  };
  globalThis.EventSource = class { addEventListener() {} close() {} };  // a job is followed live only in a real browser

  const send = globalThis.fetch;
  let unanswered = 0;
  globalThis.fetch = async (path, options) => {
    unanswered += 1;
    try {
      const answer = await send(new URL(path, base), options);
      return new Response(await answer.text(), answer);
    } finally {
      unanswered -= 1;
    }
  };

  for (const [, tag, attrs, text] of readFileSync(new URL("index.html", STATIC), "utf8").matchAll(/<(\w+)([^>]*)>([^<]*)/g)) {
    const one = new Element(tag);
    for (const [, name, value] of attrs.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) one.setAttribute(name, value ?? "");
    one.append(text.trim());
    body.append(one);
  }
  const dialog = document.getElementById("new-job");

  async function settle() {
    for (let calm = 0; calm < 3; calm += 1) {
      await new Promise((go) => setImmediate(go));
      if (unanswered) calm = -1;
    }
  }

  async function press(label) {
    const one = (dialog.open ? dialog : body).within().find((el) => ["a", "button"].includes(el.tag) && el.textContent.startsWith(label));
    if (!one || one.disabled) throw new Error(`${label}: ${one ? "cannot be pressed now" : "not on the page"}`);
    one.fire("click");
    if (one.attrs.type === "submit") one.fire("submit");
    if (one.attrs.href?.startsWith("#")) location.hash = one.attrs.href;
    await settle();
  }

  // Picks an option of the select with this id, as a hand does: one that is greyed out cannot be picked.
  function choose(id, value) {
    const select = document.getElementById(id);
    const options = select.querySelectorAll("option");
    const wanted = options.find((one) => one.value === value);
    if (!wanted || wanted.disabled) throw new Error(`${id}: ${value} cannot be chosen`);
    for (const one of options) delete one.attrs.selected;
    wanted.setAttribute("selected", "");
    select.fire("change");
  }

  // Everything that a page keeps folded, to the last fold.
  async function unfold() {
    for (let one; (one = body.within().find((el) => (el.tag === "details" && !el.opened) || (el.tag === "button" && el.attrs.class === "link")));) {
      if (one.tag === "button") one.fire("click");  // "show all of it": the button goes away
      else {
        one.opened = one.open = true;
        one.fire("toggle");
      }
    }
    await settle();
  }

  async function until(text) {
    for (const end = Date.now() + 20_000; !document.getElementById("main").textContent.includes(text);) {
      if (Date.now() > end) throw new Error(`the page never said: ${text}`);
      await new Promise((go) => setTimeout(go, 20));
    }
    await settle();
  }

  const seen = () => ({
    title: document.title,
    address,
    menu: body.querySelectorAll("[aria-current]").map((one) => one.dataset.nav),
    health: document.getElementById("health").textContent,
    main: document.getElementById("main").seen(),
    dialog: dialog.open ? dialog.seen() : null,
  });

  await import(new URL("app.js", STATIC));
  await settle();
  return {press, choose, unfold, until, seen};
}

// The pages keep looking for news, so node has to be told that the test has seen enough.
export const finish = (answer) => process.stdout.write(JSON.stringify(answer), () => process.exit());
