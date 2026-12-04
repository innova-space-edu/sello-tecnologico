import test from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
const file=existsSync(new URL('../../src/lib/innova-storage/read-grant.ts',import.meta.url))?'../../src/lib/innova-storage/read-grant.ts':'./read-grant.ts'
const {readScope,signReadGrant}=await import(file)
const E='11111111-1111-4111-8111-111111111111',U='22222222-2222-4222-8222-222222222222',A='44444444-4444-4444-8444-444444444444',V='55555555-5555-4555-8555-555555555555'
const account={uid:U,role:'estudiante',blocked:false,next:'/dashboard'}
const row={id:E,created_by:U,file_url:'/api/innova-storage/dell/evidence/'+E+'/'+A}
test('owner and admin scope',()=>{
 assert.deepEqual(readScope(E,account,row),{viewer_id:U,evidence_id:E,upload_id:A})
 assert.equal(readScope(E,{...account,uid:V},row),null)
 assert.equal(readScope(E,{...account,uid:V,role:'admin'},row).viewer_id,V)
})
test('consent, blocked, canonical reference',()=>{
 assert.equal(readScope(E,{...account,next:'/consentimiento'},row),null)
 assert.equal(readScope(E,{...account,blocked:true},row),null)
 assert.equal(readScope(E,account,{...row,file_url:row.file_url+'?x'}),null)
 assert.equal(readScope(E,account,null),null)
})
test('Node grant verifies in Python',()=>{
 const scope=readScope(E,account,row),key='a'.repeat(64),now=1800000000
 const {grant,expires_in}=signReadGrant(scope,key,now)
 assert.equal(expires_in,60)
 const p=spawnSync('python3',['-B','-c','import sys,json;from local_read_capability import verify_read_grant; print(json.dumps(verify_read_grant(sys.argv[1],sys.argv[2],int(sys.argv[3]))))',grant,key,String(now)],{cwd:new URL('.',import.meta.url),encoding:'utf8'})
 assert.equal(p.status,0,p.stderr)
 assert.equal(JSON.parse(p.stdout).viewer_id,U)
 assert.equal(JSON.parse(p.stdout).upload_id,A)
})
