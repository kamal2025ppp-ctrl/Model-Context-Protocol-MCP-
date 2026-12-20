import { reactive } from 'vue'
export const session = reactive({ user: null, ready: false, demo: false })
export class ApiError extends Error {
  constructor(status, code) { super(code); this.status = status; this.code = code }
}
// Only a non-credential cookie selector is kept per tab. Session tokens stay HttpOnly.
const contextKey='sentinel-browser-context'
const validContext=id=>/^[a-f0-9]{32}$/.test(id||'')
let context=null, sessionEpoch=0, observedCsrf=''
function freshContext(){return crypto.randomUUID().replaceAll('-','')}
function claimContext(id){
  return new Promise((resolve,reject)=>{
    navigator.locks.request('sentinel-context:'+id,{ifAvailable:true},lock=>{
      resolve(Boolean(lock))
      if(lock)return new Promise(()=>{}) // Released when this document exits.
    }).catch(reject)
  })
}
async function initializeContext(){
  let id=sessionStorage.getItem(contextKey)
  // A duplicated tab can inherit sessionStorage. Never share its live context.
  if(!validContext(id) || !navigator.locks || !await claimContext(id)){
    id=freshContext()
    if(navigator.locks && !await claimContext(id))throw new Error('Session context unavailable')
  }
  sessionStorage.setItem(contextKey,id)
  context=id
}
function csrf(){
  const name='sentinel_csrf_'+context+'='
  const item=document.cookie.split('; ').find(x=>x.startsWith(name))
  return item ? decodeURIComponent(item.slice(name.length)) : ''
}
function announceSession(){observedCsrf=csrf()}
export function watchBrowserSession(){
  document.addEventListener('visibilitychange',async()=>{
    if(document.hidden || !session.user)return
    if(observedCsrf!==csrf()){sessionEpoch++;session.user=null;return}
    const epoch=sessionEpoch
    try{
      const verified=await api('/auth/me')
      if(epoch===sessionEpoch && session.user &&
        (verified.id!==session.user.id || verified.role!==session.user.role)){
        sessionEpoch++;session.user=null
      }
    }catch(e){if(epoch===sessionEpoch && e.status===401)session.user=null}
  })
}
export async function api(path, { method = 'GET', body, query, signal, file = false } = {}) {
  if(!context)throw new ApiError(401,'SESSION_CONTEXT_INVALID')
  const epoch=sessionEpoch, requestCsrf=csrf()
  const url = new URL('/api/v1' + path, location.origin)
  for (const [key, value] of Object.entries(query || {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
  }
  const headers = { Accept: 'application/json', 'X-Sentinel-Context': context }
  if (method !== 'GET') headers['X-CSRF-Token'] = requestCsrf
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(url, { method, headers, credentials: 'same-origin', cache: 'no-store', signal, body: body === undefined ? undefined : JSON.stringify(body) })
  if(epoch!==sessionEpoch)throw new ApiError(409,'SESSION_IDENTITY_MISMATCH')
  if (!response.ok) {
    let code = 'HTTP_' + response.status
    try { code = (await response.json()).error || code } catch {}
    if (response.status === 401 && code==='SESSION_INVALID' && epoch===sessionEpoch && requestCsrf===csrf()) session.user = null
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
  await initializeContext()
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
