import { Gateway, dashboardContext, interpret, planFor } from './gateway.js'

const copy = {
  mode: ['محاكاة محلية · بوابة فعلية', 'Local simulation · Live gateway'],
  modelLabel: ['وضع المحادثة', 'Chat mode'],
  simulation: ['محاكاة تجريبية', 'Simulation'],
  ollamaMode: ['Qwen3 4B · نموذج محلي', 'Qwen3 4B · Local model'],
  modelHint: ['اكتب طلبك بالعربية أو الإنجليزية. يختار النموذج أداة واحدة ويعرضها للمراجعة قبل التنفيذ.', 'Write a request in Arabic or English. Review the proposed tool before execution.'],
  planning: ['جارٍ استدعاء النموذج المحلي…', 'Waiting for the local model…'],
  proposed: ['فهمت طلبك. اضغط تأكيد الطلب للتحقق من صلاحياتك وتنفيذه إذا سمحت البوابة.', 'Request understood. Confirm to check permissions and execute only if the gateway permits.'],
  dispatch: ['تأكيد الطلب', 'Confirm request'],
  answer: ['رد النموذج المحلي', 'Local model response'],
  privateMessage: ['محتوى غير محفوظ', 'Content not retained'],
  dlpBlocked: ['حُجبت الرسالة قبل إرسالها إلى النموذج لأسباب أمنية. أعد صياغتها دون بيانات حساسة أو أوامر لتجاوز الصلاحيات.', 'Message blocked before reaching the model for security reasons. Remove sensitive data or policy overrides.'],
  dlpResponseBlocked: ['حُجب رد النموذج لأسباب أمنية. لطلب تعديل استخدم صيغة «عدّل السجل F002 إلى Demo update».', 'Model response blocked for security reasons. For changes use “Update record F002 to Demo update”.'],
  modelCooldown: ['توقفت طلبات النموذج مؤقتًا بسبب تكرار الرسائل المحظورة. يمكنك المحاولة بعد {time}.', 'Model requests paused after repeated blocked messages. Retry after {time}.'],
  modelFailed: ['تعذر الحصول على رد من Ollama. تحقق من تشغيله محليًا وتنزيل qwen3:4b-instruct وتفعيل وضع Ollama في الخادم.', 'Ollama did not respond successfully. Check the local service, qwen3:4b-instruct and server opt-in.'],
  dashboard: ['لوحة التحكم ↗', 'Dashboard ↗'], exit: ['قطع الاتصال', 'Disconnect'],
  title: ['محادثة الأدوات', 'Tool chat'],
  intro: ['استخدم رمز وكيل MCP من صفحة العملاء في لوحة التحكم. لا تحتاج إلى اشتراك أو مفتاح نموذج.', 'Use an MCP agent credential from the dashboard’s Clients page. No model key or subscription required.'],
  key: ['رمز الوكيل', 'Agent credential'], connect: ['اتصال بالبوابة', 'Connect to gateway'],
  privacy: ['تُحفظ المحادثات والرمز في ذاكرة الصفحة فقط. تسجّل البوابة الاستدعاءات للتدقيق.', 'Chats and credentials stay in page memory. The gateway audits calls.'],
  error: ['تعذر الاتصال. تحقق من الرمز وعنوان البوابة.', 'Connection failed. Check the credential and gateway origin.'],
  create: ['＋ محادثة جديدة', '＋ New chat'], history: ['المحادثات', 'Conversations'],
  tools: ['الأدوات المكتشفة', 'Discovered tools'], remove: ['حذف المحادثة', 'Delete chat'],
  confirm: ['حذف المحادثة المحلية؟ سيبقى سجل التدقيق وأي طلب موافقة لدى البوابة.', 'Delete local chat? Gateway approvals and audit records will remain.'],
  welcome: ['ما الذي تريد تنفيذه؟', 'What would you like to run?'],
  hint: ['اختر مثالًا ثم اضغط إرسال. تدعم المحاكاة قراءة السجلات وتعديلها والتحقق من حالة المختبر.', 'Pick an example, then send. The simulation supports record reads, updates and lab status.'],
  send: ['إرسال', 'Send'], placeholder: ['اكتب أمرًا تجريبيًا…', 'Type a demo command…'],
  running: ['جارٍ التحقق والتنفيذ…', 'Checking with the gateway…'],
  allowed: ['تم السماح بطلبك وتنفيذ العملية بنجاح. النتيجة أدناه.', 'Your request was allowed and executed successfully. See the result below.'],
  denied: ['تم رفض طلبك وفق السياسات الأمنية. لم يتم تنفيذ العملية.', 'Your request was denied by security policy. The operation was not executed.'],
  waiting: ['يتطلب طلبك موافقة بشرية قبل التنفيذ. تم إنشاء طلب الموافقة، ولم تُنفذ العملية بعد. استأنف بعد موافقة المراجع.', 'Your request requires human approval. An approval request was created; the operation has not executed. Resume after reviewer approval.'],
  rejected: ['رفض المراجع الطلب.', 'The reviewer rejected the request.'],
  pending: ['الموافقة ما زالت معلقة.', 'Approval is still pending.'],
  approved: ['تمت الموافقة البشرية. اضغط استئناف لإرسال الطلب نفسه إلى البوابة.', 'Human approval granted. Resume to send the same request to the gateway.'],
  expired: ['انتهت صلاحية طلب الموافقة.', 'Approval expired.'],
  invalidated: ['أُبطلت الموافقة.', 'Approval invalidated.'],
  consumed: ['استُخدمت الموافقة بالفعل. راجع سجل التدقيق لمعرفة نتيجة التنفيذ.', 'Approval already consumed. Check the audit for the execution outcome.'],
  unavailable: ['الطلب غير متاح لهذه الجلسة.', 'Approval not available to this session.'],
  approvalStatusFailed: ['تعذر التحقق من حالة الموافقة. سيعاد التحقق تلقائيًا.', 'Could not verify approval status. Retrying automatically.'],
  resume: ['استئناف بعد الموافقة', 'Resume after approval'],
  resumed: ['أُرسل طلب الاستئناف', 'Resume submitted'],
  blocked: ['حجبت البوابة النتيجة. راجع السجل قبل تكرار الطلب.', 'Response blocked. Check the audit before repeating.'],
  failed: ['تعذّر تنفيذ الأداة.', 'Tool execution failed.'],
  unknown: ['لم تتأكد النتيجة. راجع سجل التدقيق قبل إعادة الإرسال.', 'Outcome uncertain. Check the audit before resending.'],
  unsupported: ['لم يُرسل طلب. استخدم صيغة الأمثلة وتأكد من توفر أداة واحدة مطابقة.', 'Nothing sent. Check the example syntax and that exactly one matching tool is available.'],
  details: ['التفاصيل التقنية', 'Technical details'],
  chat: ['محادثة', 'Chat'], empty: ['لا توجد أدوات', 'No tools'],
  examples: [['اقرأ السجل F001', 'Read record F001'], ['اقرأ السجل F003', 'Read record F003'],
    ['عدّل السجل F002 إلى Demo update', 'Update record F002 to Demo update'], ['حالة المختبر', 'Lab status']]
}

