// Run with the frontend's installed dev dependencies at image build time.
// Vite transpiles JSX without catching free variables in render expressions.
import assert from 'node:assert/strict';
import { ESLint } from 'eslint';
import globals from 'globals';
import react from 'eslint-plugin-react';
import { fileURLToPath } from 'node:url';

const eslint = new ESLint({
  cwd: fileURLToPath(new URL('../', import.meta.url)),
  overrideConfigFile: true,
  overrideConfig: [{
    files: ['**/*.jsx'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: globals.browser,
    },
    plugins: { react },
    rules: { 'no-undef': 'error', 'react/jsx-no-undef': 'error' },
  }],
});
const target = 'src/pages/WorkspaceSamplePages.jsx';
// Demonstrate that the exact former regression is caught by the configured rule.
const [fixture] = await eslint.lintText(
  'export default function Example(){return <b>{alerts?.total}</b>}', { filePath: target });
assert.ok(fixture.messages.some(m => m.ruleId === 'no-undef' && m.message.includes('alerts')));
const results = await eslint.lintFiles([target, 'src/components/intel/ElectoralSituationAnalysis.jsx', 'src/components/intel/ExecutiveSituationBriefing.jsx']);
const failures = results.flatMap(r => r.messages.filter(m => m.severity === 2)
  .map(m => `${r.filePath}:${m.line}:${m.column} ${m.message} (${m.ruleId})`));
assert.deepEqual(failures, [], 'Workspace render references must all be defined');
console.log('PASS DEV2 workspace JSX render reference check (including stale alerts regression)');
