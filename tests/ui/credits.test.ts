import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { CREDITS } from '../../src/ui/credits';

/** Rows of the table: work, author, licence, source, use. */
const rows = readFileSync('src/character/assets/CREDITS.md', 'utf8').split('\n').filter((l) => l.startsWith('| ') && l.includes('<http'))
  .map((l) => l.split('|').map((c) => c.trim()).slice(1));

test('every work in the character credits is on the credits page, with author, licence, source and the note that it was changed', () => {
  expect(rows.length).toBeGreaterThan(8);
  const people = CREDITS.find((g) => g.title === 'credits.people')!;
  expect(people.note).toBeDefined();
  for (const [work, author, licence, source] of rows) {
    const url = source!.slice(1, -1);
    const e = people.entries.find((x) => x.source === url);
    expect(e, `${work} is missing from src/ui/credits.ts`).toBeDefined();
    expect(e!.name.replace(/[“”]/g, '"')).toBe(work);
    expect(e!.by).toBe(author);
    expect(licence).toContain(e!.licence);
    expect(e!.text).toMatch(/^(\/assets\/|https:\/\/)/);
  }
});
