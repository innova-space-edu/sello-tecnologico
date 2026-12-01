// Read-only diagnostic for the real authenticated Preview. Does not issue a grant,
// return keys/IDs, read file bytes, or write database rows. Disabled by default.
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { getAccountStatus } from '@/lib/family-consent/account-status'
import { pilotAllows,pilotConfigured } from '@/lib/innova-storage/pilot-scope'
export const runtime='nodejs'
export const dynamic='force-dynamic'
const reply=(status:number,body:object)=>Response.json(body,{status,headers:{'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}})
export async function GET(){
  if(!pilotConfigured(process.env)||process.env.INNOVA_DELL_PILOT_CHECK_ENABLED!=='true')return reply(404,{error:'No disponible'})
  try{
    const db=await createServerSupabaseClient()
    const {data:{user},error}=await db.auth.getUser()
    if(error||!user)return reply(401,{error:'Inicia sesión'})
    if(!pilotAllows(process.env,user.id))return reply(404,{error:'No disponible'})
    const account=await getAccountStatus(user)
    if(account.blocked||account.next!=='/dashboard')return reply(403,{error:'Acceso institucional pendiente'})
    const projects=(process.env.INNOVA_DELL_PILOT_PROJECTS||'').split(',').map(s=>s.trim())
    let permitted=0
    for(const id of projects){
      const {data:row,error:rowError}=await db.from('projects').select('id').eq('id',id).maybeSingle()
      if(rowError)return reply(503,{error:'Verificación de proyecto no disponible'})
      if(!row)continue
      const {data,error:rpcError}=await db.rpc('can_edit_project',{p_project_id:id,p_user_id:user.id})
      if(rpcError)return reply(503,{error:'Verificación de permisos no disponible'})
      if(data===true)permitted++
    }
    return reply(permitted?200:403,{session:true,institutional_access:true,pilot_user:true,editable_pilot_projects:permitted,diagnostic_writes:false,diagnostic_only:true})
  }catch{return reply(503,{error:'Verificación no disponible'})}
}
