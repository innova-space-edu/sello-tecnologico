import assert from 'node:assert/strict'
import {test} from 'node:test'
import {spawnSync} from 'node:child_process'
import {createHash,createHmac} from 'node:crypto'
import {existsSync,readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
const source=new URL('../../src/lib/innova-storage/upload-receipt.ts',import.meta.url)
const root=existsSync(source)?new URL('../../src/lib/innova-storage/',import.meta.url):new URL('.',import.meta.url)
const grantCode=readFileSync(new URL('upload-grant.ts',root),'utf8')
const grantUrl='data:text/javascript,'+encodeURIComponent((await import('node:module')).stripTypeScriptTypes(grantCode))
const receiptCode=readFileSync(new URL('upload-receipt.ts',root),'utf8').replace("'./upload-grant'",JSON.stringify(grantUrl))
const {verifyUploadReceipt}=await import('data:text/javascript,'+encodeURIComponent((await import('node:module')).stripTypeScriptTypes(receiptCode)))
const key='b'.repeat(64)
const uid='11111111-1111-4111-8111-111111111111'
const pid='22222222-2222-4222-8222-222222222222'
const eid='33333333-3333-4333-8333-333333333333'
const upload='44444444-4444-4444-8444-444444444444'
const c={actor_id:uid,project_id:pid,resource_id:eid,upload_id:upload,bucket:'evidencias',operation:'create',filename:'archivo.txt',mime:'text/plain',size:7,sha256:createHash('sha256').update('fixture').digest('hex')}
const python=spawnSync('python3',['-B','-c','import sys,json;from local_upload_receipt import sign_receipt;p=json.load(sys.stdin);print(sign_receipt(p["claim"],dict(p["claim"],version=1,encrypted_sha256="c"*64),p["key"],1000))'],{cwd:fileURLToPath(new URL('.',import.meta.url)),input:JSON.stringify({claim:c,key}),encoding:'utf8'})
assert.equal(python.status,0,python.stderr)
const receipt=python.stdout.trim()
test('Python receipt verified by TypeScript',()=>{const r=verifyUploadReceipt(receipt,key,uid,1001);assert.equal(r.uploadId,upload);assert.equal(r.evidenceId,eid);assert.equal(r.intent.project_id,pid);assert.equal(r.cipherSha,'c'.repeat(64))})
test('reject wrong user, key and expiration',()=>{
 for(const [k,u,t] of [[key,eid,1001],['a'.repeat(64),uid,1001],[key,uid,1900],[key,uid,980]])assert.throws(()=>verifyUploadReceipt(receipt,k,u,t))
})
test('reject altered receipt',()=>{const [p,m]=receipt.split('.');assert.throws(()=>verifyUploadReceipt(p+'.'+(m[0]==='a'?'b':'a')+m.slice(1),key,uid,1001))})
test('reject valid signature with invalid audience',()=>{
 const r=JSON.parse(Buffer.from(receipt.split('.')[0],'base64url'));r.aud='wrong'
 const p=Buffer.from(JSON.stringify(r)).toString('base64url')
 const m=createHmac('sha256',Buffer.from(key,'hex')).update('crealab-receipt-v1.'+p).digest('base64url')
 assert.throws(()=>verifyUploadReceipt(p+'.'+m,key,uid,1001))
})
