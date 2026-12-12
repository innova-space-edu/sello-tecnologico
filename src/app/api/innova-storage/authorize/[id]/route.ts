// Authorization only. File bytes never pass through Vercel.
import { LOCAL_DISK_GATEWAY, LOCAL_DISK_IDS, QUOTA_NINE_IDS, privateEvidenceEnabled, localMediaPath } from '@/lib/innova-storage/local-pilot'
export const runtime = 'nodejs'
export const dynamic = 'force-dynamic'
const GATEWAY = 'https://storage-api.innova-space-edu.cl'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const headers = { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff' }
const reply = (status: number, data: object) => Response.json(data, { status, headers })
// Next.js may expose an empty ReadableStream even for a bodyless POST.
async function hasEmptyBody(request: Request): Promise<boolean> {
  const length = request.headers.get('content-length')
  if (length !== null && !/^0+$/.test(length)) return false
  if (!request.body) return true
  const reader = request.body.getReader()
  let timer: ReturnType<typeof setTimeout> | undefined
  try {
    const check = async () => {
      for (;;) {
        const { done, value } = await reader.read()
        if (done) return true
        if (value.byteLength !== 0) return false
      }
    }
    return await Promise.race([
      check(),
      new Promise<boolean>(resolve => { timer = setTimeout(() => resolve(false), 2000) }),
    ])
  } catch {
    return false
  } finally {
    if (timer !== undefined) clearTimeout(timer)
    void reader.cancel().catch(() => {})
  }
}
export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  if (process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED !== 'true' ||
      process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_URL !== GATEWAY ||
      !UUID.test(id) || !privateEvidenceEnabled(id)) return reply(404, { error: 'No disponible' })
  const auth = request.headers.get('authorization') || ''
  if (!/^Bearer [A-Za-z0-9_.-]{20,8192}$/.test(auth)) return reply(401, { error: 'No autorizado' })
  if (!(await hasEmptyBody(request)))
    return reply(413, { error: 'Cuerpo no permitido' })
  if (QUOTA_NINE_IDS.has(id) && process.env.INNOVA_STORAGE_LOCAL_PILOT_ENABLED !== 'true') return reply(503, { error: 'Lector Dell no disponible' })
  try {
    if (process.env.INNOVA_STORAGE_LOCAL_PILOT_ENABLED === 'true' && LOCAL_DISK_IDS.has(id)) {
      // Only the short-lived capability crosses Vercel, never the file bytes.
      const upstream = await fetch(LOCAL_DISK_GATEWAY + '/v1/evidences/' + id + '/ticket', {
        method: 'POST', headers: { Authorization: auth }, cache: 'no-store',
        redirect: 'error', signal: AbortSignal.timeout(20000),
      })
      if (!upstream.ok) return reply([401,403,404,429].includes(upstream.status) ? upstream.status : 503, { error: 'Archivo Dell no disponible' })
      const data = await upstream.json()
      if (!data || !localMediaPath(id, data.path) || data.expires_in !== 300 ||
          !Number.isSafeInteger(data.size_bytes) || data.size_bytes <= 0 ||
          data.size_bytes > 100000000 || !['video/mp4','video/quicktime','video/webm'].includes(data.mime_type))
        return reply(502, { error: 'Respuesta Dell inválida' })
      return reply(200, { url: LOCAL_DISK_GATEWAY + data.path, expires_in: 300, size_bytes: data.size_bytes, mime_type: data.mime_type })
    }
    // Fixed host, no redirects, no caller-controlled URL, no service role key.
    // Dell validates the JWT, profile, evidence RLS, trusted registry and quota.
    const upstream = await fetch(GATEWAY + '/v1/evidences/' + id + '/authorize', {
      method: 'POST', headers: { Authorization: auth }, cache: 'no-store',
      redirect: 'error', signal: AbortSignal.timeout(12000),
    })
    if (!upstream.ok) return reply([401,403,404,429].includes(upstream.status) ? upstream.status : 503, { error: 'No se pudo autorizar' })
    const data = await upstream.json()
    const url = new URL(data.url)
    if (url.protocol !== 'https:' || url.hostname !== '84ed45de70a021c365e93b960c406d48.r2.cloudflarestorage.com' ||
        url.username || url.password || url.port || !url.pathname.startsWith('/innova-crealab/evidencias/') ||
        data.expires_in !== 60 || !Number.isSafeInteger(data.size_bytes) || data.size_bytes <= 0 ||
        data.size_bytes > 100000000 || typeof data.mime_type !== 'string')
      return reply(502, { error: 'Respuesta inválida' })
    return reply(200, { url: url.href, expires_in: 60, size_bytes: data.size_bytes, mime_type: data.mime_type })
  } catch {
    return reply(503, { error: 'Autorización no disponible' })
  }
}
