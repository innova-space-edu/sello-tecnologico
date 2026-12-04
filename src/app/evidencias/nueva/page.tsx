'use client'
import Sidebar from '@/components/Sidebar'
import { createClient } from '@/lib/supabase'
import { useRouter, useSearchParams } from 'next/navigation'
import { useState, useEffect, useRef, Suspense } from 'react'
import { createUploadTasks, runUploadQueue, DELL_UPLOAD_MAX_BYTES, DELL_UPLOAD_MAX_FILES, type UploadTask } from '@/lib/innova-storage/dell-upload-client'

// Disabled unless explicitly enabled in the dedicated preview environment.
const DELL_PILOT = process.env.NEXT_PUBLIC_INNOVA_DELL_UPLOAD_PILOT === 'true'

const TIPOS = ['documento', 'foto', 'video', 'enlace', 'presentación', 'código']

function NuevaEvidenciaForm() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const proyectoDesdeURL = searchParams.get('proyecto')
  const steamPhase = searchParams.get('steam_phase')
  const steamRequirement = searchParams.get('requirement')
  const steamVersion = searchParams.get('version')
  const requestedType = searchParams.get('type')
  const requestedTitle = searchParams.get('title')
  const returnTo = searchParams.get('returnTo')
  const supabase = createClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [loading, setLoading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [dellFiles, setDellFiles] = useState<File[]>([])
  const [dellTasks, setDellTasks] = useState<UploadTask[]>([])
  const [dellError, setDellError] = useState('')
  const batchRef = useRef<{ projectId: string; tasks: UploadTask[] } | null>(null)
  const busyRef = useRef(false)
  const [proyectos, setProyectos] = useState<any[]>([])
  const [archivoSeleccionado, setArchivoSeleccionado] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [form, setForm] = useState({
    title: '',
    description: '',
    type: 'documento',
    project_id: '',
    drive_url: '',
    tags: '',
    reflexion_aprendizaje: '',
    dificultad: '',
    como_resolvi: '',
    herramienta_usada: '',
    uso_ia: '',
    evidencia_tipo: 'inicial',
  })

  useEffect(() => {
    supabase
      .from('projects')
      .select('id, title, course_id, courses(name)')
      .order('title')
      .then(({ data }) => {
        const lista = data ?? []
        setProyectos(lista)
        // Pre-seleccionar si viene por query param
        if (proyectoDesdeURL || requestedType || requestedTitle) {
          setForm(prev => ({
            ...prev,
            project_id: proyectoDesdeURL ?? prev.project_id,
            type: requestedType && TIPOS.includes(requestedType) ? requestedType : prev.type,
            title: requestedTitle ?? prev.title,
            evidencia_tipo: steamVersion === '2' ? 'final' : steamVersion === '1' ? 'intermedia' : prev.evidencia_tipo,
          }))
        }
      })
  }, [proyectoDesdeURL, requestedTitle, requestedType, steamVersion])

  const proyectoSeleccionado = proyectos.find(p => p.id === form.project_id)

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (DELL_PILOT) {
      if (busyRef.current || batchRef.current) return
      const selected = Array.from(e.target.files ?? [])
      e.target.value = ''
      setDellError('')
      if (selected.length > DELL_UPLOAD_MAX_FILES || selected.some(f => !f.size || f.size > DELL_UPLOAD_MAX_BYTES)) {
        setDellError('Piloto Dell: hasta 10 archivos, máximo '+(DELL_UPLOAD_MAX_BYTES/1048576)+' MiB por archivo.')
        return
      }
      setDellFiles(selected)
      return
    }
    const file = e.target.files?.[0]
    if (!file) return
    setArchivoSeleccionado(file)
    if (file.type.startsWith('image/') || file.type.startsWith('video/')) {
      setPreview(URL.createObjectURL(file))
    } else {
      setPreview(null)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (DELL_PILOT && (dellFiles.length || batchRef.current)) {
      if (busyRef.current) return
      busyRef.current = true
      setLoading(true)
      setDellError('')
      try {
        if (!batchRef.current) {
          if (!form.project_id) throw Error('Selecciona un proyecto.')
          const { project_id, tags, ...fields } = form
          const tasks = createUploadTasks(dellFiles, {
            ...fields, drive_url: fields.drive_url || null,
            tags: tags ? tags.split(',').map(t => t.trim()).filter(Boolean) : [],
            steam_phase_key: steamPhase || null,
            steam_requirement_key: steamRequirement || null,
            steam_version_number: steamVersion ? Number(steamVersion) : null,
          })
          batchRef.current = { projectId: project_id, tasks }
          setDellTasks(tasks.map(t => ({...t})))
        }
        const batch = batchRef.current
        const done = await runUploadQueue(batch.tasks, batch.projectId, (index, task) => {
          setDellTasks(prev => prev.map((t, i) => i === index ? task : t))
        })
        if (done) {
          batchRef.current = null
          router.push(returnTo || '/evidencias')
        } else {
          setDellError('La carga se detuvo. Reintenta los pendientes sin volver a subir las evidencias confirmadas.')
        }
      } catch (err) {
        setDellError(err instanceof Error ? err.message : 'No se pudo guardar la evidencia.')
      } finally {
        busyRef.current = false
        setLoading(false)
      }
      return
    }
    setLoading(true)

    // Validar que haya proyecto seleccionado
    if (!form.project_id) {
      alert('Debes asociar esta evidencia a un proyecto antes de subirla.')
      setLoading(false)
      return
    }

    const { data: { user } } = await supabase.auth.getUser()
    const tagsArray = form.tags ? form.tags.split(',').map(t => t.trim()).filter(Boolean) : []

    let file_url = null
    let file_name = null
    let file_type = null
    let file_size = null

    if (archivoSeleccionado) {
      const ext = archivoSeleccionado.name.split('.').pop()
      const path = `${user?.id}/${Date.now()}.${ext}`
      setUploadProgress(30)

      const { error: uploadError } = await supabase.storage
        .from('evidencias')
        .upload(path, archivoSeleccionado, { upsert: true })

      if (uploadError) {
        alert('Error al subir archivo: ' + uploadError.message)
        setLoading(false)
        return
      }

      setUploadProgress(70)

      const { data: urlData } = supabase.storage.from('evidencias').getPublicUrl(path)
      file_url = urlData.publicUrl
      file_name = archivoSeleccionado.name
      file_type = archivoSeleccionado.type
      file_size = archivoSeleccionado.size
    }

    setUploadProgress(90)

    const { error: insertError } = await supabase.from('evidences').insert({
      title: form.title,
      description: form.description,
      type: form.type,
      project_id: form.project_id,
      drive_url: form.drive_url || null,
      tags: tagsArray,
      created_by: user?.id,
      file_url,
      file_name,
      file_type,
      file_size,
      reflexion_aprendizaje: form.reflexion_aprendizaje || null,
      dificultad: form.dificultad || null,
      como_resolvi: form.como_resolvi || null,
      herramienta_usada: form.herramienta_usada || null,
      uso_ia: form.uso_ia || null,
      evidencia_tipo: form.evidencia_tipo,
      steam_phase_key: steamPhase || null,
      steam_requirement_key: steamRequirement || null,
      steam_version_number: steamVersion ? Number(steamVersion) : null,
    })

    if (insertError) {
      alert('Error al guardar la evidencia: ' + insertError.message)
      setLoading(false)
      return
    }

    setUploadProgress(100)
    router.push(returnTo || '/evidencias')
  }

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  }

  return (
    <div className="flex min-h-screen bg-gray-50">
      <Sidebar />
      <main className="lg:ml-64 flex-1 p-4 lg:p-8 pt-16 lg:pt-8">
        <div className="mb-8">
          <button onClick={() => router.push('/evidencias')} className="text-blue-600 text-sm hover:underline">← Volver</button>
          <h1 className="text-2xl font-bold text-blue-900 mt-2">Nueva Evidencia</h1>
          <p className="text-gray-500 mt-1">Sube archivos, imágenes o videos como evidencia de aprendizaje</p>
          {steamPhase && (
            <div className="mt-3 w-fit rounded-full border border-violet-200 bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-700">
              🚀 Evidencia vinculada a la ruta STEAM{steamVersion ? ` · versión ${steamVersion}` : ''}
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="space-y-6 max-w-3xl">

          <fieldset disabled={DELL_PILOT && (loading || dellTasks.length > 0)} className="space-y-6 min-w-0">
          {/* Sección básica */}
          <div className="bg-white rounded-xl shadow-sm p-6">
            <h2 className="font-semibold text-blue-900 mb-4">📋 Información básica</h2>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Título *</label>
                <input required value={form.title} onChange={e => setForm({...form, title: e.target.value})}
                  placeholder="Nombre de la evidencia"
                  className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Tipo</label>
                  <select value={form.type} onChange={e => setForm({...form, type: e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400">
                    {TIPOS.map(t => <option key={t}>{t}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Etapa</label>
                  <select value={form.evidencia_tipo} onChange={e => setForm({...form, evidencia_tipo: e.target.value})}
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400">
                    <option value="inicial">🟡 Inicial</option>
                    <option value="intermedia">🔵 Intermedia</option>
                    <option value="final">🟢 Final</option>
                  </select>
                </div>
              </div>

              {/* Selector de proyecto — obligatorio */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Proyecto * <span className="text-gray-400 font-normal">(obligatorio)</span>
                </label>
                {proyectoDesdeURL && proyectoSeleccionado && (
                  <div className="mb-2 flex items-center gap-2 bg-blue-50 border border-blue-200 rounded-lg px-3 py-2 text-sm text-blue-700">
                    <span>📌 Proyecto preseleccionado desde la ficha</span>
                    <button type="button" onClick={() => setForm(prev => ({ ...prev, project_id: '' }))}
                      className="ml-auto text-xs text-blue-500 hover:underline">Cambiar</button>
                  </div>
                )}
                <select
                  required
                  value={form.project_id}
                  onChange={e => setForm({...form, project_id: e.target.value})}
                  className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400">
                  <option value="">Selecciona un proyecto</option>
                  {proyectos.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.title}{p.courses?.name ? ` — ${p.courses.name}` : ''}
                    </option>
                  ))}
                </select>
                {proyectoSeleccionado && (
                  <p className="text-xs text-gray-500 mt-1.5">
                    📚 Curso: <span className="font-medium text-gray-700">
                      {proyectoSeleccionado.courses?.name ?? 'Sin curso asignado'}
                    </span>
                  </p>
                )}
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Descripción</label>
                <textarea value={form.description} onChange={e => setForm({...form, description: e.target.value})}
                  rows={2} placeholder="Describe brevemente esta evidencia..."
                  className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Etiquetas</label>
                <input value={form.tags} onChange={e => setForm({...form, tags: e.target.value})}
                  placeholder="robótica, diseño, prototipo (separadas por coma)"
                  className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
              </div>
            </div>
          </div>

          {/* Subida de archivo */}
          <div className="bg-white rounded-xl shadow-sm p-6">
            <h2 className="font-semibold text-blue-900 mb-4">📁 Archivo</h2>
            {DELL_PILOT ? (
              <div className="space-y-3">
                <p className="text-sm text-gray-600">Piloto de almacenamiento Dell. Cada archivo se guarda como una evidencia independiente. Hasta 10 archivos, {DELL_UPLOAD_MAX_BYTES/1048576} MiB por archivo.</p>
                <button type="button" disabled={loading || dellTasks.length > 0} onClick={() => fileRef.current?.click()}
                  className="w-full border-2 border-dashed border-blue-200 rounded-xl p-6 text-blue-700 hover:bg-blue-50 disabled:opacity-50">
                  Seleccionar archivos
                </button>
                <input ref={fileRef} type="file" multiple className="hidden" onChange={handleFileChange} />
                {dellFiles.map((file, i) => {
                  const task = dellTasks[i]
                  const status = task ? ({pending:'Pendiente',hashing:'Verificando',authorizing:'Autorizando',uploading:'Enviando al Dell',publishing:'Registrando evidencia',complete:'Guardado',error:'Requiere reintento'}[task.stage]) : 'Pendiente'
                  return <div key={i} className="border rounded-lg p-3 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0"><p className="text-sm font-medium truncate">{file.name}</p><p className="text-xs text-gray-500">{formatSize(file.size)} · {status}</p></div>
                      {!task && <button type="button" disabled={loading} className="text-xs text-red-600" onClick={() => setDellFiles(old => old.filter((_, j) => j !== i))}>Quitar</button>}
                    </div>
                    {task && <div className="h-2 bg-gray-100 rounded-full overflow-hidden"><div className={task.stage === 'complete' ? 'bg-green-600 h-full' : 'bg-blue-600 h-full'} style={{width: task.progress + '%'}} /></div>}
                    {task?.error && <p className="text-sm text-red-700">{task.error}</p>}
                  </div>
                })}
                {dellTasks.length > 0 && <p className="text-xs text-gray-600">Los reintentos conservan la autorización y los datos originales de este lote. No cierres la página hasta confirmar la operación.</p>}
                {dellError && <p role="alert" className="text-sm text-red-700">{dellError}</p>}
              </div>
            ) : <>
            <div
              onClick={() => fileRef.current?.click()}
              className="border-2 border-dashed border-blue-200 rounded-xl p-8 text-center cursor-pointer hover:border-blue-400 hover:bg-blue-50 transition-all">
              {archivoSeleccionado ? (
                <div>
                  {preview && archivoSeleccionado.type.startsWith('image/') && (
                    <img src={preview} alt="preview" className="max-h-48 mx-auto rounded-lg mb-3 object-contain" />
                  )}
                  {preview && archivoSeleccionado.type.startsWith('video/') && (
                    <video src={preview} controls className="max-h-48 mx-auto rounded-lg mb-3 w-full" />
                  )}
                  {!preview && (
                    <div className="text-5xl mb-3">
                      {archivoSeleccionado.name.endsWith('.pdf') ? '📄' :
                       archivoSeleccionado.name.match(/\.(ppt|pptx)$/) ? '📊' :
                       archivoSeleccionado.name.match(/\.(doc|docx)$/) ? '📝' :
                       archivoSeleccionado.name.match(/\.(py|js|ts|html)$/) ? '💻' : '📎'}
                    </div>
                  )}
                  <p className="font-medium text-gray-800 text-sm">{archivoSeleccionado.name}</p>
                  <p className="text-gray-400 text-xs mt-1">{formatSize(archivoSeleccionado.size)}</p>
                  <p className="text-blue-500 text-xs mt-2">Clic para cambiar archivo</p>
                </div>
              ) : (
                <div>
                  <div className="text-4xl mb-3">☁️</div>
                  <p className="font-medium text-gray-700">Arrastra o haz clic para subir</p>
                  <p className="text-gray-400 text-xs mt-1">Imágenes, videos, PDF, documentos, código — máx. 50MB</p>
                </div>
              )}
            </div>

            <input
              ref={fileRef}
              type="file"
              className="hidden"
              accept="image/*,video/*,.pdf,.doc,.docx,.ppt,.pptx,.py,.js,.ts,.html,.css,.json,.zip,.txt"
              onChange={handleFileChange}
            />
            </>}

            <div className="mt-4">
              <label className="block text-sm font-medium text-gray-700 mb-1">
                O pega un link de Google Drive
              </label>
              <input value={form.drive_url} onChange={e => setForm({...form, drive_url: e.target.value})}
                placeholder="https://drive.google.com/..."
                className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
            </div>
          </div>

          {/* Reflexión */}
          <div className="bg-white rounded-xl shadow-sm p-6">
            <h2 className="font-semibold text-blue-900 mb-1">💭 Reflexión de aprendizaje</h2>
            <p className="text-gray-400 text-xs mb-4">Opcional — para el portafolio del estudiante</p>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">¿Qué aprendí con esta evidencia?</label>
                <textarea value={form.reflexion_aprendizaje} onChange={e => setForm({...form, reflexion_aprendizaje: e.target.value})}
                  rows={2} placeholder="Describe tu aprendizaje..."
                  className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">¿Qué fue lo más difícil?</label>
                  <textarea value={form.dificultad} onChange={e => setForm({...form, dificultad: e.target.value})}
                    rows={2} placeholder="Describe la dificultad..."
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">¿Cómo resolví el problema?</label>
                  <textarea value={form.como_resolvi} onChange={e => setForm({...form, como_resolvi: e.target.value})}
                    rows={2} placeholder="Describe tu solución..."
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Herramienta tecnológica utilizada</label>
                  <input value={form.herramienta_usada} onChange={e => setForm({...form, herramienta_usada: e.target.value})}
                    placeholder="Ej: Arduino, Scratch, Python..."
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">¿Usé IA? ¿Cómo y para qué?</label>
                  <input value={form.uso_ia} onChange={e => setForm({...form, uso_ia: e.target.value})}
                    placeholder="Ej: Usé ChatGPT para generar ideas..."
                    className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
                </div>
              </div>
            </div>
          </div>

          {/* Barra de progreso */}
          {loading && uploadProgress > 0 && !(DELL_PILOT && dellFiles.length) && (
            <div className="bg-white rounded-xl shadow-sm p-4">
              <div className="flex justify-between text-xs text-gray-500 mb-1">
                <span>Subiendo archivo...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-2">
                <div className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${uploadProgress}%` }} />
              </div>
            </div>
          )}

          </fieldset>
          {/* Botones */}
          <div className="flex gap-3">
            <button type="submit" disabled={loading}
              className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-8 py-3 rounded-xl transition-colors disabled:opacity-50">
              {loading ? 'Guardando...' : DELL_PILOT && dellTasks.length ? 'Reintentar pendientes' : DELL_PILOT && dellFiles.length > 1 ? 'Guardar evidencias' : '💾 Guardar evidencia'}
            </button>
            <button type="button" disabled={loading} onClick={() => { if (batchRef.current && !window.confirm('Hay cargas pendientes. Si sales, no se conservará el reintento de este lote. ¿Salir?')) return; router.push(returnTo || '/evidencias') }}
              className="border border-gray-300 text-gray-600 px-6 py-3 rounded-xl hover:bg-gray-50 transition-colors">
              Cancelar
            </button>
          </div>
        </form>
      </main>
    </div>
  )
}

export default function NuevaEvidenciaPage() {
  return (
    <Suspense fallback={
      <div className="flex min-h-screen bg-gray-50 items-center justify-center">
        <p className="text-gray-400 animate-pulse text-sm">Cargando...</p>
      </div>
    }>
      <NuevaEvidenciaForm />
    </Suspense>
  )
}
