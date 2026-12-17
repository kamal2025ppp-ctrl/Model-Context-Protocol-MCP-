import { reactive } from 'vue'
export const session = reactive({ user: null, ready: false, demo: false })
export class ApiError extends Error {
  constructor(status, code) { super(code); this.status = status; this.code = code }
}
function csrf() {
  const item = document.cookie.split('; ').find(x => x.startsWith('sentinel_csrf='))
  return item ? decodeURIComponent(item.slice('sentinel_csrf='.length)) : ''
}
let sessionEpoch=0
let observedCsrf=''
const sessionSignal='sentinel-session-change'
function announceSession(){
  observedCsrf=csrf()
  try { localStorage.setItem(sessionSignal,Date.now()+':'+Math.random()) } catch {}
}
export function watchBrowserSession(){
  function reloadHome(){location.replace('/ui/#/session-resume');location.reload()}
  window.addEventListener('storage',event=>{if(event.key===sessionSignal)reloadHome()})
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&observedCsrf!==csrf())reloadHome()})
}
export async function api(path, { method = 'GET', body, query, signal, file = false } = {}) {
  const epoch=sessionEpoch, requestCsrf=csrf()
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
    if (response.status === 401 && epoch===sessionEpoch && requestCsrf===csrf()) session.user = null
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
  try { session.user = await api('/auth/me') } catch { session.user = null } finally { observedCsrf=csrf(); session.ready = true }
}
export async function login(username, password) {
  const expected=username.trim().toLowerCase()
  sessionEpoch++; session.user=null
  const result=await api('/auth/login', { method: 'POST', body: { username:expected, password } })
  const verified=await api('/auth/me')
  if(!verified || verified.username!==expected || result.user?.id!==verified.id || result.user?.role!==verified.role){
    // Do not expose a workspace when the browser cookie identifies another account.
    try { await api('/auth/logout',{method:'POST'}) } catch {}
    announceSession()
    throw new ApiError(409,'SESSION_IDENTITY_MISMATCH')
  }
  session.user=verified
  announceSession()
}
export async function logout() {
  sessionEpoch++
  try { await api('/auth/logout', { method: 'POST' }) }
  catch(e){if(e.status!==401)throw e}
  session.user=null
  announceSession()
}
