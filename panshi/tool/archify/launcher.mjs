#!/usr/bin/env node
// Thin architecture-only CLI over a trimmed archify renderer tree.
// Generated build output; source of truth is panshi/tool/archify/launcher.mjs.
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const renderer = path.join(root, 'renderers', 'architecture', 'render-architecture.mjs');
const USAGE = [
  'Usage: archify render architecture <input.json> [output.html]',
  '[--quality standard|showcase] [--repo-root path]',
].join(' ');

function fail(message, code = 2) {
  console.error(message);
  process.exit(code);
}

function parseRenderArgs(args) {
  if (args.length < 2 || args[0] !== 'render') {
    fail(`This trimmed build supports only "render architecture".\n${USAGE}`);
  }
  if (args[1] !== 'architecture') {
    fail(`Unsupported diagram type "${args[1]}". This build supports "architecture" only.`);
  }
  const positionals = [];
  let quality;
  let repoRoot;
  for (let index = 2; index < args.length; index += 1) {
    const arg = args[index];
    if (arg === '--quality' || arg.startsWith('--quality=')) {
      const value = arg === '--quality' ? args[++index] : arg.slice('--quality='.length);
      if (value === undefined || value.startsWith('--')) fail('--quality requires a value (standard or showcase).');
      if (value !== 'standard' && value !== 'showcase') {
        fail(`Unknown quality profile "${value}". Expected standard or showcase.`);
      }
      if (quality !== undefined) fail('--quality may be given only once.');
      quality = value;
    } else if (arg === '--repo-root' || arg.startsWith('--repo-root=')) {
      const value = arg === '--repo-root' ? args[++index] : arg.slice('--repo-root='.length);
      if (value === undefined || value.startsWith('--')) fail('--repo-root requires a value.');
      if (repoRoot !== undefined) fail('--repo-root may be given only once.');
      repoRoot = value;
    } else if (arg.startsWith('--')) {
      fail(`Unknown option "${arg}".\n${USAGE}`);
    } else {
      positionals.push(arg);
    }
  }
  if (positionals.length < 1 || positionals.length > 2) fail(USAGE);
  return { input: positionals[0], output: positionals[1], quality, repoRoot };
}

const args = process.argv.slice(2);
if (args.length === 1 && (args[0] === '-h' || args[0] === '--help')) {
  console.log(USAGE);
} else if (args.length === 1 && (args[0] === '-V' || args[0] === '--version')) {
  const pkg = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'));
  console.log(`archify-architecture ${pkg.version}`);
} else {
  const parsed = parseRenderArgs(args);
  const childArgs = [renderer, parsed.input];
  if (parsed.output !== undefined) childArgs.push(parsed.output);
  const env = { ...process.env };
  if (parsed.quality !== undefined) env.ARCHIFY_QUALITY_PROFILE = parsed.quality;
  if (parsed.repoRoot !== undefined) env.ARCHIFY_REPO_ROOT = parsed.repoRoot;
  const result = spawnSync(process.execPath, childArgs, { stdio: 'inherit', env });
  if (result.error) fail(`Failed to start architecture renderer: ${result.error.message}`, 1);
  process.exit(result.status ?? 1);
}
