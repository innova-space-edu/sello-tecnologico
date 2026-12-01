// Server-side only. Receipt is not an access token or a public file URL.
import { createHmac, timingSafeEqual } from 'node:crypto'
import { MAX_UPLOAD_BYTES, parseIntent, type UploadIntent } from './upload-grant'
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const HEX=/^[a-f0-9]{64}$/
const B64=/^[A-Za-z0-9_-]+$/
const fields=['v','aud','bucket','operation','actor_id','project_id','resource_id','upload_id','filename','mime','size','sha256','encrypted_sha256','iat','exp']
function decode(value:string) {
  if(!B64.test(value)) throw Error('invalid receipt')
  const bytes=Buffer.from(value,'base64url')
  if(bytes.toString('base64url')!==value)throw Error('invalid receipt')
  return bytes
}
export function verifyUploadReceipt(receipt:unknown,key:string,uid:string,now=Math.floor(Date.now()/1000)){
  if(typeof receipt!=='string'||receipt.length>8192||!HEX.test(key)||!UUID.test(uid))throw Error('invalid receipt')
  const parts=receipt.split('.')
  if(parts.length!==2)throw Error('invalid receipt')
  const [payload,mac]=parts
  const signature=decode(mac)
  const expected=createHmac('sha256',Buffer.from(key,'hex')).update('crealab-receipt-v1.'+payload).digest()
  if(signature.length!==expected.length||!timingSafeEqual(signature,expected))throw Error('invalid signature')
  const r=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(decode(payload)))
  if(!r||typeof r!=='object'||Array.isArray(r)||Object.keys(r).length!==fields.length||fields.some(k=>!Object.hasOwn(r,k)))throw Error('invalid receipt')
  if(r.v!==1||r.aud!=='crealab-dell-receipt'||r.bucket!=='evidencias'||r.actor_id!==uid||
    typeof r.resource_id!=='string'||!UUID.test(r.resource_id)||typeof r.upload_id!=='string'||!UUID.test(r.upload_id)||
    typeof r.encrypted_sha256!=='string'||!HEX.test(r.encrypted_sha256)||!Number.isSafeInteger(r.iat)||!Number.isSafeInteger(r.exp)||r.iat<0||
    r.iat>now+15||r.exp-r.iat!==900||r.exp<=now||r.size>MAX_UPLOAD_BYTES)throw Error('invalid receipt scope')
  const intent:UploadIntent=parseIntent({operation:r.operation,project_id:r.project_id,evidence_id:r.operation==='create'?null:r.resource_id,filename:r.filename,mime:r.mime,size:r.size,sha256:r.sha256})
  return {intent,uploadId:r.upload_id as string,evidenceId:r.resource_id as string,actorId:uid,cipherSha:r.encrypted_sha256 as string}
}
