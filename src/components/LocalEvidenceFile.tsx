'use client'
import { useEffect,useRef,useState } from 'react'
import { createClient } from '@/lib/supabase'
import { downloadName,fetchLocalEvidence,localUploadId,LOCAL_MAX_BYTES,type LocalEvidence } from '@/lib/innova-storage/local-v1-client'

export default function LocalEvidenceFile({evidence}:{evidence:LocalEvidence&{file_name?:string}}){
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [preview,setPreview]=useState<{url:string;mime:string}|null>(null)
  const active=useRef<AbortController|null>(null)
  const previewUrl=useRef<string|null>(null)
  useEffect(()=>()=>{active.current?.abort();active.current=null;if(previewUrl.current)URL.revokeObjectURL(previewUrl.current);previewUrl.current=null},[])
  const valid=Boolean(localUploadId(evidence.id,evidence.file_url))
  const enabled=process.env.NEXT_PUBLIC_INNOVA_DELL_READ_PILOT==='true'
  async function retrieve(download:boolean){
    if(!valid||!enabled||active.current)return
    const controller=new AbortController()
    active.current=controller
    const timeout=setTimeout(()=>controller.abort(),LOCAL_MAX_BYTES>1048576?300000:90000)
    setBusy(true);setError('')
    if(previewUrl.current){URL.revokeObjectURL(previewUrl.current);previewUrl.current=null}
    setPreview(null)
    try{
      const {data:{session},error:authError}=await createClient().auth.getSession()
      if(authError||!session?.access_token)throw Error('Debes iniciar sesión')
      const result=await fetchLocalEvidence(evidence,session.access_token,controller.signal)
      if(controller.signal.aborted||active.current!==controller)return
      if(download){
        const url=URL.createObjectURL(new Blob([result.blob],{type:'application/octet-stream'}))
        const a=document.createElement('a')
        a.href=url;a.download=downloadName(evidence.file_name);a.rel='noopener noreferrer'
        document.body.appendChild(a)
        try{a.click()}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000)}
      }else if(result.preview){
        const url=URL.createObjectURL(result.blob)
        previewUrl.current=url
        setPreview({url,mime:result.preview})
      }else setError('Este formato está disponible mediante descarga segura.')
    }catch(e){
      if(active.current===controller)setError(controller.signal.aborted?'La solicitud expiró. Reintenta.':e instanceof Error?e.message:'Archivo no disponible')
    }finally{
      clearTimeout(timeout)
      if(active.current===controller){active.current=null;setBusy(false)}
    }
  }
  return <section className="bg-white rounded-xl shadow-sm overflow-hidden">
    <div className="px-6 py-4 border-b border-gray-100 flex flex-wrap items-center justify-between gap-3">
      <div><h2 className="font-semibold text-blue-900">Archivo privado Dell</h2><p className="text-xs text-slate-500 break-all">{evidence.file_name||'Archivo adjunto'}</p></div>
      <div className="flex gap-2">
        <button type="button" disabled={!valid||!enabled||busy} onClick={()=>void retrieve(false)} className="rounded-lg bg-gray-100 px-4 py-2 text-sm font-medium disabled:opacity-50">{busy?'Verificando…':'Vista previa'}</button>
        <button type="button" disabled={!valid||!enabled||busy} onClick={()=>void retrieve(true)} className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm font-medium disabled:opacity-50">Descargar</button>
      </div>
    </div>
    <div className="p-4">
      {!valid?<p role="alert" className="text-sm text-red-700">Referencia privada inválida.</p>:!enabled?<p className="text-sm text-slate-600">La lectura de archivos Dell aún no está habilitada.</p>:<p className="text-xs text-slate-500">El acceso se verifica en cada solicitud. PDF y documentos se descargan de forma segura durante el piloto.</p>}
      {error&&<p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      {preview?.mime.startsWith('image/')&&<img src={preview.url} alt={evidence.file_name||'Evidencia'} className="mx-auto max-w-full max-h-[70vh] rounded-lg" onError={()=>setError('No se pudo mostrar la imagen.')}/>}
      {preview?.mime.startsWith('video/')&&<video src={preview.url} controls className="w-full max-h-[60vh] rounded-lg" onError={()=>setError('No se pudo reproducir el vídeo.')}/>}
      {preview?.mime.startsWith('audio/')&&<audio src={preview.url} controls className="w-full" onError={()=>setError('No se pudo reproducir el audio.')}/>}
    </div>
  </section>
}
