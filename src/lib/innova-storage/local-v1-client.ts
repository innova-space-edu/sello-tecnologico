// Browser-only local-v1 transfer. No signing key, R2 fallback or caller-selected host.
export const LOCAL_REFERENCE_PREFIX='/api/innova-storage/dell/evidence/'
export const LOCAL_MAX_BYTES=(process.env.NEXT_PUBLIC_INNOVA_DELL_CAPACITY_MIB==='50'?50:1)*1048576
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const JWT=/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/
const CAP=/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/
const GATEWAY='https://servidordebian.tailef3faa.ts.net:10000'
const PREVIEW=new Set(['image/jpeg','image/png','image/webp','image/gif','video/mp4','video/quicktime','video/webm','audio/mpeg','audio/wav'])
export const isLocalReference=(value:unknown):value is string=>typeof value==='string'&&value.startsWith(LOCAL_REFERENCE_PREFIX)
export function localUploadId(id:string,value:unknown){
  const prefix=LOCAL_REFERENCE_PREFIX+id+'/'
  if(!UUID.test(id)||!isLocalReference(value)||!value.startsWith(prefix))return null
  const upload=value.slice(prefix.length)
  return UUID.test(upload)?upload:null
}
export function previewMime(value:string){return PREVIEW.has(value)?value:null}
export function downloadName(value:unknown){
  return typeof value==='string'&&value.length>0&&value.length<=255&&!/[\/\\\x00-\x1f\x7f]/.test(value)&&value!=='.'&&value!=='..'?value:'archivo'
}
export type LocalEvidence={id:string;file_url:unknown;file_size:number;file_type:string}
async function boundedBytes(response:Response,limit:number,exact?:number){
  const header=response.headers.get('content-length')
  if(header!==null&&(!/^\d+$/.test(header)||Number(header)>limit||(exact!==undefined&&Number(header)!==exact)))throw Error('Tamaño no válido')
  if(!response.body)throw Error('Respuesta vacía')
  const reader=response.body.getReader()
  const chunks:ArrayBuffer[]=[]
  let total=0
  try{
    for(;;){
      const {done,value}=await reader.read()
      if(done)break
      total+=value.byteLength
      if(total>limit)throw Error('Tamaño no válido')
      chunks.push(new Uint8Array(value).buffer)
    }
    if(exact!==undefined&&total!==exact)throw Error('Archivo incompleto')
    return chunks
  }finally{void reader.cancel().catch(()=>{})}
}
export async function fetchLocalEvidence(ev:LocalEvidence,token:string,signal:AbortSignal,fetcher:typeof fetch=fetch){
  if(!localUploadId(ev.id,ev.file_url)||!Number.isSafeInteger(ev.file_size)||ev.file_size<1||ev.file_size>LOCAL_MAX_BYTES||
    typeof ev.file_type!=='string'||ev.file_type.length>128||!(/^[a-zA-Z0-9.+-]+\/[a-zA-Z0-9.+-]+$/).test(ev.file_type))throw Error('Referencia Dell inválida')
  if(typeof token!=='string'||token.length<20||token.length>8192||!JWT.test(token))throw Error('Debes iniciar sesión')
  const grantResponse=await fetcher('/api/innova-storage/read-grant/'+ev.id,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal})
  if(!grantResponse.ok)throw Error('No se pudo autorizar el archivo privado')
  const grant=JSON.parse(await new Blob(await boundedBytes(grantResponse,4096)).text())
  if(!grant||grant.expires_in!==60||typeof grant.grant!=='string'||grant.grant.length<50||grant.grant.length>2048||!CAP.test(grant.grant))throw Error('Autorización inválida')
  const response=await fetcher(GATEWAY+'/v1/local-v1/evidences/'+ev.id+'/content',{
    method:'GET',headers:{Authorization:'Bearer '+token,'X-CreaLab-Read-Grant':grant.grant},
    credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',signal
  })
  if(response.status!==200)throw Error('No se pudo recuperar el archivo de Dell')
  const mime=response.headers.get('content-type')||''
  const expected=previewMime(ev.file_type)??(ev.file_type==='application/pdf'?'application/pdf':'application/octet-stream')
  if(mime!==expected)throw Error('Tipo de archivo inesperado')
  const parts=await boundedBytes(response,ev.file_size,ev.file_size)
  const safe=previewMime(mime)
  return {blob:new Blob(parts,{type:safe||'application/octet-stream'}),preview:safe}
}
