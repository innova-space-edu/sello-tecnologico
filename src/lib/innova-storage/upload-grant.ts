// Server-only upload capability protocol. No cloud file data, no Supabase key in the grant.
import { createHmac, randomUUID } from 'node:crypto'
// Explicit server-side candidate gate; default remains 1 MiB.
export const MAX_UPLOAD_BYTES = (process.env.INNOVA_DELL_CAPACITY_MIB === '50' && process.env.NEXT_PUBLIC_INNOVA_DELL_CAPACITY_MIB === '50' ? 50 : 1) * 1024 * 1024
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/
const SHA = /^[a-f0-9]{64}$/
const MIME = /^[a-zA-Z0-9.+-]+\/[a-zA-Z0-9.+-]+$/
export type UploadIntent = {
  operation: 'create' | 'replace'
  project_id: string
  evidence_id: string | null
  filename: string
  mime: string
  size: number
  sha256: string
}
export function parseIntent(raw: unknown): UploadIntent {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('invalid upload')
  const r = raw as Record<string, unknown>
  const keys = ['operation','project_id','evidence_id','filename','mime','size','sha256']
  if (Object.keys(r).length !== keys.length || keys.some(k => !Object.hasOwn(r,k))) throw new Error('invalid fields')
  if ((r.operation !== 'create' && r.operation !== 'replace') ||
      typeof r.project_id !== 'string' || !UUID.test(r.project_id) ||
      (r.operation === 'create' ? r.evidence_id !== null : typeof r.evidence_id !== 'string' || !UUID.test(r.evidence_id)) ||
      typeof r.filename !== 'string' || !r.filename || [...r.filename].length > 255 || /[\/\\\x00-\x1f\x7f]/.test(r.filename) ||
      typeof r.mime !== 'string' || r.mime.length > 128 || !MIME.test(r.mime) ||
      typeof r.size !== 'number' || !Number.isSafeInteger(r.size) || r.size < 1 || r.size > MAX_UPLOAD_BYTES ||
      typeof r.sha256 !== 'string' || !SHA.test(r.sha256)) throw new Error('invalid upload')
  return r as UploadIntent
}
type Account = { uid: string; role: string; blocked: boolean; next: string }
type ExistingEvidence = { id: string; project_id: string; created_by: string }
type Checks = { canEditProject: (id: string, uid: string) => Promise<boolean>; evidence: (id: string) => Promise<ExistingEvidence | null> }
export async function authorizeIntent(intent: UploadIntent, account: Account, checks: Checks) {
  const {uid,role,blocked,next} = account
  if (!UUID.test(uid) || blocked !== false || next !== '/dashboard') return false
  if (await checks.canEditProject(intent.project_id, uid) !== true) return false
  if (intent.operation === 'create') return true
  const row = await checks.evidence(intent.evidence_id!)
  // No moving evidence to another project through a file replacement.
  return !!row && row.id === intent.evidence_id && row.project_id === intent.project_id &&
    (row.created_by === uid || ['admin','docente','coordinador'].includes(role))
}
export function signUploadGrant(intent: UploadIntent, uid: string, keyHex: string, now = Math.floor(Date.now()/1000)) {
  const i = parseIntent(intent)
  if (!UUID.test(uid) || !SHA.test(keyHex) || !Number.isSafeInteger(now) || now < 0) throw new Error('invalid configuration')
  const claim = {v:1, aud:'crealab-dell-upload', bucket:'evidencias', operation:i.operation,
    actor_id:uid, project_id:i.project_id, resource_id:i.evidence_id ?? randomUUID(), upload_id:randomUUID(),
    filename:i.filename, mime:i.mime, size:i.size, sha256:i.sha256, iat:now, exp:now+300}
  const payload = Buffer.from(JSON.stringify(claim), 'utf8').toString('base64url')
  const mac = createHmac('sha256', Buffer.from(keyHex,'hex')).update('crealab-upload-v1.'+payload).digest('base64url')
  return { grant:payload+'.'+mac, upload_id:claim.upload_id, evidence_id:claim.resource_id, expires_in:300 }
}
