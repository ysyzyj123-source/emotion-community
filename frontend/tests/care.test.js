import {test} from 'node:test'
import assert from 'node:assert/strict'
import {day,summary,messageSender} from '../src/pages/care.js'
test('Beijing calendar and teacher actions only',()=>{
 const t='2026-12-19T16:10:00Z'
 assert.equal(day(t),'2026-12-20')
 const s=summary([{status:'pending',origin:'request',created:t},{status:'pending',origin:'invite',created:t},{status:'closed',rating:4},{status:'closed',rating:null}],[{status:'confirmed',starts_at:'2026-12-20T16:20:00Z'}],Date.parse(t)+86400000)
 assert.deepEqual([s.late.length,s.pending.length,s.today.length,s.count,s.closed,s.average],[1,1,1,1,2,'4.0'])
})

test('own chat messages use the signed-in account name even with legacy aliases',()=>{
 const legacy={student:'清风的RRNDIQ',teacher:'张老师',origin:'request'}
 const student={role:'student',name:'00的00'}
 const teacher={role:'teacher',name:'张老师'}
 assert.equal(messageSender({sender:'student'},legacy,student),'00的00（我）')
 assert.equal(messageSender({sender:'teacher'},legacy,student),'张老师')
 const current={...legacy,student:'星空的海洋'}
 assert.equal(messageSender({sender:'student'},current,teacher),'星空的海洋')
 assert.equal(messageSender({sender:'teacher'},current,teacher),'张老师（我）')
 assert.equal(messageSender({sender:'student'},{...legacy,origin:'invitation'},teacher),legacy.student)
})
