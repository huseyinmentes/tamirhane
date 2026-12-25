// Random lines of emphasis, rendered by marked (built from this tree) and by the CommonMark reference implementation.
// Writes the numbers of the inputs that marked renders differently to the file named on the command line.
import { writeFileSync } from 'node:fs';
import { HtmlRenderer, Parser } from 'commonmark';
import { marked } from '../lib/marked.esm.js';

// A delimiter run, then text, then a run again: the shape of the report's own examples (`*a**b** c*`).
const RUNS = ['*', '*', '**', '**', '***', '_', '__'];
const TEXTS = ['a', 'b', 'a b', 'a ', ' b'];
const COUNT = 100_000;

// mulberry32: the same inputs in every run
let state = 20261225;
const random = () => {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const one = (list) => list[Math.floor(random() * list.length)];
const input = () => {
  let text = '';
  for (let left = 3 + Math.floor(random() * 4); left > 0; left--) text += one(RUNS) + (left > 1 ? one(TEXTS) : '');
  return text;
};

const parser = new Parser();
const renderer = new HtmlRenderer();
const wrong = [];
const inputs = [];
for (let i = 0; i < COUNT; i++) {
  const text = input();
  inputs.push(text);
  if (marked.parse(text).trim() !== renderer.render(parser.parse(text)).trim()) wrong.push(i);
}
writeFileSync(process.argv[2], JSON.stringify({ inputs, wrong }));
