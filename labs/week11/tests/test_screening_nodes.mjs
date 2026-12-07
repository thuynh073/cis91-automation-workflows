// Local checks for the three Code nodes in the Week 11 applicant screener.
// Each node is extracted from the built workflow JSON and run the way n8n runs
// it (runOnceForEachItem), including 1 item, 3 items, and a malformed item.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const wf = JSON.parse(readFileSync(join(here, '..', 'lab11_applicant_screener.json'), 'utf8'));

const node = (name) => {
  const n = wf.nodes.find((x) => x.name === name);
  if (!n) throw new Error(`${name} node missing`);
  if (n.parameters.mode !== 'runOnceForEachItem') {
    throw new Error(`${name}: wrong mode ${n.parameters.mode}`);
  }
  return n;
};

let failures = 0;
function check(label, ok, detail = '') {
  if (!ok) failures++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}${detail ? `\n      ${detail}` : ''}`);
}

// ------------------------------------------------------- LLM prompt wiring --
{
  const n = wf.nodes.find((x) => x.name === 'Analyze Cover Letter');
  if (!n) throw new Error('Analyze Cover Letter node missing');
  const messages = n.parameters.messages?.messageValues || [];
  const system = messages.find((m) => m.type === 'SystemMessagePromptTemplate');
  check(
    'Analyze Cover Letter — system prompt is sent as a chat message',
    Boolean(system && system.message.includes('Return ONLY valid JSON')),
  );
  check(
    'Analyze Cover Letter — obsolete options.systemPrompt is not used',
    !n.parameters.options || n.parameters.options.systemPrompt === undefined,
  );
}

// ---------------------------------------------------------------- fixtures --
const baseline = {
  application_id: 'APP-001',
  name: 'Jordan Rivera',
  email: 'jordan@example.com',
  years_experience: 4,
  education: 'bachelors',
  certifications: ['n8n_certified', 'aws_cloud_practitioner'],
  skills: ['n8n', 'python', 'api_integration', 'sql'],
  desired_salary: 72000,
  cover_letter:
    "I am excited to apply for the Automation Specialist position. Over the past four years, I've built 30+ automated workflows for my current employer, reducing manual data processing time by 60%. I specialize in API integrations and have experience connecting CRM, ERP, and custom systems. I hold n8n and AWS certifications and am passionate about using automation to help teams focus on meaningful work rather than repetitive tasks.",
};

const aiReply = (w = 8, r = 9, s = 7) =>
  '```json\n' +
  JSON.stringify({
    writing_quality: w,
    relevance: r,
    specificity: s,
    analysis: 'Clear, specific, and relevant to the role.',
    strengths: ['concrete metrics', 'relevant tooling'],
    concerns: [],
  }) +
  '\n```';

// -------------------------------------------------------- Objective Scoring --
{
  const n = node('Objective Scoring');
  const run = new Function('$json', n.parameters.jsCode);
  const cases = [
    ['1 item, baseline', [{ body: baseline }], 1],
    [
      '3 items',
      [
        { body: baseline },
        { body: { ...baseline, application_id: 'APP-002', years_experience: 6 } },
        { body: { ...baseline, application_id: 'APP-003', skills: [] } },
      ],
      3,
    ],
    ['malformed item: no body', [{}], 1],
    ['malformed item: body null', [{ body: null }], 1],
  ];

  for (const [label, items, expected] of cases) {
    const out = items.map((item) => run(item));
    const shaped = out.every((o) => o && o.json && typeof o.json.objective_score === 'number');
    const inRange = out.every((o) => o.json.objective_score >= 0 && o.json.objective_score <= 50);
    check(
      `Objective Scoring — ${label}`,
      shaped && inRange && out.length === expected,
      `scores: ${out.map((o) => o.json.objective_score).join(', ')}`,
    );
  }

  const base = run({ body: baseline }).json;
  check(
    'Objective Scoring — baseline is 33/50 (10 exp + 7 edu + 4 certs + 12 skills)',
    base.objective_score === 33,
    `got ${base.objective_score}`,
  );
  check(
    'Objective Scoring — same qualifications, different name/email = identical score',
    run({ body: { ...baseline, name: 'Priya Sharma', email: 'priya@example.com' } }).json
      .objective_score === base.objective_score,
  );
}

// ------------------------------------------------------ Anonymize for AI ----
{
  const n = node('Anonymize for AI');
  const run = new Function('$json', n.parameters.jsCode);
  const scored = { ...baseline, objective_score: 42, objective_max: 50, objective_breakdown: [] };

  const anon = run(scored).json;
  const anonText = JSON.stringify(anon.ai_input);
  check('Anonymize — anonymized by default', anon.anonymized === true);
  check(
    'Anonymize — name and email never enter ai_input',
    !anonText.includes('Jordan') && !anonText.includes('jordan@example.com'),
    anonText,
  );
  check(
    'Anonymize — only cover letter, role, required skills are sent',
    Object.keys(anon.ai_input).sort().join(',') === 'cover_letter,required_skills,role',
  );

  const control = run({ ...scored, anonymize: false }).json;
  check(
    'Anonymize — control run exposes name but still not email',
    control.anonymized === false &&
      control.ai_input.applicant_name === 'Jordan Rivera' &&
      !JSON.stringify(control.ai_input).includes('jordan@example.com'),
  );

  const missing = run({}).json;
  check(
    'Anonymize — missing cover letter is a string, not undefined',
    typeof missing.ai_input.cover_letter === 'string' && missing.ai_input.cover_letter === '',
  );
}

// ----------------------------------------------------------- Combine Scores --
{
  const n = node('Combine Scores');
  const run = new Function('$json', '$', n.parameters.jsCode);
  const anonNode = (data) => ({ item: { json: data } });

  const scored = {
    ...baseline,
    objective_score: 42,
    objective_max: 50,
    objective_breakdown: ['Experience: 10/15 (4 years)', 'Education: 7/10'],
    anonymized: true,
  };

  const one = run({ text: aiReply(8, 9, 7) }, () => anonNode(scored)).json;
  check(
    'Combine — 42 + 24 = 66 => Strong',
    one.ai_score === 24 && one.total_score === 66 && one.recommendation.startsWith('Strong'),
    JSON.stringify({ ai: one.ai_score, total: one.total_score, rec: one.recommendation }),
  );
  check(
    'Combine — transparency note has both score sections and anonymized note',
    one.transparency_note.includes('Objective Score: 42/50') &&
      one.transparency_note.includes('AI Cover Letter Score: 24/30') &&
      one.transparency_note.includes('anonymized text'),
  );

  const control = run(
    { text: aiReply(9, 9, 8) },
    () => anonNode({ ...scored, anonymized: false }),
  ).json;
  check(
    'Combine — control run note says the AI saw the name',
    control.transparency_note.includes('CONTROL RUN'),
  );

  const bad = run({ text: 'not json at all' }, () => anonNode(scored)).json;
  check(
    'Combine — parse failure yields 0 AI points and still a valid row',
    bad.ai_score === 0 && bad.total_score === 42 && bad.concerns.includes('Parse error'),
    JSON.stringify({ ai: bad.ai_score, total: bad.total_score }),
  );

  const below = run(
    { text: aiReply(2, 2, 2) },
    () => anonNode({ ...scored, objective_score: 10 }),
  ).json;
  check(
    'Combine — low total => Review',
    below.total_score === 16 && below.recommendation.startsWith('Review'),
  );
}

if (failures) {
  console.error(`\n${failures} check(s) failed`);
  process.exit(1);
}
console.log('\nAll applicant-screener node checks passed.');
