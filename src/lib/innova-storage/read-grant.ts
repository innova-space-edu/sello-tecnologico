// Server-only read capability. Separate key and domain from upload/receipt.
import { createHmac } from 'node:crypto'
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const HEX=/^[a-f0-9]{64}$/
const PREFIX='/api/innova-storage/dell/evidence/'
export type ReadAccount={uid:string;role:string;blocked:boolean;next:string}
export type ReadRow={id:string;created_by:string;file_url:string}
export function readScope(id:string,account:ReadAccount,row:ReadRow|null){
  if(!UUID.test(id)||!UUID.test(account.uid)||account.blocked!==false||account.next!=='/dashboard')return null
  if(!row||row.id!==id||!UUID.test(row.created_by)||
    (row.created_by!==account.uid&&!['admin','administrador'].includes(account.role)))return null
  const prefix=PREFIX+id+'/'
  if(typeof row.file_url!=='string'||!row.file_url.startsWith(prefix))return null
  const upload=row.file_url.slice(prefix.length)
  return UUID.test(upload)?{viewer_id:account.uid,evidence_id:id,upload_id:upload}:null
}
export function signReadGrant(scope:{viewer_id:string;evidence_id:string;upload_id:string},key:string,now=Math.floor(Date.now()/1000)){
  if(!HEX.test(key)||!Object.values(scope).every(v=>UUID.test(v))||
    Object.keys(scope).sort().join(',')!=='evidence_id,upload_id,viewer_id'||
    !Number.isSafeInteger(now)||now<0)throw Error('invalid read scope')
  const claim={v:1,aud:'crealab-dell-read',viewer_id:scope.viewer_id,evidence_id:scope.evidence_id,upload_id:scope.upload_id,iat:now,exp:now+60}
  const payload=Buffer.from(JSON.stringify(claim),'utf8').toString('base64url')
  const mac=createHmac('sha256',Buffer.from(key,'hex')).update('crealab-read-v1.'+payload).digest('base64url')
  return {grant:payload+'.'+mac,expires_in:60}
}
