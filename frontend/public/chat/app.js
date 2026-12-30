import { Gateway, dashboardContext, interpret, planFor } from './gateway.js'

const copy = {
  mode: ['محاكاة محلية · بوابة فعلية', 'Local simulation · Live gateway'],
  modelLabel: ['وضع المحادثة', 'Chat mode'],
  simulation: ['محاكاة تجريبية', 'Simulation'],
  ollamaMode: ['Qwen3 4B · نموذج محلي', 'Qwen3 4B · Local model'],
  modelHint: ['اكتب طلبك بالعربية أو الإنجليزية. يختار النموذج أداة واحدة ويعرضها للمراجعة قبل التنفيذ.', 'Write a request in Arabic or English. Review the proposed tool before execution.'],
  planning: ['جارٍ استدعاء النموذج المحلي…', 'Waiting for the local model…'],
  proposed: ['راجع العملية أدناه. لم تُرسل إلى البوابة بعد. قد تُنفّذ فور التأكيد إذا سمحت السياسة.', 'Review the operation below. It has not been sent. Confirmation can execute it immediately if permitted.'],
  cancel: ['إلغاء الاقتراح', 'Cancel proposal'],
  cancelled: ['ألغيت الاقتراح. لم تُستدعَ أي أداة.', 'Proposal cancelled. No tool was called.'],
  contained: ['رُفض الطلب وعُزل الوكيل. انتهت جلساته وأُبطلت موافقاته. راجع مسؤول الأمن قبل إعادة الاتصال.', 'Denied and contained. Sessions and approvals revoked. Contact security before reconnecting.'],
  toolUnavailable: ['لا توجد أداة واحدة مطابقة لهذا الطلب. راجع الوكيل والأدوات المتاحة. لم يُرسل الطلب إلى النموذج.', 'No unique tool matches. Check the agent and its tools. Nothing was sent to the model.'],
  modelDisabled: ['النموذج المحلي غير مفعّل على الخادم. شغّل المشروع مع ‎-Ollama‎ أو اختر المحاكاة.', 'Local model disabled. Launch with -Ollama or select simulation.'],
  modelBusy: ['النموذج مشغول بطلب آخر. حاول بعد قليل.', 'Model busy with another request. Try again shortly.'],
  guard: ['لا ترسل كلمات مرور أو بيانات حقيقية. نتائج الأدوات لا تُعاد إلى النموذج.', 'Keep credentials and real data out of chat. Tool results stay out of the model.'],
  proposalLabel: ['اقتراح بانتظار قرارك', 'Proposal for your review'],
  gatewayLabel: ['قرار البوابة', 'Gateway decision'],
  safetyLabel: ['حماية البيانات', 'Data protection'],
  approvalLabel: ['متابعة الموافقة البشرية', 'Human review'],
  operation: ['العملية', 'Operation'],
  read_record: ['قراءة سجل', 'Read record'],
  create_record: ['إنشاء سجل', 'Create record'],
  update_record: ['تعديل سجل', 'Update record'],
  get_status: ['حالة المختبر', 'Lab status'],
  record: ['السجل', 'Record'],
  value: ['القيمة المطلوبة', 'Requested value'],
  evidence: ['معرّف الاستدعاء', 'Call ID'],
  reviewId: ['رقم طلب الموافقة', 'Approval ID'],
  aiPlaceholder: ['اكتب سؤالك أو طلبك…', 'Ask a question or request an operation…'],
  directReview: ['تتطلب هذه العملية موافقة بشرية لأن الطلب من عميل MCP مباشر. لم تُنفّذ بعد.', 'Direct MCP calls require human review. Nothing has run yet.'],
  riskReview: ['تجاوز الطلب حد المخاطر ويحتاج إلى موافقة بشرية. لم تُنفّذ العملية.', 'Risk threshold reached. Human review required before execution.'],
  dispatch: ['تأكيد وإرسال إلى البوابة', 'Confirm and send to gateway'],
  answer: ['رد النموذج المحلي · لم تُستدعَ أداة', 'Local model response · No tool called'],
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
let isolated = false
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

function proposal(article, turn) {
  const box = add(article, 'div', '')
  box.className = 'proposal'
  const operation = turn.plan.name.split('.').at(-1)
  const field = (label, value) => {
    const field = add(box, 'div', '')
    add(field, 'span', t(label))
    add(field, 'bdi', String(value))
  }
  field('operation', ['read_record','create_record','update_record','get_status'].includes(operation)
    ? t(operation) : turn.plan.name)
  field('tools', turn.plan.name)
  if (turn.plan.args.record_id) field('record', turn.plan.args.record_id)
  if (turn.plan.args.value != null) field('value', turn.plan.args.value)
  const details = add(box, 'details', '')
  add(details, 'summary', t('details'))
  add(details, 'pre', JSON.stringify(turn.plan.args, null, 2)).dir = 'ltr'
  const actions = add(article, 'div', '')
  actions.className = 'choice'
  const confirm = add(actions, 'button', t('dispatch'), () => {
    if (turn.state === 'proposed') execute(turn.input, turn.plan, undefined, turn)
  })
  confirm.className = 'primary'
  add(actions, 'button', t('cancel'), () => {
    if (turn.state !== 'proposed' || busy) return
    turn.state = 'cancelled'
    delete turn.plan
    render(true)
    $('prompt').focus()
  }).className = 'cancel-proposal'
}

function counterText() {
  $('count').textContent = $('prompt').value.length + ' / ' + $('prompt').maxLength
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
  $('composer').querySelector('button').disabled = busy || isolated
  $('prompt').disabled = busy || isolated
  $('guard').hidden = !modelMode
  $('suggestions').hidden = isolated
  $('prompt').maxLength = modelMode ? 1000 : 180
  $('prompt').placeholder = t(modelMode ? 'aiPlaceholder' : 'placeholder')
  $('prompt').setAttribute('aria-label', $('prompt').placeholder)
  if ($('prompt').value !== current.draft) $('prompt').value = current.draft
  counterText()
  $('welcome').hidden = !!current.turns.length
  $('notice').textContent = isolated ? t('contained') : busy ? t(current.turns.at(-1)?.state === 'planning' ? 'planning' : 'running') : t('privacy')
  for (const id of ['history', 'tools', 'suggestions', 'messages']) $(id).replaceChildren()
  for (const thread of threads) {
    const title = t('chat') + ' ' + thread.number
    const actionable = thread.turns.some(item => ['approved','proposed'].includes(item.state))
    const button = add($('history'), 'button', title, () => { current = thread; render() })
    if (actionable) button.classList.add('needs-action')
    if (thread === current) {
      button.setAttribute('aria-current', 'true')
      $('subject').textContent = title
    }
  }
  for (const name of tools.length ? tools : [t('empty')]) add($('tools'), 'code', name)
  for (const pair of copy.examples) {
    add($('suggestions'), 'button', pair[lang], () => {
      $('prompt').value = current.draft = pair[lang]
      counterText()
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
    const label = turn.state === 'proposed' ? 'proposalLabel'
      : ['dlpBlocked','dlpResponseBlocked','modelCooldown'].includes(turn.state) ? 'safetyLabel'
      : liveApprovalStates.has(turn.state) ? 'approvalLabel' : turn.id != null ? 'gatewayLabel' : null
    if (label) add(article, 'small', t(label))
    const message = turn.state === 'waiting' && turn.review ? t(turn.review) : status
    add(article, 'b', message)
    if (turn.output != null) add(article, 'pre', turn.output).dir = 'auto'
    if (turn.state === 'proposed') proposal(article, turn)
    else if (turn.plan) {
      const details = add(article, 'details', '')
      add(details, 'summary', t('details'))
      add(details, 'code', turn.plan.name).dir = 'ltr'
      if (turn.id != null) {
        add(details, 'span', t('evidence'))
        add(details, 'code', String(turn.id)).dir = 'ltr'
      }
    }
    if (turn.approval) {
      add(article, 'span', t('reviewId')).className = 'review-label'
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
  if (!embedded || isolated || stopped || pollRunning || busy || document.hidden) return
  const pending = threads.flatMap(thread => thread.turns).filter(turn =>
    turn.approval && liveApprovalStates.has(turn.state)).slice(0, 16)
  if (!pending.length) return
  const snapshot = pending.map(turn => ({turn, state: turn.state, id: turn.approval}))
  let changed = false
  pollRunning = true
  try {
    const statuses = await gateway.approvalStatuses(snapshot.map(item => item.id))
    if (stopped || isolated) return
    for (const {turn, state, id} of snapshot) {
      if (turn.state !== state || turn.approval !== id || busy) continue
      const next = approvalStates.get(statuses[id]) || 'unavailable'
      changed ||= next !== state || Boolean(turn.statusUnavailable)
      turn.state = next
      turn.statusUnavailable = false
    }
  } catch {
    if (stopped || isolated) return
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
  if (busy || isolated || (embedded && approval && (existing?.state !== 'approved' || existing.statusUnavailable))) return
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
      if (result.state === 'contained') {
        isolated = true
        clearTimeout(pollTimer)
        gateway.close()
        for (const thread of threads) {
          thread.draft = ''
          for (const item of thread.turns) {
            if (item.state === 'proposed') {
              item.state = 'cancelled'
              delete item.plan
            } else if (liveApprovalStates.has(item.state)) {
              item.state = 'invalidated'
              item.used = true
            }
          }
        }
      }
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
      : error.message === 'MODEL_COOLDOWN' ? 'modelCooldown'
      : error.message === 'CHAT_TOOL_UNAVAILABLE' ? 'toolUnavailable'
      : error.message === 'OLLAMA_DISABLED' ? 'modelDisabled'
      : error.message === 'OLLAMA_BUSY' ? 'modelBusy' : 'modelFailed'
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
$('prompt').oninput = event => { current.draft = event.target.value; counterText() }
$('composer').onsubmit = event => {
  event.preventDefault()
  const input = current.draft.trim()
  if (isolated || busy || !input) return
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
