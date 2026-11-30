import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const packager = path.join(root, 'editors', 'claude', 'package.py');
const python = ['python', 'python3', 'py'].find(cmd => spawnSync(cmd, ['--version'], { encoding: 'utf8' }).status === 0);

function build(dir, name) {
  const out = path.join(dir, name);
  const run = spawnSync(python, ['-I', '-B', packager, '--out', out], { encoding: 'utf8' });
  assert.equal(run.status, 0, run.stderr);
  return { report: JSON.parse(run.stdout), bytes: fs.readFileSync(out) };
}

test('Claude package is deterministic, versioned from package.json and runs the CLI from scripts/', { skip: !python && 'Python is not available' }, () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wrp-lint-claude-'));
  try {
    const first = build(dir, 'a.zip');
    const second = build(dir, 'b.zip');
    assert.deepEqual(first.bytes, second.bytes);
    const version = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8')).version;
    assert.equal(first.report.version, version);
    const listing = spawnSync(python, ['-I', '-c',
      'import json,sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);n=z.namelist();print(json.dumps({"names":n,"plugin":json.loads(z.read(".claude-plugin/plugin.json")),"package":json.loads(z.read("package.json")),"skill":z.read("skills/lint-project/SKILL.md").decode()}))',
      path.join(dir, 'a.zip')], { encoding: 'utf8' });
    assert.equal(listing.status, 0, listing.stderr);
    const zip = JSON.parse(listing.stdout);
    assert.equal(zip.plugin.version, version);
    assert.equal(zip.package.bin['wrp-lint'], 'scripts/wrp-lint.mjs');
    assert.ok(zip.names.includes('scripts/wrp-lint.mjs'));
    assert.ok(zip.names.includes('commands/wrp-lint.md'));
    assert.ok(!zip.names.some(name => name.startsWith('bin/') || name.startsWith('test/') || name.startsWith('.codex-plugin/')));
    assert.ok(!zip.names.includes('config/native-package.json'));
    assert.doesNotMatch(zip.skill, /bin\/wrp-lint\.mjs/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
