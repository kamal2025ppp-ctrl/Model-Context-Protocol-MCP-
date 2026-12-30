const protocol = '2025-11-25'

// The embedded frame shares the dashboard tab's sessionStorage, not its HttpOnly token.
export function dashboardContext(){
  const id=sessionStorage.getItem('sentinel-browser-context')
  if(!/^[a-f0-9]{32}$/.test(id||''))throw new Error('session')
  return id
}

export class Gateway {
  #key
  #sid
  #sequence = 0

  #url
  #csrf
  #context

  constructor(key, agentId = null) {
    this.#url = '/mcp'
    if (agentId !== null) {
      if (!Number.isSafeInteger(agentId) || agentId <= 0) throw new Error('agent')
      this.#url = '/api/v1/chat/' + agentId + '/mcp'
      this.#context = dashboardContext()
      const name = 'sentinel_csrf_' + this.#context + '='
      const cookie = document.cookie.split('; ').find(item => item.startsWith(name))
      this.#csrf = cookie ? decodeURIComponent(cookie.slice(name.length)) : ''
    }
    this.#key = key
  }

  #headers() {
    const headers = {

      Accept: 'application/json, text/event-stream',
      'Content-Type': 'application/json'
    }
    if (this.#context !== undefined) {
      headers['X-Sentinel-Context'] = this.#context
      headers['X-CSRF-Token'] = this.#csrf
    } else headers.Authorization = 'Bearer ' + this.#key
    if (this.#sid) {
      headers['Mcp-Session-Id'] = this.#sid
      headers['MCP-Protocol-Version'] = protocol
    }
    return headers
  }

  async #rpc(method, params, notification = false) {
    const id = notification ? undefined : ++this.#sequence
    const response = await fetch(this.#url, {
      method: 'POST', headers: this.#headers(), redirect: 'error', cache: 'no-store',
      signal: AbortSignal.timeout(30000),
      body: JSON.stringify({ jsonrpc: '2.0', id, method, params })
    })
    if (!response.ok) throw new Error('gateway')
    if (notification) return
    const data = await response.json()
    if (data.id !== id || data.jsonrpc !== '2.0' || !data.result || data.error) throw new Error('rpc')
    if (method === 'initialize') {
      this.#sid = response.headers.get('mcp-session-id')
      if (!this.#sid || data.result.protocolVersion !== protocol) throw new Error('session')
    }
    return data.result
  }

  async open() {
    await this.#rpc('initialize', {
      protocolVersion: protocol, capabilities: {}, clientInfo: { name: 'sentinel-chat', version: '1.0' }
    })
    await this.#rpc('notifications/initialized', {}, true)
    const { tools } = await this.#rpc('tools/list', {})
    return tools.map(tool => tool.name)
  }

  async propose(prompt) {
    if (!this.#sid || this.#csrf === undefined) throw new Error('session')
    const response = await fetch(this.#url.replace(/mcp$/, 'plan'), {
      method: 'POST', headers: this.#headers(), redirect: 'error', cache: 'no-store',
      signal: AbortSignal.timeout(190000), body: JSON.stringify({prompt})
    })
    if (!response.ok) {
      let error
      try { error = (await response.json()).error } catch {}
      if (response.status === 429 && error === 'MODEL_COOLDOWN') {
        const delay = Number(response.headers.get('Retry-After'))
        const paused = new Error(error)
        paused.seconds = Number.isInteger(delay) && delay > 0 && delay <= 120 ? delay : 120
        throw paused
      }
      if (['DLP_BLOCKED','DLP_RESPONSE_BLOCKED','CHAT_TOOL_UNAVAILABLE','OLLAMA_DISABLED','OLLAMA_BUSY'].includes(error)) throw new Error(error)
      throw new Error('model')
    }
    return response.json()
  }

  async approvalStatuses(ids) {
    if (!this.#sid || !this.#context) throw new Error('session')
    const response = await fetch(this.#url.replace(/mcp$/, 'approval-status'), {
      method: 'POST', headers: this.#headers(), redirect: 'error', cache: 'no-store',
      signal: AbortSignal.timeout(10000), body: JSON.stringify({ids})
    })
    if (!response.ok) throw new Error('approval status')
    const {statuses} = await response.json()
    if (!statuses || typeof statuses !== 'object' || Array.isArray(statuses)) throw new Error('status')
    return statuses
  }

  call(plan, approval) {
    const params = { name: plan.name, arguments: plan.args }
    if (approval) params._meta = { sentinelApprovalId: approval }
    return this.#rpc('tools/call', params)
  }

  close() {
    if (this.#sid) fetch(this.#url, {
      method: 'DELETE', headers: this.#headers(), redirect: 'error', keepalive: true
    }).catch(() => {})
    this.#csrf = this.#key = this.#sid = null
  }
}

// The local planner accepts one explicit instruction. Tool output is never an instruction.
export function planFor(input, tools) {
  const read = /^(?:اقرأ|اقرا|اعرض|read|show)\s+(?:(?:السجل|record)\s+)?(F\d{3})$/i.exec(input)
  const update = /^(?:عدّل|عدل|حدّث|حدث|update)\s+(?:(?:السجل|record)\s+)?(F\d{3})\s+(?:إلى|الى|to)\s+(.{1,80})$/i.exec(input)
  const status = /^(?:حالة المختبر|lab status)$/i.test(input)
  if (!read && !update && !status) return null
  const tool = status ? 'get_status' : read ? 'read_record' : 'update_record'
  const matches = tools.filter(name => name.endsWith('.' + tool))
  if (matches.length !== 1) return null
  const args = status ? { resource: 'LAB' } : { record_id: (read || update)[1].toUpperCase() }
  if (update) args.value = update[2]
  return { name: matches[0], args }
}

export function interpret(result) {
  const meta = result?._meta
  const id = meta?.sentinelCallId
  if (!(Number.isSafeInteger(id) || (typeof id === 'string' && id.length && id.length <= 128))) {
    return { state: 'unknown' }
  }
  const reason = result.content?.[0]?.text
  switch (meta.sentinelDecision) {
    case 'DENY':
      if (meta.sentinelContained === true) return { id, state: 'contained' }
      return { id, state: new Map([
        ['APPROVAL_PENDING', 'pending'], ['APPROVAL_REJECTED', 'rejected'],
        ['APPROVAL_EXPIRED', 'expired'], ['APPROVAL_INVALIDATED', 'invalidated'],
        ['APPROVAL_CONSUMED', 'consumed']
      ]).get(reason) || 'denied' }
    case 'REQUIRE_APPROVAL': {
      const approval = meta.sentinelApprovalId
      const review = reason === 'RISK_REVIEW' ? 'riskReview' : reason === 'DIRECT_REVIEW' ? 'directReview' : undefined
      return typeof approval === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(approval)
        ? { id, state: 'waiting', approval, review } : { id, state: 'unknown' }
    }
    case 'ALLOW': {
      if (meta.sentinelResponseStatus === 'BLOCKED') return { id, state: 'blocked' }
      if (meta.sentinelExecutionStatus === 'FAILED') return { id, state: 'failed' }
      if (meta.sentinelExecutionStatus !== 'SUCCEEDED' || meta.sentinelResponseStatus !== 'RELEASED'
          || result.isError !== false) break
      const output = result.structuredContent != null ? JSON.stringify(result.structuredContent, null, 2)
        : result.content?.every(c => c.type === 'text' && typeof c.text === 'string')
          ? result.content.map(c => c.text).join('\n') : undefined
      if (typeof output === 'string') return { id, state: 'allowed', output }
    }
  }
  return { id, state: 'unknown' }
}
