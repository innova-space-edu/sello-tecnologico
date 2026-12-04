import { pilotAllows, pilotConfigured } from '@/lib/innova-storage/pilot-scope'
// Preview-only create publication. Do not enable until the read route, write
// broker, real scanner limits and disposable database tests are completed.
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { createAdminSupabaseClient } from '@/lib/supabase-admin'
import { getAccountStatus } from '@/lib/family-consent/account-status'
import { authorizeIntent } from '@/lib/innova-storage/upload-grant'
import { verifyUploadReceipt } from '@/lib/innova-storage/upload-receipt'
import { parsePublication } from '@/lib/innova-storage/upload-publication'
export const runtime='nodejs'
export const dynamic='force-dynamic'
const reply=(status:number,body:object)=>Response.json(body,{status,headers:{'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}})
async function readJson(req:Request){
  const limit=24576
  const declared=req.headers.get('content-length')
  if(declared!==null&&(!/^\d+$/.test(declared)||Number(declared)>limit))throw Error('size')
  if(!req.body)throw Error('empty')
  const reader=req.body.getReader()
  let timer:ReturnType<typeof setTimeout>|undefined
  try{
    const read=async()=>{
      let n=0
      const chunks:Uint8Array[]=[]
      for(;;){
        const {done,value}=await reader.read()
        if(done)break
        n+=value.byteLength
        if(n>limit)throw Error('size')
        chunks.push(value)
      }
      return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)))
    }
    return await Promise.race([read(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error('timeout')),2000)})])
  }finally{
    if(timer!==undefined)clearTimeout(timer)
    void reader.cancel().catch(()=>{})
  }
}
export async function POST(request:Request){
  if(process.env.VERCEL_ENV!=='preview'||process.env.VERCEL_GIT_COMMIT_REF!=='feat/crealab-dell-only-storage'||process.env.INNOVA_DELL_PUBLISH_ENABLED!=='true')return reply(404,{error:'No disponible'})
  if(!pilotConfigured(process.env))return reply(404,{error:'Piloto no configurado'})
  const key=process.env.INNOVA_DELL_UPLOAD_RECEIPT_KEY||''
  if(!/^[a-f0-9]{64}$/.test(key)||key===process.env.INNOVA_DELL_UPLOAD_GRANT_KEY)return reply(503,{error:'Servicio no configurado'})
  if(request.headers.get('origin')!==new URL(request.url).origin)return reply(403,{error:'Origen no autorizado'})
  if(request.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='application/json')return reply(415,{error:'Formato no permitido'})
  let form:ReturnType<typeof parsePublication>
  try{form=parsePublication(await readJson(request))}catch{return reply(400,{error:'Solicitud inválida'})}
  try{
    const db=await createServerSupabaseClient()
    const {data:{user},error}=await db.auth.getUser()
    if(error||!user)return reply(401,{error:'Inicia sesión'})
    let receipt:ReturnType<typeof verifyUploadReceipt>
    try{receipt=verifyUploadReceipt(form.receipt,key,user.id)}catch{return reply(403,{error:'Comprobante inválido o vencido'})}
    const {intent}=receipt
    if(intent.operation!=='create')return reply(409,{error:'El reemplazo aún no está disponible'})
    if(!pilotAllows(process.env,user.id,intent.project_id))return reply(404,{error:'No disponible'})
    const account=await getAccountStatus(user)
    const allowed=await authorizeIntent(intent,{uid:user.id,role:account.role,blocked:account.blocked,next:account.next},{
      canEditProject:async(id,uid)=>{
        const {data,error}=await db.rpc('can_edit_project',{p_project_id:id,p_user_id:uid})
        if(error)throw Error('authorization unavailable')
        return data===true
      },
      evidence:async()=>null
    })
    if(!allowed)return reply(403,{error:'Permisos insuficientes'})
    // Privileged operation only after verifying receipt and rechecking institutional access.
    const admin=createAdminSupabaseClient()
    const {data,error:publishError}=await admin.rpc('innova_dell_publish_evidence',{
      p_actor_id:user.id,p_project_id:intent.project_id,p_evidence_id:receipt.evidenceId,p_upload_id:receipt.uploadId,
      p_filename:intent.filename,p_mime_type:intent.mime,p_size_bytes:intent.size,p_sha256:intent.sha256,
      p_encrypted_sha256:receipt.cipherSha,p_metadata:form.metadata
    })
    if(publishError)return reply(publishError.code==='42501'?403:publishError.code==='23505'?409:503,{error:'No se pudo registrar la evidencia'})
    if(data==='archived')return reply(409,{error:'La evidencia ya fue retirada o modificada'})
    if(data!=='published'&&data!=='already_published')return reply(503,{error:'Confirmación inválida'})
    return reply(200,{status:data,evidence_id:receipt.evidenceId})
  }catch{return reply(503,{error:'No se pudo registrar la evidencia'})}
}
