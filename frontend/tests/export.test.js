import assert from 'node:assert/strict';
import { test } from 'node:test';

import { datasetFilename, escapeCsvValue, toCSV, toJSON } from '../js/export.js';

test('escapeCsvValue quotes commas, quotes and newlines', () => {
  assert.equal(escapeCsvValue('plain'), 'plain');
  assert.equal(escapeCsvValue('a,b'), '"a,b"');
  assert.equal(escapeCsvValue('say "hi"'), '"say ""hi"""');
  assert.equal(escapeCsvValue('line\nbreak'), '"line\nbreak"');
});

test('escapeCsvValue renders missing values as empty cells', () => {
  assert.equal(escapeCsvValue(null), '');
  assert.equal(escapeCsvValue(undefined), '');
});

test('escapeCsvValue neutralises spreadsheet formulas', () => {
  assert.equal(escapeCsvValue('=HYPERLINK("x")'), '"\'=HYPERLINK(""x"")"');
  assert.equal(escapeCsvValue('+cmd'), "'+cmd");
  assert.equal(escapeCsvValue('@SUM(A1)'), "'@SUM(A1)");
  assert.equal(escapeCsvValue('-cmd'), "'-cmd");
});

test('escapeCsvValue keeps negative numbers intact', () => {
  assert.equal(escapeCsvValue('-12.5'), '-12.5');
});

test('toCSV writes a header and one line per row in field order', () => {
  const csv = toCSV(
    ['Title', 'Price'],
    [
      { Price: '£10', Title: 'A, B' },
      { Title: 'C', Price: null },
    ],
  );
  assert.equal(csv, 'Title,Price\r\n"A, B",£10\r\nC,\r\n');
});

test('toJSON pretty-prints rows', () => {
  assert.equal(toJSON([{ a: 1 }]), '[\n  {\n    "a": 1\n  }\n]\n');
});

test('datasetFilename derives a safe name from the URL', () => {
  const date = new Date('2026-01-31T12:00:00Z');
  assert.equal(
    datasetFilename('https://www.Books.toscrape.com/a?b=1', 'csv', date),
    'books-toscrape-com-2026-01-31.csv',
  );
  assert.equal(datasetFilename('not a url', 'json', date), 'dataset-2026-01-31.json');
});
