import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { parseAppPath, projectBootPending } from '../../src/app/app-route.ts';
test('project deep links keep the project skeleton during session and project load, then release it', () => {
  for (const path of ['/projects/project-1', '/projects/project-1/analyze', '/projects/project-1/editor/chapter-2']) {
    const route = parseAppPath(path);
    assert.equal(projectBootPending(route, true, false, false), true, 'session restore before load');
    assert.equal(projectBootPending(route, true, true, false), true, 'overlapping restore and project loading');
    assert.equal(projectBootPending(route, false, true, false), true, 'after session, before workspace');
    assert.equal(projectBootPending(route, false, false, true), false, 'workspace loaded');
    assert.equal(projectBootPending(route, false, true, true), false, 'existing workspace reload');
    assert.equal(projectBootPending(route, false, false, false), false, 'settled error is not an endless skeleton');
  }
  assert.equal(projectBootPending(parseAppPath('/workbench'), true, false, false), false);
});
test('App wiring guards restored projects before global content can mount', () => {
  const app = readFileSync(new URL('../../src/app/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /if \(sessionBoot\) \{\s*if \(projectBoot && !bootError\) return <main[^>]*data-testid="project-boot-skeleton"/);
  assert.match(app, /const openingProject = projectBoot;/);
  assert.match(app, /!missing && !denied && !openingProject && \(!workspace \|\| nav !== 'workbench'\)/);
});
