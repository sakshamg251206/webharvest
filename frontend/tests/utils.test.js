import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  formatDuration,
  isHttpUrl,
  looksLikeImageUrl,
  normalizeUrlInput,
  pluralize,
  truncate,
  validateUrlInput,
} from '../js/utils.js';

test('isHttpUrl accepts only http(s)', () => {
  assert.ok(isHttpUrl('https://example.com'));
  assert.ok(isHttpUrl('http://example.com/a'));
  assert.ok(!isHttpUrl('javascript:alert(1)'));
  assert.ok(!isHttpUrl('ftp://example.com'));
  assert.ok(!isHttpUrl('/relative'));
  assert.ok(!isHttpUrl(null));
});

test('looksLikeImageUrl checks the file extension', () => {
  assert.ok(looksLikeImageUrl('https://e.com/a/b.JPG?w=200'));
  assert.ok(!looksLikeImageUrl('https://e.com/page.html'));
});

test('normalizeUrlInput adds https:// to bare domains', () => {
  assert.equal(normalizeUrlInput(' example.com/x '), 'https://example.com/x');
  assert.equal(normalizeUrlInput('http://example.com'), 'http://example.com');
  assert.equal(normalizeUrlInput('   '), '');
});

test('validateUrlInput explains what is wrong', () => {
  assert.equal(validateUrlInput('books.toscrape.com'), '');
  assert.match(validateUrlInput(''), /Enter the address/);
  assert.match(validateUrlInput('ftp://example.com'), /http/);
  assert.match(validateUrlInput('notadomain'), /complete web address/);
});

test('formatting helpers', () => {
  assert.equal(truncate('abcdef', 4), 'abc…');
  assert.equal(truncate('abc', 4), 'abc');
  assert.equal(formatDuration(250), '250 ms');
  assert.equal(formatDuration(1530), '1.5 s');
  assert.equal(pluralize(1, 'row'), '1 row');
  assert.equal(pluralize(1200, 'row'), '1,200 rows');
});
