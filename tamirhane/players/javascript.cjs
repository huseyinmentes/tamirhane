// Play the example of a bug report one statement at a time and say what each one did.
//
// Runs inside the sandbox, from the repository's root: `node --expose-internals javascript.cjs example.mjs`.
// Every statement's code (with the comments that follow it, where reports like to write what they expect) and
// everything it said come back as one line of JSON.
"use strict";

const {readFileSync, writeFileSync} = require("node:fs");
const {pathToFileURL} = require("node:url");
const {inspect} = require("node:util");
const acorn = require("internal/deps/acorn/acorn/dist/acorn");  // the parser that Node itself carries

const MARK = "TAMIRHANE-STEP ";
const file = process.argv[2];
const source = readFileSync(file, "utf8");
const reply = process.stdout.write.bind(process.stdout);
let heard = "";
for (const stream of [process.stdout, process.stderr]) {
  stream.write = (chunk) => {
    heard += typeof chunk === "string" ? chunk : Buffer.from(chunk).toString("utf8");
    return true;
  };
}

// Control characters as text: an escape sequence in the answer is what the reader has to see.
const shown = (text) => text.replace(/[\x00-\x08\x0b-\x1f\x7f]/g, (c) => `\\x${c.charCodeAt(0).toString(16).padStart(2, "0")}`);
// What the player itself has to say starts on a line of its own.
const say = (text) => { heard += `${heard && !heard.endsWith("\n") ? "\n" : ""}${text}\n`; };

function answer(code, error) {
  if (error) say(error.reason instanceof Error ? `${error.reason.name}: ${error.reason.message}` : `${inspect(error.reason)} was thrown`);
  reply(`${MARK}${JSON.stringify({code: code.trim(), said: shown(heard), raised: Boolean(error)})}\n`);
  heard = "";
}

let codes = [];
let at = 0;
globalThis.__step = async (run) => {
  let error;
  try {
    const value = run && await run();
    if (value !== undefined) say(inspect(value, {depth: 6, breakLength: 120, maxStringLength: 20000}));
  } catch (reason) {
    error = {reason};
  }
  answer(codes[at++], error);
};

(async () => {
  let body;
  try {
    body = acorn.parse(source, {ecmaVersion: "latest", sourceType: "module", allowAwaitOutsideFunction: true}).body;
  } catch (reason) {
    answer(source, {reason});
    return;
  }
  const starts = [...body.map((node) => node.start), source.length];
  codes = body.map((node, i) => source.slice(starts[i], starts[i + 1]));
  // An expression becomes a question whose answer is heard; anything else runs as it stands.
  const program = body.map((node) => node.type === "ExpressionStatement"
    ? `await __step(async () => (${source.slice(node.expression.start, node.expression.end)}));`
    : `${source.slice(node.start, node.end)}\nawait __step();`);
  writeFileSync(file, program.join("\n"));
  try {
    await import(pathToFileURL(file));
  } catch (reason) {
    answer(codes[at], {reason});  // a declaration that fails ends the example: what comes after it needs it
  }
})();
