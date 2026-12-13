import assert from 'node:assert/strict';
import { test } from 'node:test';
import { getValidCitationLineRange } from './CodeViewerDrawer';

test('citation line range is only usable when it fits the loaded source', () => {
  assert.deepEqual(getValidCitationLineRange([2, 3], 'one\ntwo\nthree'), [2, 3]);
  assert.equal(getValidCitationLineRange([2, 4], 'one\ntwo\nthree'), null);
  assert.equal(getValidCitationLineRange([1, 6], 'one\ntwo\nthree'), null);
  assert.equal(getValidCitationLineRange([1, 1], ''), null);
  assert.equal(getValidCitationLineRange([1, 1], null), null);
  assert.equal(getValidCitationLineRange(null, 'one'), null);
  assert.equal(getValidCitationLineRange([3, 2], 'one\ntwo\nthree'), null);
  assert.equal(getValidCitationLineRange([1.5, 2], 'one\ntwo'), null);
  assert.equal(getValidCitationLineRange([1, 2.5], 'one\ntwo'), null);
});
