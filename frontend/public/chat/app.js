import { Gateway, dashboardContext, interpret, planFor } from './gateway.js'

const copy = {
  mode: ['محاكاة محلية · بوابة فعلية', 'Local simulation · Live gateway'],
  modelLabel: ['وضع المحادثة', 'Chat mode'],
  simulation: ['محاكاة تجريبية', 'Simulation'],
  ollamaMode: ['Qwen3 4B · نموذج محلي', 'Qwen3 4B · Local model'],
  modelHint: ['اكتب طلبك بالعربية أو الإنجليزية. يختار النموذج أداة واحدة ويعرضها للمراجعة قبل التنفيذ.', 'Write a request in Arabic or English. Review the proposed tool before execution.'],
  planning: ['جارٍ استدعاء النموذج المحلي…', 'Waiting for the local model…'],
  proposed: ['اقتراح النموذج. راجع الأداة ومعاملاتها.', 'Model proposal. Review the tool and arguments.'],
  dispatch: ['إرسال إلى البوابة', 'Send to gateway'],
  answer: ['رد النموذج المحلي', 'Local model response'],
  modelFailed: ['تعذر الحصول على رد من Ollama. تحقق من تشغيله محليًا وتنزيل qwen3:4b وتفعيل وضع Ollama في الخادم.', 'Ollama did not respond successfully. Check the local service, qwen3:4b and server opt-in.'],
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
  allowed: ['سُمح بالطلب ونُفّذ', 'Allowed and executed'],
  denied: ['رفضت البوابة الطلب. تحقق من صلاحية الوكيل والمورد وحالة الموافقة.', 'Gateway denied the request. Check agent access, resource and approval status.'],
  waiting: ['بانتظار موافقة بشرية. اطلب من المراجع التحقق من الرقم ثم استأنف بعد الموافقة.', 'Awaiting human review. Ask a reviewer to verify the ID, then resume after approval.'],
  rejected: ['رفض المراجع الطلب.', 'The reviewer rejected the request.'],
  pending: ['الموافقة ما زالت معلقة.', 'Approval is still pending.'],
  resume: ['استئناف بعد الموافقة', 'Resume after approval'],
  resumed: ['أُرسل طلب الاستئناف', 'Resume submitted'],
  blocked: ['حجبت البوابة النتيجة. راجع السجل قبل تكرار الطلب.', 'Response blocked. Check the audit before repeating.'],
  failed: ['تعذّر تنفيذ الأداة.', 'Tool execution failed.'],
  unknown: ['لم تتأكد النتيجة. راجع سجل التدقيق قبل إعادة الإرسال.', 'Outcome uncertain. Check the audit before resending.'],
  unsupported: ['لم يُرسل طلب. استخدم صيغة الأمثلة وتأكد من توفر أداة واحدة مطابقة.', 'Nothing sent. Check the example syntax and that exactly one matching tool is available.'],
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

function render() {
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
  $('prompt').value = current.draft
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
    if (turn.plan) add(article, 'code', turn.plan.name + (turn.id != null ? '  /  #' + turn.id : '')).dir = 'ltr'
    add(article, 'b', t(turn.state))
    if (turn.output != null) add(article, 'pre', turn.output).dir = 'auto'
    if (turn.state === 'proposed') {
      add(article, 'pre', JSON.stringify(turn.plan.args, null, 2)).dir = 'auto'
      add(article, 'button', t('dispatch'), () => execute(turn.input, turn.plan, undefined, turn))
    }
    if (turn.approval) {
      add(article, 'code', turn.approval).className = 'approval'
      if (!turn.used) add(article, 'button', t('resume'), () => {
        turn.used = true
        turn.state = 'resumed'
        execute(t('resume'), turn.plan, turn.approval)
      })
    }
  }
  $('scroll').scrollTop = $('scroll').scrollHeight
}

async function execute(input, plan, approval, existing) {
  if (busy) return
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
    } catch {
      turn.state = 'unknown'
    }
  }
  busy = false
  render()
  $('prompt').focus()
}

async function askModel(input) {
  const turn = {input, state: 'planning'}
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
  } catch {
    turn.state = 'modelFailed'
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
window.addEventListener('pagehide', () => gateway?.close())
window.addEventListener('pageshow', event => { if (event.persisted) location.reload() })
if (embedded) loadAgents()
else render()
