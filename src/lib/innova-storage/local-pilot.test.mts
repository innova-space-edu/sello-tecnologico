import assert from 'node:assert/strict'
import { test } from 'node:test'
const { LOCAL_DISK_GATEWAY: G, LOCAL_DISK_IDS, localMediaPath, localMediaUrl } = await import(new URL('./local-pilot.ts', import.meta.url).href) as typeof import('./local-pilot')
const id = [...LOCAL_DISK_IDS][0]
const cap = 'a'.repeat(43)
const path = '/v1/evidences/'+id+'/media/'+cap
test('valid',()=>{assert.equal(localMediaUrl(id,G+path),true)})
test('other evidence',()=>{assert.equal(localMediaUrl([...LOCAL_DISK_IDS][1],G+path),false)})
test('wrong host',()=>{assert.equal(localMediaUrl(id,'https://example.invalid'+path),false)})
test('wrong port',()=>{assert.equal(localMediaUrl(id,G.replace(':10000','')+path),false)})
test('query and fragment',()=>{assert.equal(localMediaUrl(id,G+path+'?a=1'),false);assert.equal(localMediaUrl(id,G+path+'#x'),false)})
test('unsafe path',()=>{assert.equal(localMediaPath(id,path+'/x'),false);assert.equal(localMediaPath(id,'//example.invalid'+path),false);assert.equal(localMediaPath(id,path.slice(0,-1)),false)})
test('userinfo',()=>{assert.equal(localMediaUrl(id,G.replace('https://','https://u@')+path),false)})
