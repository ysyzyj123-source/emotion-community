import {test} from 'node:test'
import assert from 'node:assert/strict'
import {formatBeijing} from '../src/time.js'

test('UTC messages display in Beijing time across midnight and offsets',()=>{
  assert.equal(formatBeijing('2026-12-20T16:39:00Z'),'2026-12-21 00:39')
  assert.equal(formatBeijing('2026-12-21T01:39:00+09:00'),'2026-12-21 00:39')
  assert.equal(formatBeijing('2026-12-21T00:39:00+08:00'),'2026-12-21 00:39')
  assert.equal(formatBeijing(null),'')
  assert.equal(formatBeijing('invalid'),'')
})
