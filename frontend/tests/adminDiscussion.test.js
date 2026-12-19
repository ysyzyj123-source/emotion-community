import {test} from 'node:test'
import assert from 'node:assert/strict'
import {groupDiscussion} from '../src/pages/adminDiscussion.js'

test('comments stay with their original thread and keep the real reply target',()=>{
  const groups=groupDiscussion([
    {reply_id:1,author_nickname:'微光的云朵'},
    {reply_id:2,parent_id:1,author_nickname:'绿色的森林',hidden:true},
    {reply_id:3,parent_id:2,author_nickname:'温柔的晚风'},
    {reply_id:4,author_nickname:'平静的海洋',pinned:true},
  ])
  assert.deepEqual(groups.map(r=>r.reply_id),[4,1])
  assert.deepEqual(groups[1].children.map(r=>r.reply_id),[2,3])
  assert.equal(groups[1].children[1].reply_to_nickname,'绿色的森林')
  assert.equal(groups[1].children[0].hidden,true)
})

test('missing parents and malformed cycles do not lose or duplicate comments',()=>{
  const rows=[{reply_id:1,parent_id:99},{reply_id:2,parent_id:3},{reply_id:3,parent_id:2}]
  const groups=groupDiscussion(rows)
  assert.deepEqual(groups.flatMap(r=>[r.reply_id,...r.children.map(c=>c.reply_id)]).sort(),[1,2,3])
})
