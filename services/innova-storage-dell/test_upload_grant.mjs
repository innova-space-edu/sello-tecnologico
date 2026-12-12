import assert from 'node:assert/strict'
import {test} from 'node:test'
import {existsSync} from 'node:fs'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {createHash,createHmac} from 'node:crypto'
const candidate=new URL('../../src/lib/innova-storage/upload-grant.ts',import.meta.url)
const {parseIntent,authorizeIntent,signUploadGrant}=await import(existsSync(candidate)?candidate.href:new URL('./upload-grant.ts',import.meta.url).href)
const key='a'.repeat(64) // fixture, never deploy
const uid='11111111-1111-4111-8111-111111111111'
const project='22222222-2222-4222-8222-222222222222'
const evidence='33333333-3333-4333-8333-333333333333'
const other='44444444-4444-4444-8444-444444444444'
const data='fixture'
const sha256=createHash('sha256').update(data).digest('hex')
const intent={operation:'create',project_id:project,evidence_id:null,filename:'evidencia.txt',mime:'text/plain',size:data.length,sha256}
const account={uid,role:'estudiante',blocked:false,next:'/dashboard'}
const replacement={...intent,operation:'replace',evidence_id:evidence}
const checks={canEditProject:async(id,user)=>id===project&&user===uid,evidence:async()=>({id:evidence,project_id:project,created_by:uid})}
test('owner or authorized editor can create',async()=>assert.equal(await authorizeIntent(parseIntent(intent),account,checks),true))
test('denies unrelated project',async()=>assert.equal(await authorizeIntent({...intent,project_id:other},account,checks),false))
test('blocked and consent-pending accounts denied',async()=>{
 for(const a of [{...account,blocked:true},{...account,next:'/consentimiento'},{...account,next:'/autorizacion-pendiente'}])assert.equal(await authorizeIntent(intent,a,checks),false)
})
test('replacement cannot move projects or modify another students evidence',async()=>{
 assert.equal(await authorizeIntent(replacement,account,checks),true)
 assert.equal(await authorizeIntent(replacement,account,{...checks,evidence:async()=>({id:evidence,project_id:other,created_by:uid})}),false)
 assert.equal(await authorizeIntent(replacement,account,{...checks,evidence:async()=>({id:evidence,project_id:project,created_by:other})}),false)
 assert.equal(await authorizeIntent(replacement,{...account,role:'docente'},{...checks,evidence:async()=>({id:evidence,project_id:project,created_by:other})}),true)
})
test('rejects unexpected fields and malformed metadata',()=>{
 for(const bad of [{...intent,actor_id:other},{...intent,size:1048577},{...intent,filename:'../a'},{...intent,mime:'x'},{...intent,sha256:'z'.repeat(64)},{...intent,evidence_id:evidence},{...intent,operation:'replace'}])assert.throws(()=>parseIntent(bad))
})
const grant=signUploadGrant(intent,uid,key,1000)
const verifyCode=String.raw`import sys,json
from local_upload_grant import verify_grant,save_granted_upload
p=json.load(sys.stdin)
class Store:
 def put(self,*args):
  assert args[1]==p['uid'] and args[-1]==b'fixture'
  return {'saved':True,'id':args[0],'resource':args[2]}
try:
 claims=verify_grant(p['grant'],p['key'],p['now'])
 if p.get('save'): print(json.dumps(save_granted_upload(Store(),p['grant'],p['key'],p['data'].encode(),p['now'])))
 else: print(json.dumps({'actor':claims['actor_id'],'resource':claims['resource_id']}))
except ValueError: sys.exit(3)
`
function verify(g,opts={}){
 return spawnSync('python3',['-B','-c',verifyCode],{cwd:fileURLToPath(new URL('.',import.meta.url)),input:JSON.stringify({grant:g,key,now:1001,uid,data,...opts}),encoding:'utf8'})
}
test('Node-signed grant interoperates with Python verifier',()=>{
 const r=verify(grant.grant);assert.equal(r.status,0,r.stderr)
 assert.deepEqual(JSON.parse(r.stdout),{actor:uid,resource:grant.evidence_id})
})
test('body must match signed SHA and length before store receives bytes',()=>{
 const ok=verify(grant.grant,{save:true});assert.equal(ok.status,0,ok.stderr)
 assert.deepEqual(JSON.parse(ok.stdout),{saved:true,id:grant.upload_id,resource:grant.evidence_id})
 for(const bad of ['different','XXXXXXX',''])assert.equal(verify(grant.grant,{save:true,data:bad}).status,3)
})
test('expired, future and wrong key grants fail closed',()=>{
 for(const opt of [{now:1300},{now:980},{key:'b'.repeat(64)}])assert.equal(verify(grant.grant,opt).status,3)
})
test('modified signatures and other audience denied',()=>{
 const [payload,mac]=grant.grant.split('.')
 assert.equal(verify(payload+'.'+(mac[0]==='a'?'b':'a')+mac.slice(1)).status,3)
 const c=JSON.parse(Buffer.from(payload,'base64url').toString());c.aud='other'
 const p=Buffer.from(JSON.stringify(c)).toString('base64url')
 const s=createHmac('sha256',Buffer.from(key,'hex')).update('crealab-upload-v1.'+p).digest('base64url')
 assert.equal(verify(p+'.'+s).status,3)
})
