import assert from 'node:assert/strict'
import {test} from 'node:test'
import {readFileSync,existsSync} from 'node:fs'
import {stripTypeScriptTypes} from 'node:module'
const candidate=new URL('../../src/lib/innova-storage/dell-upload-client.ts',import.meta.url)
const source=readFileSync(existsSync(candidate)?candidate:new URL('./dell-upload-client.ts',import.meta.url),'utf8')
const {createUploadTasks,runUploadQueue}=await import('data:text/javascript,'+encodeURIComponent(stripTypeScriptTypes(source)))
const P='11111111-1111-4111-8111-111111111111',U='22222222-2222-4222-8222-222222222222',E='33333333-3333-4333-8333-333333333333'
const files=[new File(['a'],'one.txt',{type:'text/plain'}),new File(['b'],'two.txt',{type:'text/plain'})]
const m={title:'Evidencia',type:'documento',tags:['ciencia']}
function fixture(){
 const calls={hash:0,grant:0,transfer:0,publish:0}
 let failTransfer=false,failPublish=false
 const deps={
  hash:async()=>{calls.hash++;return 'a'.repeat(64)},
  grant:async b=>{calls.grant++;assert.equal(b.project_id,P);return {grant:'g'.repeat(64),upload_id:U,evidence_id:E,expires_in:300}},
  transfer:async(f,g,progress)=>{calls.transfer++;assert.equal(g,'g'.repeat(64));progress(50);if(failTransfer)throw Error('offline');return {receipt:'r'.repeat(64),upload_id:U,evidence_id:E}},
  publish:async b=>{calls.publish++;assert.equal(b.receipt,'r'.repeat(64));if(failPublish)throw Error('temporary failure');return {status:'published',evidence_id:E}}
 }
 return {calls,deps,setTransfer:v=>failTransfer=v,setPublish:v=>failPublish=v}
}
const noop=()=>{}
test('one separate evidence per file, titles preserved with suffix',()=>{const t=createUploadTasks(files,m);assert.equal(t.length,2);assert.equal(t[0].metadata.title,'Evidencia (1/2)');assert.equal(t[1].metadata.title,'Evidencia (2/2)');assert.deepEqual(t[0].metadata.tags,m.tags)})
test('validate size and number',()=>{for(const f of [[],Array(11).fill(files[0]),[new File([],'empty')],[new File([new Uint8Array(1048577)],'large')]])assert.throws(()=>createUploadTasks(f,m))})
test('sequential queue completes and skips completed on rerun',async()=>{const t=createUploadTasks(files,m),f=fixture();assert.equal(await runUploadQueue(t,P,noop,f.deps),true);assert.deepEqual(f.calls,{hash:2,grant:2,transfer:2,publish:2});assert.equal(await runUploadQueue(t,P,noop,f.deps),true);assert.equal(f.calls.transfer,2);assert.ok(t.every(x=>x.stage==='complete'&&!x.grant&&!x.receipt))})
test('network retry reuses same grant and does not upload remaining files early',async()=>{const t=createUploadTasks(files,m),f=fixture();f.setTransfer(true);assert.equal(await runUploadQueue(t,P,noop,f.deps),false);assert.equal(t[1].stage,'pending');assert.equal(f.calls.grant,1);f.setTransfer(false);assert.equal(await runUploadQueue(t,P,noop,f.deps),true);assert.equal(f.calls.grant,2);assert.equal(f.calls.transfer,3)})
test('publication retry reuses receipt without resending bytes',async()=>{const t=createUploadTasks([files[0]],m),f=fixture();f.setPublish(true);assert.equal(await runUploadQueue(t,P,noop,f.deps),false);assert.ok(t[0].receipt);f.setPublish(false);assert.equal(await runUploadQueue(t,P,noop,f.deps),true);assert.deepEqual(f.calls,{hash:1,grant:1,transfer:1,publish:2})})
test('reject mismatched Dell receipt before publication',async()=>{const t=createUploadTasks([files[0]],m),f=fixture();f.deps.transfer=async()=>({receipt:'r'.repeat(64),upload_id:E,evidence_id:E});assert.equal(await runUploadQueue(t,P,noop,f.deps),false);assert.equal(f.calls.publish,0)})
test('reject invalid publication confirmation',async()=>{const t=createUploadTasks([files[0]],m),f=fixture();f.deps.publish=async()=>({status:'published',evidence_id:U});assert.equal(await runUploadQueue(t,P,noop,f.deps),false);assert.equal(t[0].stage,'error');assert.ok(t[0].receipt)})
test('invalid project rejected before any call',async()=>{const t=createUploadTasks(files,m),f=fixture();await assert.rejects(runUploadQueue(t,'bad',noop,f.deps));assert.equal(f.calls.grant,0)})
