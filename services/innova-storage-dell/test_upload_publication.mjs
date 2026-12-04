import assert from 'node:assert/strict'
import {test} from 'node:test'
import {existsSync,readFileSync} from 'node:fs'
import {stripTypeScriptTypes} from 'node:module'
const candidate=new URL('../../src/lib/innova-storage/upload-publication.ts',import.meta.url)
const source=readFileSync(existsSync(candidate)?candidate:new URL('./upload-publication.ts',import.meta.url),'utf8')
const {parsePublication}=await import('data:text/javascript,'+encodeURIComponent(stripTypeScriptTypes(source)))
const valid={receipt:'fixture',metadata:{title:' Prueba ',type:'documento',tags:['ciencia'],drive_url:'https://example.invalid/file',reflexion_aprendizaje:'Aprendizaje',steam_version_number:2}}
test('educational fields retained',()=>{const v=parsePublication(valid);assert.equal(v.metadata.title,'Prueba');assert.equal(v.metadata.steam_version_number,2);assert.deepEqual(v.metadata.tags,['ciencia']);assert.equal(v.metadata.reflexion_aprendizaje,'Aprendizaje')})
test('reject forged file identity and unknown fields',()=>{for(const k of ['file_url','file_size','created_by','project_id','id','sha256','role'])assert.throws(()=>parsePublication({...valid,metadata:{...valid.metadata,[k]:'bad'}}))})
test('reject invalid external URLs',()=>{for(const u of ['javascript:alert(1)','http://example.invalid','https://u:p@example.invalid','data:text/html,a'])assert.throws(()=>parsePublication({...valid,metadata:{...valid.metadata,drive_url:u}}))})
test('reject malformed type and tags',()=>{for(const m of [{type:'x'},{title:' '},{tags:['a',2]},{steam_version_number:1.5},{description:'x'.repeat(4001)}])assert.throws(()=>parsePublication({...valid,metadata:{...valid.metadata,...m}}))})
test('bounded metadata and receipt',()=>{assert.throws(()=>parsePublication({...valid,receipt:'x'.repeat(8193)}));assert.throws(()=>parsePublication({...valid,metadata:{...valid.metadata,description:'á'.repeat(4000),dificultad:'á'.repeat(4000)}}))})
