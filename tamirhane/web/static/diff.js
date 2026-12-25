// A unified diff as rows of text. Nothing from the diff is ever parsed as markup.

import {count, h} from "./util.js";

const SHOWN = 400;  // lines drawn before the rest is asked for

function rows(text) {
  const out = [];
  let inHeader = false;
  for (const line of text.replace(/\n$/, "").split("\n")) {
    if (line.startsWith("diff --git ")) {
      const names = / b\/(.+)$/.exec(line);
      out.push(["file", names ? names[1] : line.slice(11)]);
      inHeader = true;
    } else if (line.startsWith("@@")) {
      out.push(["hunk", line]);
      inHeader = false;
    } else if (inHeader) {
      if (line.startsWith("new file mode")) out.push(["hunk", "yeni dosya"]);
      else if (line.startsWith("deleted file mode")) out.push(["hunk", "dosya silindi"]);
      else if (line.startsWith("Binary files") || line.startsWith("GIT binary patch")) out.push(["hunk", "ikili dosya"]);
    } else if (line.startsWith("+")) out.push(["ln add", line]);
    else if (line.startsWith("-")) out.push(["ln del", line]);
    else if (line.startsWith("\\")) out.push(["hunk", "dosyanın sonunda satır sonu yok"]);
    else out.push(["ln", line || " "]);
  }
  return out;
}

export function diff(text) {
  if (!text || !text.trim()) return h("p", {class: "muted"}, "Değişiklik boş.");
  const all = rows(text);
  const box = h("div", {class: "diff", tabindex: "0", role: "group", "aria-label": "Değişiklik"});
  const draw = (items) => items.map(([kind, line]) => h("div", {class: kind}, line));
  box.append(...draw(all.slice(0, SHOWN)));
  if (all.length > SHOWN) {
    const more = h("div", {class: "more"}, h("button", {type: "button", class: "link", onclick: () => {
      more.remove();
      box.append(...draw(all.slice(SHOWN)));
    }}, `Kalan ${count(all.length - SHOWN)} satırı göster`));
    box.append(more);
  }
  return box;
}

export function changed(text) {
  let added = 0;
  let removed = 0;
  const files = new Set();
  for (const [kind, line] of rows(text || "")) {
    if (kind === "file") files.add(line);
    else if (kind === "ln add") added += 1;
    else if (kind === "ln del") removed += 1;
  }
  return {files: [...files], added, removed};
}
