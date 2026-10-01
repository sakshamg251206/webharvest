import assert from 'node:assert/strict';
import { test } from 'node:test';

import { MAX_FIELDS, addFields, parseFieldInput } from '../js/fields.js';

test('parseFieldInput splits on newlines, commas and semicolons', () => {
  assert.deepEqual(parseFieldInput(' Title,  Price\nImage   URL ;Rating,, '), [
    'Title',
    'Price',
    'Image URL',
    'Rating',
  ]);
  assert.deepEqual(parseFieldInput(''), []);
  assert.deepEqual(parseFieldInput(undefined), []);
});

test('addFields skips case-insensitive duplicates', () => {
  const { fields, rejected } = addFields(['Title'], ['title', 'Price', 'PRICE']);
  assert.deepEqual(fields, ['Title', 'Price']);
  assert.deepEqual(rejected, []);
});

test('addFields enforces the maximum number and length', () => {
  const many = Array.from({ length: MAX_FIELDS + 2 }, (_, i) => `Field ${i}`);
  const { fields, rejected } = addFields([], many);
  assert.equal(fields.length, MAX_FIELDS);
  assert.equal(rejected.length, 2);

  const long = addFields([], ['x'.repeat(81)]);
  assert.deepEqual(long.fields, []);
  assert.equal(long.rejected.length, 1);
});
