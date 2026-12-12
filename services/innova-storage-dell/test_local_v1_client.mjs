import test from 'node:test'
import assert from 'node:assert/strict'
import {existsSync} from 'node:fs'
const path=existsSync(new URL('../../src/lib/innova-storage/local-v1-client.ts',import.meta.url))?'../../src/lib/innova-storage/local-v1-client.ts':'./local-v1-client.ts'
const {localUploadId,isLocalReference,previewMime,downloadName,fetchLocalEvidence}=await import(path)
const E='11111111-1111-4111-8111-111111111111',A='44444444-4444-4444-8444-444444444444'
const ev={id:E,file_url:'/api/innova-storage/dell/evidence/'+E+'/'+A,file_size:4,file_type:'image/png'}
const T='aaaaaaa.bbbbbbb.ccccccc',G='a'.repeat(64)+'.'+'b'.repeat(43)
const signal=new AbortController().signal
const okGrant=()=>Response.json({grant:G,expires_in:60})
const okFile=(type='image/png',data='1234',headers={})=>new Response(data,{headers:{'content-type':type,'content-length':'4',...headers}})
function fake(grant=okGrant,file=okFile){
 const calls=[]
 return {calls,fetcher:async (url,opts)=>{calls.push({url,opts});return calls.length===1?grant():file()}}
}
test('canonical reference, invalid marker remains private',()=>{
 assert.equal(localUploadId(E,ev.file_url),A);assert.equal(localUploadId(E,ev.file_url+'?x'),null)
 assert.equal(isLocalReference(ev.file_url+'?x'),true);assert.equal(isLocalReference('https://legacy.example'),false)
})
test('authenticated transfer uses fixed destinations and header-only credentials',async()=>{
 const f=fake();const r=await fetchLocalEvidence(ev,T,signal,f.fetcher)
 assert.equal(await r.blob.text(),'1234');assert.equal(r.preview,'image/png')
 assert.equal(f.calls[0].url,'/api/innova-storage/read-grant/'+E)
 assert.equal(f.calls[1].url,'https://servidordebian.tailef3faa.ts.net:10000/v1/local-v1/evidences/'+E+'/content')
 assert.equal(f.calls[1].opts.headers.Authorization,'Bearer '+T)
 assert.equal(f.calls[1].opts.headers['X-CreaLab-Read-Grant'],G)
 assert.equal(f.calls[1].opts.redirect,'error');assert.equal(f.calls[1].opts.credentials,'omit')
})
test('invalid reference, JWT and oversized metadata never send requests',async()=>{
 const f=fake()
 for(const [e,t] of [[{...ev,file_url:ev.file_url+'?x'},T],[ev,'bad'],[{...ev,file_size:1048577},T]])
  await assert.rejects(fetchLocalEvidence(e,t,signal,f.fetcher))
 assert.equal(f.calls.length,0)
})
test('grant denial and malformed grant never send file request',async()=>{
 for(const g of [()=>new Response('',{status:403}),()=>Response.json({grant:G,expires_in:300}),()=>Response.json({grant:'bad',expires_in:60})]){
  const f=fake(g);await assert.rejects(fetchLocalEvidence(ev,T,signal,f.fetcher));assert.equal(f.calls.length,1)
 }
})
test('reject mismatched length, oversized stream, short stream and MIME',async()=>{
 for(const file of [()=>okFile('image/png','1234',{'content-length':'5'}),()=>okFile('image/png','12345'),()=>okFile('image/png','12'),()=>okFile('text/html'),()=>new Response('',{status:404})]){
  const f=fake(okGrant,file);await assert.rejects(fetchLocalEvidence(ev,T,signal,f.fetcher));assert.equal(f.calls.length,2)
 }
})
test('PDF, SVG, HTML download only; no active same-origin blobs',async()=>{
 for(const [declared,served] of [['application/pdf','application/pdf'],['image/svg+xml','application/octet-stream'],['text/html','application/octet-stream']]){
  const f=fake(okGrant,()=>okFile(served));const r=await fetchLocalEvidence({...ev,file_type:declared},T,signal,f.fetcher)
  assert.equal(r.preview,null);assert.equal(r.blob.type,'application/octet-stream');assert.equal(previewMime(declared),null)
 }
})
test('safe download names',()=>{assert.equal(downloadName('../x'),'archivo');assert.equal(downloadName('a.pdf'),'a.pdf');assert.equal(downloadName('..'),'archivo')})
