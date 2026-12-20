import {test} from 'node:test'
import assert from 'node:assert/strict'
import {day,summary} from '../src/pages/care.js'
test('Beijing calendar and teacher actions only',()=>{
 const t='2026-12-19T16:10:00Z'
 assert.equal(day(t),'2026-12-20')
 const s=summary([{status:'pending',origin:'request',created:t},{status:'pending',origin:'invite',created:t},{status:'closed',rating:4},{status:'closed',rating:null}],[{status:'confirmed',starts_at:'2026-12-20T16:20:00Z'}],Date.parse(t)+86400000)
 assert.deepEqual([s.late.length,s.pending.length,s.today.length,s.count,s.closed,s.average],[1,1,1,1,2,'4.0'])
})
