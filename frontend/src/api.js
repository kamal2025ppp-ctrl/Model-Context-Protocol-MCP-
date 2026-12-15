import { reactive } from 'vue'
export const session = reactive({ user: null, ready: false, demo: false })
export class ApiError extends Error {
  constructor(status, code) { super(code); this.status = status; this.code = code }
}
function csrf() {
  const item = document.cookie.split('; ').find(x => x.startsWith('sentinel_csrf='))
  return item ? decodeURIComponent(item.slice('sentinel_csrf='.length)) : ''
}
export async function api(path, { method = 'GET', body, query, signal, file = false } = {}) {
  const url = new URL('/api/v1' + path, location.origin)
  for (const [key, value] of Object.entries(query || {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
  }
  const headers = { Accept: 'application/json' }
  if (method !== 'GET') headers['X-CSRF-Token'] = csrf()
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(url, { method, headers, credentials: 'same-origin', cache: 'no-store', signal, body: body === undefined ? undefined : JSON.stringify(body) })
  if (!response.ok) {
    let code = 'HTTP_' + response.status
    try { code = (await response.json()).error || code } catch {}
    if (response.status === 401) session.user = null
    throw new ApiError(response.status, code)
  }
  if (file) {
    const blob = await response.blob()
    const name = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || 'sentinel-export.json'
    const href = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = href; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(href), 1000)
    return null
  }
  return response.status === 204 ? null : response.json()
}
export function can(...permissions) { return permissions.some(p => session.user?.permissions?.includes(p)) }
export async function restoreSession() {
  try { session.demo = Boolean((await api('/health')).demo_mode) } catch { session.demo = false }
  try { session.user = await api('/auth/me') } catch { session.user = null } finally { session.ready = true }
}
export async function login(username, password) {
  session.user = (await api('/auth/login', { method: 'POST', body: { username, password } })).user
}
export async function logout() {
  await api('/auth/logout', { method: 'POST' }); session.user = null
}
