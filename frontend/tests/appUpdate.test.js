import {test} from 'node:test'
import assert from 'node:assert/strict'
import {shouldUpdate,bytesText,versionLabel} from '../src/appUpdate.js'

test('Android update compares integer versionCode only',()=>{
  assert.equal(shouldUpdate(12,13),true)
  assert.equal(shouldUpdate(13,13),false)
  assert.equal(shouldUpdate(14,13),false)
  assert.equal(shouldUpdate('12','13'),true)
  assert.equal(shouldUpdate(undefined,13),false)
  assert.equal(shouldUpdate(12,undefined),false)
})

test('Android update formats size and version labels',()=>{
  assert.equal(bytesText(0),'')
  assert.equal(bytesText(4567890),'4.36 MB')
  assert.equal(bytesText(2048),'2 KB')
  assert.equal(versionLabel({versionName:'1.0.12',versionCode:13}),'1.0.12（13）')
  assert.equal(versionLabel({version_name:'1.0.12',version_code:13}),'1.0.12（13）')
})
