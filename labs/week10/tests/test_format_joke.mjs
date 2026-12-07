// Local check of the "Format Joke" Code node (Run Once for Each Item).
// Extracts jsCode from the built workflow JSON and runs it once per input item,
// exactly like n8n does for runOnceForEachItem.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const wf = JSON.parse(readFileSync(join(here, '..', 'agent-built-joke-formatter.json'), 'utf8'));
const codeNode = wf.nodes.find((n) => n.name === 'Format Joke');
if (!codeNode) throw new Error('Format Joke node missing');
if (codeNode.parameters.mode !== 'runOnceForEachItem') {
  throw new Error(`wrong mode: ${codeNode.parameters.mode}`);
}

const run = new Function('$json', codeNode.parameters.jsCode);

const sample = {
  type: 'general',
  setup: 'What did the ocean say to the beach?',
  punchline: 'Nothing, it just waved.',
  id: 123,
};

const jokeApiSample = {
  error: false,
  type: 'twopart',
  setup: 'Why did the Python programmer not respond to the foreign mails?',
  delivery: 'Because his interpreter was busy collecting garbage.',
  id: 456,
};

const cases = [
  ['1 item, live API shape', [sample], 1],
  ['1 item, JokeAPI v2 shape', [jokeApiSample], 1],
  ['1 item, raw GitHub text wrapper', [{ data: JSON.stringify(sample) }], 1],
  ['3 items', [sample, { ...sample, id: 2, setup: 'A', punchline: 'B' }, { ...sample, id: 3 }], 3],
  ['HTTP failed -> fallback item', [{ error: { message: '503 Service Unavailable' } }], 1],
];

let failures = 0;
const payloadOf = (item) => {
  if (typeof item.data === 'string') {
    try { return JSON.parse(item.data); } catch { return {}; }
  }
  return item;
};
for (const [label, items, expectedCount] of cases) {
  const out = items.map((item) => run(item));
  const bad = out.filter((o) => !o || typeof o !== 'object' || !o.json || typeof o.json.joke_text !== 'string');
  const countOk = out.length === expectedCount;
  const p = payloadOf(items[0]);
  const expectedText = p.setup && (p.punchline || p.delivery)
    ? `${p.setup} — ${p.punchline || p.delivery}`
    : null;
  const textOk = expectedText === null || out[0].json.joke_text === expectedText;
  const ok = bad.length === 0 && countOk && textOk;
  if (!ok) failures++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}`);
  console.log('      in :', JSON.stringify(items[0]).slice(0, 90));
  console.log('      out:', JSON.stringify(out[0]));
  if (out.length > 1) console.log(`      ${out.length} output items, all shaped {json:{joke_text}}`);
}

if (failures) {
  console.error(`\n${failures} case(s) failed`);
  process.exit(1);
}
console.log('\nAll Format Joke cases passed.');
