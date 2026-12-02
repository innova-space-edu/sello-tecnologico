// Read-only self diagnostic for administrators on the protected Dell Preview.
import { createServerSupabaseClient } from '@/lib/supabase-server'
import { getAccountStatus } from '@/lib/family-consent/account-status'
import { pilotConfigured,pilotAllows } from '@/lib/innova-storage/pilot-scope'
export const runtime='nodejs'
export const dynamic='force-dynamic'
const reply=(status:number,body:object)=>Response.json(body,{status,headers:{'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'}})
export async function GET(){
  if(process.env.VERCEL_ENV!=='preview'||process.env.VERCEL_GIT_COMMIT_REF!=='feat/crealab-dell-only-storage'||process.env.INNOVA_DELL_PILOT_CHECK_ENABLED!=='true')return reply(404,{error:'No disponible'})
  try{
    const db=await createServerSupabaseClient()
    const {data:{user},error}=await db.auth.getUser()
    if(error||!user)return reply(401,{error:'Inicia sesión'})
    // Independent, user-scoped RLS query: no service key used for this check.
    const {data:profile,error:profileError}=await db.from('profiles').select('role,blocked').eq('id',user.id).maybeSingle()
    if(profileError)return reply(503,{error:'Verificación de perfil no disponible'})
    if(!profile||profile.role!=='admin'||profile.blocked!==false)return reply(403,{error:'Acceso no disponible'})
    const account=await getAccountStatus(user)
    if(account.role!=='admin'||account.blocked||account.next!=='/dashboard')return reply(403,{error:'Acceso institucional pendiente'})
    const configured=pilotConfigured(process.env)
    const allowed=configured&&pilotAllows(process.env,user.id)
    let permitted=0
    if(allowed){
      for(const id of (process.env.INNOVA_DELL_PILOT_PROJECTS||'').split(',').map(s=>s.trim())){
        const {data:row,error:rowError}=await db.from('projects').select('id').eq('id',id).maybeSingle()
        if(rowError)return reply(503,{error:'Verificación de proyecto no disponible'})
        if(!row)continue
        const {data,error:rpcError}=await db.rpc('can_edit_project',{p_project_id:id,p_user_id:user.id})
        if(rpcError)return reply(503,{error:'Verificación de permisos no disponible'})
        if(data===true)permitted++
      }
    }
    return reply(200,{session:true,profile_rls:true,institutional_access:true,administrator:true,pilot_configured:configured,pilot_user:allowed,editable_pilot_projects:permitted,diagnostic_only:true})
  }catch{return reply(503,{error:'Verificación no disponible'})}
}
