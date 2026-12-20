import {test} from 'node:test'
import assert from 'node:assert/strict'
import {visiblePostTags} from '../src/pages/postTags.js'

test('campus role stories keep a creation label without the internal sample tag',()=>{
  assert.equal(visiblePostTags('#模拟演示 #校园故事'),'#校园故事（角色创作）')
  assert.equal(visiblePostTags('#校园故事 #模拟演示 #期末'),'#校园故事（角色创作） #期末')
})

test('ordinary student tags and other demo data are unaffected',()=>{
  for(const tags of ['#学业 #生活','#校园故事','#模拟演示','#模拟演示 #其他']) {
    assert.equal(visiblePostTags(tags),tags)
  }
  assert.equal(visiblePostTags(null),'')
})
