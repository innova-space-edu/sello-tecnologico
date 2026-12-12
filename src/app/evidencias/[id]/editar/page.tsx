'use client'
import Sidebar from '@/components/Sidebar'
import { createClient } from '@/lib/supabase'
import { isLocalReference } from '@/lib/innova-storage/local-v1-client'
import { useRouter, useParams } from 'next/navigation'
import { useState, useEffect, useRef } from 'react'

const TIPOS = ['documento', 'foto', 'video', 'enlace', 'presentación', 'código']
const MAX_FILE_SIZE = 50 * 1024 * 1024

export default function EditarEvidenciaPage() {
  const router = useRouter()
  const params = useParams()
  const evidenciaId = params.id as string
  const supabase = createClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [loading, setLoading] = useState(false)
  const [loadingDatos, setLoadingDatos] = useState(true)
  const [noAutorizado, setNoAutorizado] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [proyectos, setProyectos] = useState<any[]>([])
  const [archivoSeleccionado, setArchivoSeleccionado] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [localLocked, setLocalLocked] = useState(true)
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
    // Cargar proyectos con curso asociado
    supabase
      .from('projects')
      .select('id, title, course_id, courses(name)')
      .order('title')
      .then(({ data }) => setProyectos(data ?? []))

    const cargar = async () => {
      const { data: { user } } = await supabase.auth.getUser()
      if (!user) { router.push('/login'); return }

      const { data: perfil } = await supabase.from('profiles').select('role').eq('id', user.id).single()
      const esAdmin = ['admin', 'docente', 'coordinador'].includes(perfil?.role ?? '')

      const { data: ev, error } = await supabase
        .from('evidences').select('*').eq('id', evidenciaId).single()

      if (error || !ev) { router.push('/evidencias'); return }

      if (ev.created_by !== user.id && !esAdmin) {
        setNoAutorizado(true)
        setLoadingDatos(false)
        return
      }

      setLocalLocked(isLocalReference(ev.file_url))
      setArchivoSeleccionado(null)
      setPreview(null)
      setForm({
        title: ev.title ?? '',
        description: ev.description ?? '',
        type: ev.type ?? 'documento',
        project_id: ev.project_id ?? '',
        drive_url: ev.drive_url ?? '',
        tags: Array.isArray(ev.tags) ? ev.tags.join(', ') : (ev.tags ?? ''),
        reflexion_aprendizaje: ev.reflexion_aprendizaje ?? '',
        dificultad: ev.dificultad ?? '',
        como_resolvi: ev.como_resolvi ?? '',
        herramienta_usada: ev.herramienta_usada ?? '',
        uso_ia: ev.uso_ia ?? '',
        evidencia_tipo: ev.evidencia_tipo ?? 'inicial',
      })

      setLoadingDatos(false)
    }
    cargar()
  }, [evidenciaId])

  const proyectoSeleccionado = proyectos.find(p => p.id === form.project_id)

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (localLocked) return
    const file = e.target.files?.[0]
    if (!file) return
    if (file.size > MAX_FILE_SIZE) {
      alert('El archivo supera el máximo permitido de 50 MB.')
      e.target.value = ''
      setArchivoSeleccionado(null)
      setPreview(null)
      return
    }
    setArchivoSeleccionado(file)
    if (file.type.startsWith('image/') || file.type.startsWith('video/')) {
      setPreview(URL.createObjectURL(file))
    } else {
      setPreview(null)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    const { data: { user } } = await supabase.auth.getUser()
    const tagsArray = form.tags ? form.tags.split(',').map(t => t.trim()).filter(Boolean) : []

    let file_url = null
    let file_name = null
    let file_type = null
    let file_size = null

    if (localLocked && archivoSeleccionado) { setLoading(false); return }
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

    const updateData: any = {
      title: form.title,
      description: form.description,
      type: form.type,
      ...(!localLocked ? {project_id: form.project_id || null} : {}),
      drive_url: form.drive_url || null,
      tags: tagsArray,
      reflexion_aprendizaje: form.reflexion_aprendizaje || null,
      dificultad: form.dificultad || null,
      como_resolvi: form.como_resolvi || null,
      herramienta_usada: form.herramienta_usada || null,
      uso_ia: form.uso_ia || null,
      evidencia_tipo: form.evidencia_tipo,
    }

    if (archivoSeleccionado) {
      updateData.file_url = file_url
      updateData.file_name = file_name
      updateData.file_type = file_type
      updateData.file_size = file_size
    }

    const { error: updateError } = await supabase
      .from('evidences')
      .update(updateData)
      .eq('id', evidenciaId)

    if (updateError) {
      alert('Error al guardar: ' + updateError.message)
      setLoading(false)
      return
    }

    setUploadProgress(100)
    router.push(`/evidencias/${evidenciaId}`)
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

        {loadingDatos && (
          <div className="flex items-center justify-center h-64">
            <p className="text-gray-400 animate-pulse text-sm">Cargando evidencia...</p>
          </div>
        )}

        {noAutorizado && (
          <div className="flex flex-col items-center justify-center h-64 gap-4">
            <div className="text-5xl">🔒</div>
            <p className="text-gray-600 font-medium">No tienes permiso para editar esta evidencia</p>
            <button onClick={() => router.push('/evidencias')}
              className="text-blue-600 text-sm hover:underline">← Volver</button>
          </div>
        )}

        {!loadingDatos && !noAutorizado && (
          <>
            <div className="mb-8">
              <button onClick={() => router.push(`/evidencias/${evidenciaId}`)}
                className="text-blue-600 text-sm hover:underline">← Volver a la evidencia</button>
              <h1 className="text-2xl font-bold text-blue-900 mt-2">Editar Evidencia</h1>
              <p className="text-gray-500 mt-1 text-sm">Modifica los datos de tu evidencia</p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-6 max-w-3xl">

              {/* Información básica */}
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

                  {/* Selector de proyecto con curso */}
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Proyecto</label>
                    <select disabled={localLocked} value={form.project_id} onChange={e => setForm({...form, project_id: e.target.value})}
                      className="w-full border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400">
                      <option value="">Sin proyecto</option>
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

              {/* Archivo */}
              <div className="bg-white rounded-xl shadow-sm p-6">
                <h2 className="font-semibold text-blue-900 mb-4">📁 Archivo</h2>
                {localLocked ? <p className="text-sm text-slate-600">El archivo Dell y su proyecto se conservan. El reemplazo aún no está habilitado.</p> : <>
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
                      <p className="text-gray-400 text-xs mt-1">{formatSize(archivoSeleccionado.size)} · máximo 50 MB</p>
                      <p className="text-blue-500 text-xs mt-2">Clic para cambiar archivo</p>
                    </div>
                  ) : (
                    <div>
                      <div className="text-4xl mb-3">☁️</div>
                      <p className="font-medium text-gray-700">Clic para reemplazar archivo</p>
                      <p className="text-gray-400 text-xs mt-1">Si no seleccionas uno, se conserva el archivo actual · máx. 50 MB</p>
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
              {loading && uploadProgress > 0 && (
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

              {/* Botones */}
              <div className="flex gap-3 pb-8">
                <button type="submit" disabled={loading}
                  className="bg-blue-600 hover:bg-blue-700 text-white font-semibold px-8 py-3 rounded-xl transition-colors disabled:opacity-50">
                  {loading ? 'Guardando...' : '💾 Guardar cambios'}
                </button>
                <button type="button" onClick={() => router.push(`/evidencias/${evidenciaId}`)}
                  className="border border-gray-300 text-gray-600 px-6 py-3 rounded-xl hover:bg-gray-50 transition-colors">
                  Cancelar
                </button>
              </div>
            </form>
          </>
        )}

      </main>
    </div>
  )
}
