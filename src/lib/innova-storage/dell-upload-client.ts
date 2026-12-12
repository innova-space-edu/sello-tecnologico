// Browser-only staged upload queue. Never import server signing modules.
export const DELL_UPLOAD_MAX_BYTES=(process.env.NEXT_PUBLIC_INNOVA_DELL_CAPACITY_MIB==='50'?50:1)*1024*1024
export const DELL_UPLOAD_MAX_FILES=10
const GATEWAY='https://servidordebian.tailef3faa.ts.net:10000/v1/uploads'
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
export type Stage='pending'|'hashing'|'authorizing'|'uploading'|'publishing'|'complete'|'error'
export type UploadTask={file:File;metadata:Record<string,unknown>;stage:Stage;progress:number;error?:string;grant?:{grant:string;upload_id:string;evidence_id:string};receipt?:string;evidenceId?:string}
type Dependencies={
  hash:(file:File)=>Promise<string>
  grant:(body:Record<string,unknown>)=>Promise<unknown>
  transfer:(file:File,grant:string,progress:(n:number)=>void)=>Promise<unknown>
  publish:(body:Record<string,unknown>)=>Promise<unknown>
}
export function createUploadTasks(files:File[],metadata:Record<string,unknown>):UploadTask[]{
  if(!files.length||files.length>DELL_UPLOAD_MAX_FILES)throw Error('Selecciona entre 1 y 10 archivos.')
  const title=typeof metadata.title==='string'?metadata.title.trim():''
  if(!title||title.length>200)throw Error('El título debe tener entre 1 y 200 caracteres.')
  return files.map((file,i)=>{
    if(!file.size||file.size>DELL_UPLOAD_MAX_BYTES)throw Error('Cada archivo debe pesar entre 1 byte y '+(DELL_UPLOAD_MAX_BYTES/1048576)+' MiB durante el piloto.')
    if(!file.name||[...file.name].length>255||/[\/\\\x00-\x1f\x7f]/.test(file.name))throw Error('Nombre de archivo inválido.')
    const suffix=files.length>1?' ('+(i+1)+'/'+files.length+')':''
    return {file,metadata:{...metadata,title:title.slice(0,200-suffix.length)+suffix},stage:'pending',progress:0}
  })
}
async function jsonPost(path:string,body:Record<string,unknown>){
  const res=await fetch(path,{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(30000)})
  if(!res.ok)throw Error(res.status===403?'Permiso denegado o autorización vencida.':res.status===404?'La función piloto aún no está disponible.':res.status===409?'La evidencia fue retirada o existe un conflicto.':'No se pudo completar la operación ('+res.status+').')
  return res.json()
}
async function hash(file:File){
  const bytes=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
  return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('')
}
function transfer(file:File,grant:string,progress:(n:number)=>void):Promise<unknown>{
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest()
    xhr.open('POST',GATEWAY)
    xhr.withCredentials=false
    xhr.timeout=DELL_UPLOAD_MAX_BYTES>1048576?600000:210000
    xhr.responseType='json'
    xhr.setRequestHeader('Authorization','Bearer '+grant)
    xhr.setRequestHeader('Content-Type','application/octet-stream')
    xhr.upload.onprogress=e=>{if(e.lengthComputable)progress(Math.min(99,Math.floor(e.loaded/e.total*100)))}
    xhr.onerror=()=>reject(Error('No se pudo conectar con Dell. Reintenta la misma carga.'))
    xhr.ontimeout=()=>reject(Error('Dell no confirmó la carga a tiempo. Reintenta la misma operación.'))
    xhr.onabort=()=>reject(Error('Carga interrumpida.'))
    xhr.onload=()=>{
      if(xhr.status!==200)reject(Error(xhr.status===401?'Autorización vencida. No se generará otra carga automáticamente.':'Dell rechazó el archivo o no está disponible ('+xhr.status+').'))
      else resolve(xhr.response)
    }
    xhr.send(file)
  })
}
const defaults:Dependencies={hash,grant:b=>jsonPost('/api/innova-storage/upload-grant',b),transfer,publish:b=>jsonPost('/api/innova-storage/upload-publish',b)}
function record(value:unknown):Record<string,unknown>{
  if(!value||typeof value!=='object'||Array.isArray(value))throw Error('Respuesta inválida.')
  return value as Record<string,unknown>
}
function isUuid(value:unknown):value is string{return typeof value==='string'&&UUID.test(value)}
export async function runUploadQueue(tasks:UploadTask[],projectId:string,onUpdate:(index:number,task:UploadTask)=>void,deps:Dependencies=defaults){
  if(!UUID.test(projectId))throw Error('Proyecto inválido.')
  // Sequential on purpose: existing broker has a single worker. Never regenerate a
  // grant after a possibly successful transfer; retries reuse the same upload ID.
  for(let i=0;i<tasks.length;i++){
    const t=tasks[i]
    if(t.stage==='complete')continue
    const update=(patch:Partial<UploadTask>)=>{Object.assign(t,patch);onUpdate(i,{...t})}
    try{
      update({error:undefined})
      if(!t.grant){
        update({stage:'hashing',progress:0})
        const sha256=await deps.hash(t.file)
        update({stage:'authorizing'})
        const g=record(await deps.grant({operation:'create',project_id:projectId,evidence_id:null,filename:t.file.name,
          mime:t.file.type||'application/octet-stream',size:t.file.size,sha256}))
        if(typeof g.grant!=='string'||g.grant.length<50||g.grant.length>4096||!isUuid(g.upload_id)||!isUuid(g.evidence_id)||g.expires_in!==300)throw Error('Autorización inválida.')
        update({grant:{grant:g.grant,upload_id:g.upload_id,evidence_id:g.evidence_id}})
      }
      if(!t.receipt){
        update({stage:'uploading',progress:0})
        const r=record(await deps.transfer(t.file,t.grant!.grant,p=>update({progress:p})))
        if(typeof r.receipt!=='string'||r.receipt.length<50||r.receipt.length>8192||r.upload_id!==t.grant!.upload_id||r.evidence_id!==t.grant!.evidence_id)throw Error('Comprobante de Dell inválido.')
        update({receipt:r.receipt,progress:100})
      }
      update({stage:'publishing'})
      const published=record(await deps.publish({receipt:t.receipt,metadata:t.metadata}))
      if(!['published','already_published'].includes(String(published.status))||published.evidence_id!==t.grant!.evidence_id)throw Error('Publicación no confirmada.')
      update({stage:'complete',progress:100,evidenceId:t.grant!.evidence_id,grant:undefined,receipt:undefined})
    }catch(e){
      update({stage:'error',error:e instanceof Error?e.message:'No se pudo completar la carga.'})
      // Stop at first failure to preserve the remaining batch and avoid overwhelming Dell.
      break
    }
  }
  return tasks.every(t=>t.stage==='complete')
}