const $ = id => document.getElementById(id)
let lang = 0, modelMode = false, gateway, tools = [], threads = [], current, counter = 0, busy = false
const embedded = window.parent !== window && new URLSearchParams(location.search).has('dashboard')
if (embedded) {
  lang = localStorage.getItem('sentinel-language') === 'en' ? 1 : 0
  document.body.classList.add('embedded')
  Object.assign(copy, {
    title: ['اختر وكيلًا', 'Choose an agent'],
    intro: ['اتصل بأحد وكلائك النشطين باستخدام جلسة لوحة التحكم.', 'Connect with an active agent you own using your dashboard session.'],
    key: ['وكيل MCP', 'MCP agent'],
    privacy: ['تُحفظ المحادثة مؤقتًا في هذه الصفحة. تسجّل البوابة الاستدعاءات للتدقيق.', 'Chats stay in this page. The gateway audits calls.'],
    error: ['تعذر الاتصال. تحقق من جلسة الدخول وصلاحيات الوكيل.', 'Connection failed. Check your session and agent access.'],
    exit: ['تبديل الوكيل', 'Switch agent'],
    none: ['لا يوجد وكيل نشط تملكه.', 'You have no active agents.'],
    loading: ['جارٍ تحميل الوكلاء…', 'Loading agents…'],
    switch: ['تبديل الوكيل يمسح المحادثات المحلية. متابعة؟', 'Switching agents clears local chats. Continue?']
  })
  $('key').disabled = $('key').hidden = true
  document.querySelector('label[for=key]').htmlFor = 'agent'
  $('agent').hidden = false
  $('model-choice').hidden = false
  window.addEventListener('keydown', event => {
    if (event.key === 'Escape') parent.postMessage('sentinel:minimize', location.origin)
  })
}

async function loadAgents() {
  busy = true
  render()
  $('agent').add(new Option(t('loading'), ''))
  try {
    const response = await fetch('/api/v1/chat/agents', { cache: 'no-store', redirect: 'error', headers: {'X-Sentinel-Context': dashboardContext()} })
    if (!response.ok) throw new Error('session')
    const {items} = await response.json()
    $('agent').replaceChildren()
    for (const item of items) $('agent').add(new Option(item.name, String(item.id)))
    if (!items.length) $('error').textContent = t('none')
    else $('agent').disabled = busy = false
  } catch {
    $('agent').replaceChildren()
    $('error').textContent = t('error')
  }
  render()
}

