// Fixed Dell-only pilot scope. No caller-controlled hosts or file paths.
export const LOCAL_DISK_GATEWAY = 'https://servidordebian.tailef3faa.ts.net:10000'
const EXISTING_LOCAL_IDS = ["521601d9-4e34-467e-bc31-a9c5391cb338","93a03b17-256b-491e-9883-cbd99f7d0d28","4e7ccea7-3f90-4f3f-bf07-0ce8b127c3cc","e0d7fa0e-462f-4d3e-b439-11067c5a0b3c","35128210-7c7c-42c9-bec8-113b068fa02c"]
// Keep the quota group independently disabled until production authorization is certified.
export const QUOTA_NINE_IDS = new Set(["6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a","78570e09-2a95-47a7-844e-45ae6b2ed224","ffd596aa-a7af-4aa4-a335-577388e54661","dd945382-7d6f-4a03-af86-90363a507d93","f881bf71-2eb4-4adc-9758-de17edb2e8b9","868b1428-0978-4dc9-ab32-af899f55570a","a30f2f96-5db1-4ee3-bce7-f31315812643","468c2b98-90da-4bfe-981e-39fda95fd803","d3b19b72-24db-41a0-a668-4d4c5f93b8fa"])
export const LOCAL_DISK_IDS = new Set([...EXISTING_LOCAL_IDS, ...QUOTA_NINE_IDS])
export function quotaEvidenceEnabled(id: string) {
  return process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED === 'true' &&
    process.env.NEXT_PUBLIC_INNOVA_STORAGE_QUOTA_NINE_ENABLED === 'true' &&
    QUOTA_NINE_IDS.has(id)
}
export function privateEvidenceEnabled(id: string) {
  if (QUOTA_NINE_IDS.has(id)) return quotaEvidenceEnabled(id)
  return process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_ENABLED === 'true' &&
    [process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_PILOT_EVIDENCE_ID || '',
      ...(process.env.NEXT_PUBLIC_INNOVA_STORAGE_DELL_EVIDENCE_IDS || '').split(',')]
      .some(value => value.trim() === id)
}
const originalQuotaUrls = new Map<string,string>([["6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788963210837.mp4"],["78570e09-2a95-47a7-844e-45ae6b2ed224","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788360067536.mp4"],["ffd596aa-a7af-4aa4-a335-577388e54661","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397648855.mov"],["dd945382-7d6f-4a03-af86-90363a507d93","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397709951.mov"],["f881bf71-2eb4-4adc-9758-de17edb2e8b9","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788962507051.mp4"],["868b1428-0978-4dc9-ab32-af899f55570a","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1787755947275.mov"],["a30f2f96-5db1-4ee3-bce7-f31315812643","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/4ab06137-29ab-4178-9be1-c4ae4068edfb/1788527522086.mp4"],["468c2b98-90da-4bfe-981e-39fda95fd803","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/4ab06137-29ab-4178-9be1-c4ae4068edfb/1787930944572.mp4"],["d3b19b72-24db-41a0-a668-4d4c5f93b8fa","https://xfleqorozycfdmefdejs.supabase.co/storage/v1/object/public/evidencias/0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397919323.mov"]])
export function quotaOriginalEnabled(id:string,url:unknown) {
  return quotaEvidenceEnabled(id) && typeof url==='string' && originalQuotaUrls.get(id)===url
}
export function privateFileEnabled(id:string,url:unknown) {
  return QUOTA_NINE_IDS.has(id) ? quotaOriginalEnabled(id,url) : privateEvidenceEnabled(id)
}
export function evidenceFileHref(id: string, legacy: string | null | undefined) {
  return legacy && quotaOriginalEnabled(id,legacy) ? '/evidencias/' + id : legacy
}
export function localMediaPath(id: string, path: unknown): path is string {
  if (!LOCAL_DISK_IDS.has(id) || typeof path !== 'string') return false
  const prefix = '/v1/evidences/' + id + '/media/'
  return path.startsWith(prefix) && /^[A-Za-z0-9_-]{43}$/.test(path.slice(prefix.length))
}
export function localMediaUrl(id: string, raw: string): boolean {
  try {
    const url = new URL(raw)
    return url.origin === LOCAL_DISK_GATEWAY && !url.username && !url.password &&
      !url.search && !url.hash && localMediaPath(id, url.pathname) && url.href === raw
  } catch { return false }
}
