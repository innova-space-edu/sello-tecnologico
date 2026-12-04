import { pilotAllows, pilotConfigured } from '@/lib/innova-storage/pilot-scope'
// Disabled until the real upload gateway and publication transaction are verified.
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { getAccountStatus } from '@/lib/family-consent/account-status'
import { authorizeIntent, parseIntent, signUploadGrant } from '@/lib/innova-storage/upload-grant'
export const runtime = 'nodejs'
export const dynamic = 'force-dynamic'
const reply = (status:number,body:object) => Response.json(body,{status,headers:{'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}})
async function boundedJson(request:Request) {
  const length = request.headers.get('content-length')
  if (length !== null && (!/^\d+$/.test(length) || Number(length)>4096)) throw Error('invalid size')
  if (!request.body) throw Error('missing body')
  const reader=request.body.getReader()
  let timer:ReturnType<typeof setTimeout>|undefined
  try {
    const read=async()=>{
      let total=0
      const chunks:Uint8Array[]=[]
      for (;;) {
        const {done,value}=await reader.read()
        if (done) break
        total+=value.byteLength
        if (total>4096) throw Error('invalid size')
        chunks.push(value)
      }
      return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)))
    }
    return await Promise.race([read(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error('body timeout')),2000)})])
  } finally {
    if(timer!==undefined)clearTimeout(timer)
    void reader.cancel().catch(()=>{})
  }
}
export async function POST(request:Request) {
  // Preview-only; separate secret, never NEXT_PUBLIC or shared with read tickets.
  if(process.env.VERCEL_ENV!=='preview'||process.env.VERCEL_GIT_COMMIT_REF!=='feat/crealab-dell-only-storage'||process.env.INNOVA_DELL_UPLOAD_GRANT_ENABLED!=='true') return reply(404,{error:'No disponible'})
  if(!pilotConfigured(process.env))return reply(404,{error:'Piloto no configurado'})
  const key=process.env.INNOVA_DELL_UPLOAD_GRANT_KEY||''
  if(!/^[a-f0-9]{64}$/.test(key))return reply(503,{error:'Servicio no configurado'})
  if(request.headers.get('origin')!==new URL(request.url).origin)return reply(403,{error:'Origen no autorizado'})
  if(request.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='application/json')return reply(415,{error:'Formato no permitido'})
  let intent:ReturnType<typeof parseIntent>
  try{intent=parseIntent(await boundedJson(request))}catch{return reply(400,{error:'Solicitud inválida'})}
  try {
    const db=await createServerSupabaseClient()
    const {data:{user},error}=await db.auth.getUser()
    if(error||!user)return reply(401,{error:'Inicia sesión'})
    if(intent.operation!=='create')return reply(409,{error:'El reemplazo aún no está disponible'})
    if(!pilotAllows(process.env,user.id,intent.project_id))return reply(404,{error:'No disponible'})
    const account=await getAccountStatus(user)
    const allowed=await authorizeIntent(intent,{uid:user.id,role:account.role,blocked:account.blocked,next:account.next},{
      canEditProject:async(id,uid)=>{
        const {data,error}=await db.rpc('can_edit_project',{p_project_id:id,p_user_id:uid})
        if(error)throw Error('project authorization unavailable')
        return data===true
      },
      evidence:async(id)=>{
        const {data,error}=await db.from('evidences').select('id,project_id,created_by').eq('id',id).maybeSingle()
        if(error)throw Error('evidence authorization unavailable')
        return data
      }
    })
    if(!allowed)return reply(403,{error:'Permisos insuficientes'})
    return reply(200,signUploadGrant(intent,user.id,key))
  }catch{return reply(503,{error:'No se pudo verificar la autorización'})}
}