const t = key => copy[key][lang]

function add(parent, tag, value, handler) {
  const el = document.createElement(tag)
  el.textContent = value
  if (handler) {
    el.onclick = handler
    el.disabled = busy
  }
  parent.append(el)
  return el
}

function create() {
  current = { number: ++counter, turns: [], draft: '' }
  threads.unshift(current)
  render()
}

function render(preserveScroll = false) {
  const scroll = $('scroll').scrollTop
  document.documentElement.lang = lang ? 'en' : 'ar'
  document.documentElement.dir = lang ? 'ltr' : 'rtl'
  document.querySelectorAll('[data-i]').forEach(el => { el.textContent = t(el.dataset.i) })
  $('language').textContent = lang ? 'العربية' : 'English'
  $('start').hidden = !!current
  $('room').hidden = $('exit').hidden = !current
  $('connect').querySelector('button').disabled = busy
  $('model').disabled = busy
  if (modelMode) {
    document.querySelector('[data-i=mode]').textContent = t('ollamaMode')
    document.querySelector('[data-i=hint]').textContent = t('modelHint')
  }
  if (!current) return
  for (const id of ['exit', 'create', 'remove', 'prompt']) $(id).disabled = busy
  $('composer').querySelector('button').disabled = busy
  $('prompt').maxLength = modelMode ? 1000 : 180
  $('prompt').placeholder = t('placeholder')
  $('prompt').setAttribute('aria-label', t('placeholder'))
  if ($('prompt').value !== current.draft) $('prompt').value = current.draft
  $('welcome').hidden = !!current.turns.length
  $('notice').textContent = busy ? t(current.turns.at(-1)?.state === 'planning' ? 'planning' : 'running') : t('privacy')
  for (const id of ['history', 'tools', 'suggestions', 'messages']) $(id).replaceChildren()
  for (const thread of threads) {
    const title = thread.turns[0]?.input || t('chat') + ' ' + thread.number
    const button = add($('history'), 'button', title, () => { current = thread; render() })
    if (thread === current) {
      button.setAttribute('aria-current', 'true')
      $('subject').textContent = title
    }
  }
  for (const name of tools.length ? tools : [t('empty')]) add($('tools'), 'code', name)
  for (const pair of copy.examples) {
    add($('suggestions'), 'button', pair[lang], () => {
      $('prompt').value = current.draft = pair[lang]
      $('prompt').focus()
    })
  }
  for (const turn of current.turns) {
    const article = add($('messages'), 'article', '')
    article.dataset.state = turn.state
    add(article, 'p', turn.input).dir = 'auto'
    const status = turn.retryAt
      ? t(turn.state).replace('{time}', new Date(turn.retryAt).toLocaleTimeString(lang ? 'en' : 'ar'))
      : t(turn.state)
    add(article, 'b', status)
    if (turn.output != null) add(article, 'pre', turn.output).dir = 'auto'
    if (turn.plan) {
      const details = add(article, 'details', '')
      add(details, 'summary', t('details'))
      add(details, 'code', turn.plan.name + (turn.id != null ? '  /  #' + turn.id : '')).dir = 'ltr'
      if (turn.state === 'proposed') add(details, 'pre', JSON.stringify(turn.plan.args, null, 2)).dir = 'auto'
    }
    if (turn.state === 'proposed') {
      add(article, 'button', t('dispatch'), () => execute(turn.input, turn.plan, undefined, turn))
    }
    if (turn.approval) {
      add(article, 'code', turn.approval).className = 'approval'
      if (embedded) {
        if (turn.statusUnavailable) add(article, 'p', t('approvalStatusFailed')).setAttribute('role', 'status')
        if (turn.state === 'approved' && !turn.statusUnavailable) {
          add(article, 'button', t('resume'), () => execute(turn.input, turn.plan, turn.approval, turn))
        }
      } else if (!turn.used) add(article, 'button', t('resume'), () => {
        turn.used = true
        turn.state = 'resumed'
        execute(t('resume'), turn.plan, turn.approval)
      })
    }
  }
  $('scroll').scrollTop = preserveScroll ? scroll : $('scroll').scrollHeight
}

