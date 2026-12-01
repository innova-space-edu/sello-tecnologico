// Fixed Dell-only pilot scope. No caller-controlled hosts or file paths.
export const LOCAL_DISK_GATEWAY = 'https://servidordebian.tailef3faa.ts.net:10000'
export const LOCAL_DISK_IDS = new Set(["521601d9-4e34-467e-bc31-a9c5391cb338","93a03b17-256b-491e-9883-cbd99f7d0d28","4e7ccea7-3f90-4f3f-bf07-0ce8b127c3cc","e0d7fa0e-462f-4d3e-b439-11067c5a0b3c","35128210-7c7c-42c9-bec8-113b068fa02c"])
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
