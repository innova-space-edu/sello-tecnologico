// Server-only publication form. File identity is derived solely from verified receipt.
const textFields = ['description','drive_url','reflexion_aprendizaje','dificultad','como_resolvi',
  'herramienta_usada','uso_ia','evidencia_tipo','steam_phase_key','steam_requirement_key'] as const
const keys = new Set(['title','type','tags','steam_version_number',...textFields])
export function parsePublication(raw:unknown){
  if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error('invalid publication')
  const r=raw as Record<string,unknown>
  if(Object.keys(r).length!==2||!Object.hasOwn(r,'receipt')||!Object.hasOwn(r,'metadata')||
    typeof r.receipt!=='string'||r.receipt.length>8192||!r.metadata||typeof r.metadata!=='object'||Array.isArray(r.metadata))throw Error('invalid publication')
  const m=r.metadata as Record<string,unknown>
  if(Object.keys(m).some(k=>!keys.has(k))||typeof m.title!=='string'||!m.title.trim()||m.title.trim().length>200||
    typeof m.type!=='string'||!['documento','foto','video','enlace','presentación','código'].includes(m.type))throw Error('invalid metadata')
  const metadata:Record<string,unknown>={title:m.title.trim(),type:m.type}
  for(const k of textFields){
    const v=m[k]
    if(v===undefined||v===null||v==='')continue
    if(typeof v!=='string'||v.length>4000||v.includes('\0'))throw Error('invalid metadata')
    if(k==='drive_url'){
      const url=new URL(v)
      if(url.protocol!=='https:'||url.username||url.password)throw Error('invalid external link')
    }
    metadata[k]=v
  }
  if(m.tags!==undefined){
    if(!Array.isArray(m.tags)||m.tags.length>30||m.tags.some(t=>typeof t!=='string'||t.length>80||t.includes('\0')))throw Error('invalid tags')
    metadata.tags=m.tags
  }
  if(m.steam_version_number!==undefined&&m.steam_version_number!==null){
    if(typeof m.steam_version_number!=='number'||!Number.isSafeInteger(m.steam_version_number)||m.steam_version_number<0||m.steam_version_number>10000)throw Error('invalid STEAM version')
    metadata.steam_version_number=m.steam_version_number
  }
  if(Buffer.byteLength(JSON.stringify(metadata))>15000)throw Error('invalid metadata size')
  return {receipt:r.receipt,metadata}
}
