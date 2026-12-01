// Staged Preview only; no file bytes or disk keys cross this endpoint.
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { getAccountStatus } from '@/lib/family-consent/account-status'
import { readScope,signReadGrant } from '@/lib/innova-storage/read-grant'
export const runtime='nodejs'
export const dynamic='force-dynamic'
const reply=(status:number,body:object)=>Response.json(body,{status,headers:{'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}})
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
export async function POST(req:Request,{params}:{params:Promise<{id:string}>}){
  if(process.env.VERCEL_ENV!=='preview'||process.env.VERCEL_GIT_COMMIT_REF!=='feat/crealab-dell-only-storage'||process.env.INNOVA_DELL_READ_GRANT_ENABLED!=='true')return reply(404,{error:'No disponible'})
  const key=process.env.INNOVA_DELL_READ_GRANT_KEY||''
  if(!/^[a-f0-9]{64}$/.test(key)||key===process.env.INNOVA_DELL_UPLOAD_GRANT_KEY||key===process.env.INNOVA_DELL_UPLOAD_RECEIPT_KEY)return reply(503,{error:'Servicio no configurado'})
  if(req.headers.get('origin')!==new URL(req.url).origin)return reply(403,{error:'Origen no autorizado'})
  const {id}=await params
  if(!UUID.test(id))return reply(404,{error:'No disponible'})
  // Explicit per-user pilot gate, even on the permitted branch.
  const allowed=(process.env.INNOVA_DELL_READ_PILOT_USERS||'').split(',').map(s=>s.trim()).filter(s=>UUID.test(s))
  if(!allowed.length)return reply(404,{error:'No disponible'})
  try{
    const db=await createServerSupabaseClient()
    const {data:{user},error}=await db.auth.getUser()
    if(error||!user)return reply(401,{error:'Inicia sesión'})
    if(!allowed.includes(user.id))return reply(404,{error:'No disponible'})
    const account=await getAccountStatus(user)
    if(account.blocked||account.next!=='/dashboard')return reply(403,{error:'Acceso institucional pendiente'})
    const {data:row,error:readError}=await db.from('evidences').select('id,created_by,file_url').eq('id',id).maybeSingle()
    if(readError)return reply(503,{error:'No se pudo verificar la evidencia'})
    const scope=readScope(id,{uid:user.id,role:account.role,blocked:account.blocked,next:account.next},row)
    return scope?reply(200,signReadGrant(scope,key)):reply(404,{error:'No disponible'})
  }catch{return reply(503,{error:'Autorización no disponible'})}
}