// Read-only polling of original-session requests; never resume automatically.
const liveApprovalStates = new Set(['waiting', 'approved', 'pending'])
const approvalStates = new Map([
  ['PENDING', 'waiting'], ['APPROVED', 'approved'], ['REJECTED', 'rejected'],
  ['EXPIRED', 'expired'], ['INVALIDATED', 'invalidated'], ['CONSUMED', 'consumed']
])
let pollRunning = false, pollTimer, stopped = false
async function pollApprovals() {
  if (!embedded || stopped || pollRunning || busy || document.hidden) return
  const pending = threads.flatMap(thread => thread.turns).filter(turn =>
    turn.approval && liveApprovalStates.has(turn.state)).slice(0, 16)
  if (!pending.length) return
  const snapshot = pending.map(turn => ({turn, state: turn.state, id: turn.approval}))
  let changed = false
  pollRunning = true
  try {
    const statuses = await gateway.approvalStatuses(snapshot.map(item => item.id))
    if (stopped) return
    for (const {turn, state, id} of snapshot) {
      if (turn.state !== state || turn.approval !== id || busy) continue
      const next = approvalStates.get(statuses[id]) || 'unavailable'
      changed ||= next !== state || Boolean(turn.statusUnavailable)
      turn.state = next
      turn.statusUnavailable = false
    }
  } catch {
    if (stopped) return
    for (const {turn, state, id} of snapshot) {
      if (turn.state !== state || turn.approval !== id || busy) continue
      changed ||= !turn.statusUnavailable
      turn.statusUnavailable = true
    }
  } finally {
    pollRunning = false
    if (changed && !stopped && !busy) render(true)
  }
}
function schedulePoll() {
  clearTimeout(pollTimer)
  if (!embedded || stopped) return
  pollTimer = setTimeout(async () => {
    await pollApprovals()
    schedulePoll()
  }, 3000)
}

async function execute(input, plan, approval, existing) {
  if (busy || (embedded && approval && (existing?.state !== 'approved' || existing.statusUnavailable))) return
  const turn = existing || { input, plan }
  turn.state = plan ? 'running' : 'unsupported'
  if (!existing) current.turns.push(turn)
  busy = !!plan
  render()
  if (plan) {
    try {
      const result = interpret(await gateway.call(plan, approval))
      if (result.state === 'pending' && approval) result.approval = approval
      Object.assign(turn, result)
      if (embedded) turn.statusUnavailable = false
    } catch {
      turn.state = 'unknown'
    }
  }
  busy = false
  render()
  $('prompt').focus()
}

async function askModel(input) {
  const turn = {input: t('privateMessage'), state: 'planning'}
  current.turns.push(turn)
  busy = true
  render()
  try {
    const reply = await gateway.propose(input)
    if (reply.plan) {
      if (!tools.includes(reply.plan.name) || !reply.plan.args ||
          typeof reply.plan.args !== 'object' || Array.isArray(reply.plan.args)) throw new Error('plan')
      turn.plan = reply.plan
      turn.state = 'proposed'
    } else {
      if (typeof reply.text !== 'string') throw new Error('reply')
      turn.output = reply.text
      turn.state = 'answer'
    }
    turn.input = input
  } catch (error) {
    turn.input = t('privateMessage')
    if (error.message === 'MODEL_COOLDOWN') turn.retryAt = Date.now() + error.seconds * 1000
    turn.state = error.message === 'DLP_BLOCKED' ? 'dlpBlocked'
      : error.message === 'DLP_RESPONSE_BLOCKED' ? 'dlpResponseBlocked'
      : error.message === 'MODEL_COOLDOWN' ? 'modelCooldown' : 'modelFailed'
  }
  busy = false
  render()
  $('prompt').focus()
}

$('connect').onsubmit = async event => {
  event.preventDefault()
  if (busy) return
  busy = true
  $('error').textContent = ''
  modelMode = embedded && $('model').value === 'ollama'
  gateway = embedded ? new Gateway(null, Number($('agent').value)) : new Gateway($('key').value.trim())
  $('key').value = ''
  render()
  try {
    tools = await gateway.open()
    if (embedded) document.querySelector('header strong').textContent = $('agent').selectedOptions[0].text
    busy = false
    create()
  } catch {
    gateway.close()
    busy = false
    $('error').textContent = t('error')
    render()
  }
}
$('language').onclick = () => { lang = 1 - lang; $('error').textContent = ''; render() }
$('create').onclick = create
$('remove').onclick = () => {
  if (current.turns.length && !confirm(t('confirm'))) return
  threads = threads.filter(thread => thread !== current)
  current = threads[0]
  if (current) render()
  else create()
}
$('prompt').oninput = event => { current.draft = event.target.value }
$('composer').onsubmit = event => {
  event.preventDefault()
  const input = current.draft.trim()
  if (busy || !input) return
  current.draft = ''
  if (modelMode) askModel(input)
  else execute(input, planFor(input, tools))
}
$('exit').onclick = () => {
  if (embedded && threads.some(thread => thread.turns.length) && !confirm(t('switch'))) return
  gateway.close()
  location.reload()
}
window.addEventListener('pagehide', () => {
  stopped = true
  clearTimeout(pollTimer)
  gateway?.close()
})
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) pollApprovals()
})
window.addEventListener('pageshow', event => { if (event.persisted) location.reload() })
if (embedded) { loadAgents(); schedulePoll() }
else render()
