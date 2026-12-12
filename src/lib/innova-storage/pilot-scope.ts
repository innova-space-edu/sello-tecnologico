// Server-side pilot boundary, shared by grant, publish and read routes.
// Fail closed: both explicit lists must be valid, nonempty and bounded.
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
type Env=Record<string,string|undefined>
function ids(value: string|undefined): Set<string>|null {
  if(!value||value.length>4096)return null
  const entries=value.split(',').map(x=>x.trim())
  if(entries.length>32||entries.some(x=>!UUID.test(x)))return null
  const result=new Set(entries)
  return result.size===entries.length?result:null
}
export function pilotConfigured(env:Env){
  return env.VERCEL_ENV==='preview'&&env.VERCEL_GIT_COMMIT_REF==='feat/crealab-dell-only-storage'&&
    Boolean(ids(env.INNOVA_DELL_PILOT_USERS)&&ids(env.INNOVA_DELL_PILOT_PROJECTS))
}
export function pilotAllows(env:Env,user:unknown,project?:unknown){
  if(!pilotConfigured(env)||typeof user!=='string'||!ids(env.INNOVA_DELL_PILOT_USERS)!.has(user))return false
  return project===undefined||typeof project==='string'&&ids(env.INNOVA_DELL_PILOT_PROJECTS)!.has(project)
}
