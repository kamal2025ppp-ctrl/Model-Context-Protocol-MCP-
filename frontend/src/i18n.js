import { ref, watchEffect } from 'vue'
export const lang = ref(localStorage.getItem('sentinel-language') === 'en' ? 'en' : 'ar')
export const theme = ref(localStorage.getItem('sentinel-theme') === 'light' ? 'light' : 'dark')
export const tr = (ar, en) => lang.value === 'ar' ? ar : en
watchEffect(() => {
  document.documentElement.lang = lang.value
  document.documentElement.dir = lang.value === 'ar' ? 'rtl' : 'ltr'
  document.documentElement.dataset.theme = theme.value
  localStorage.setItem('sentinel-language', lang.value)
  localStorage.setItem('sentinel-theme', theme.value)
})
const labels = {
  id:['المعرف','ID'], name:['الاسم','Name'], username:['اسم المستخدم','Username'], display_name:['الاسم المعروض','Display name'],
  role:['الدور','Role'], is_active:['نشط','Active'], owner_id:['المالك','Owner ID'], owner_active:['المالك نشط','Owner active'],
  credential_valid:['اعتماد صالح','Valid credential'], expires_at:['الانتهاء','Expires at'], created_at:['تاريخ الإنشاء','Created at'],
  server_id:['الخادم','Server ID'], profile_key:['ملف التشغيل','Profile key'], protocol_version:['البروتوكول','Protocol'],
  profile_available:['الملف متاح','Profile available'], connection_state:['الاتصال','Connection'], is_enabled:['مفعّل','Enabled'], last_seen_at:['آخر ظهور','Last seen'],
  public_name:['الاسم العام','Public name'], status:['الحالة','Status'], version_no:['الإصدار','Version'], definition_hash:['بصمة التعريف','Definition hash'],
  policy_hash:['بصمة السياسة','Policy hash'], review_status:['المراجعة','Review status'], integrity_valid:['السلامة','Integrity'],
  discovered_at:['الاكتشاف','Discovered at'], reviewed_at:['وقت المراجعة','Reviewed at'], reviewer_id:['المراجع','Reviewer ID'],
  tool_name:['الأداة','Tool'], agent_id:['العميل','Agent ID'], agent_name:['اسم العميل','Agent name'], action:['العملية','Action'],
  decision:['القرار','Decision'], execution_status:['التنفيذ','Execution'], response_status:['النتيجة','Response'], reason_code:['السبب','Reason'],
  processing_ms:['المدة ms','Processing ms'], event_type:['نوع الحدث','Event type'], severity:['الخطورة','Severity'],
  call_id:['الاستدعاء','Call ID'], definition_id:['التعريف','Definition ID'], policy_id:['السياسة','Policy ID'],
  author_id:['المنشئ','Author'], activated_at:['التفعيل','Activated at'], user_id:['المستخدم','User ID'], event_code:['العملية','Event code'],
  object_ref:['المرجع','Object reference'], outcome:['النتيجة','Outcome'], code:['الرمز','Code'], description:['الوصف','Description'],
  active:['نشط','Active'], revoked_at:['الإلغاء','Revoked at'], size_bytes:['الحجم بالبايت','Size (bytes)'],
  calls:['الاستدعاءات','Calls'], allowed:['المسموحة','Allowed'], denied:['المرفوضة','Denied'], requires_approval:['تتطلب موافقة','Require approval'],
  succeeded:['نجحت','Succeeded'], blocked:['محجوبة','Blocked'], resource:['المورد','Resource'], effect:['التأثير','Effect'],
  note:['الملاحظة','Review note'], password:['كلمة المرور','Password'], expected:['القرار المتوقع','Expected decision'],
  current_password:['كلمة المرور الحالية','Current password'], new_password:['كلمة المرور الجديدة','New password'],
  resource_argument:['حقل المورد','Resource argument'], acknowledge_indicators:['اطلعت على مؤشرات الاشتباه','Acknowledge indicators'],
  reason:['السبب','Reason'], other_id:['الإصدار الآخر','Other definition ID'], search:['بحث','Search'], start:['بداية الفترة','From'], end:['نهاية الفترة','To'],
  active_tools:['الأدوات النشطة','Active tools'], pending_approvals:['الموافقات المعلقة','Pending approvals'], open_events:['التنبيهات المفتوحة','Open events'],
  valid_agent_credentials:['الاعتمادات الصالحة','Valid credentials'], users:['المستخدمون','Users'], agents:['العملاء','Agents'], servers:['الخوادم','Servers'], tools:['الأدوات','Tools']
}
export const label = key => labels[key] ? tr(...labels[key]) : key.replaceAll('_',' ')
const stateLabels = {
 ALLOW:'مسموح', DENY:'مرفوض', REQUIRE_APPROVAL:'يتطلب موافقة', PENDING:'معلق', ACTIVE:'نشط', DISABLED:'معطل', SUSPENDED:'معلق أمنيًا',
 APPROVED:'معتمد', REJECTED:'مرفوض', SUPERSEDED:'مستبدل', DRAFT:'مسودة', RETIRED:'مؤرشف', EXPIRED:'منتهي', CONSUMED:'مستخدم', INVALIDATED:'مبطل',
 OPEN:'مفتوح', ACKNOWLEDGED:'تمت المراجعة', CLOSED:'مغلق', HIGH:'مرتفع', MEDIUM:'متوسط', LOW:'منخفض',
 CONNECTED:'متصل', CONNECTING:'جار الاتصال', DISCONNECTED:'غير متصل', SUCCEEDED:'ناجح', FAILED:'فشل', UNKNOWN:'غير مؤكد',
 NOT_SENT:'لم يُرسل', DISPATCHED:'معتمد للإرسال', NOT_RECEIVED:'لم تصل', RELEASED:'مفرج عنها', BLOCKED:'محجوبة', ERROR:'خطأ'
}
export function format(v, key='') {
  if (v === undefined || v === null || v === '') return '—'
  if (typeof v === 'boolean') return v ? tr('نعم','Yes') : tr('لا','No')
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : v.toFixed(2)
  if (typeof v === 'object') return JSON.stringify(v)
  if (key.endsWith('_at') && !isNaN(Date.parse(v))) return new Date(v).toLocaleString(lang.value === 'ar' ? 'ar' : 'en-GB')
  return lang.value === 'ar' && stateLabels[v] ? stateLabels[v] : String(v)
}
export function tone(v) {
  if (['ALLOW','ACTIVE','APPROVED','SUCCEEDED','CONNECTED','RELEASED','CLOSED','SUCCESS',true].includes(v)) return 'good'
  if (['DENY','REJECTED','FAILED','BLOCKED','ERROR','HIGH','DISABLED',false].includes(v)) return 'bad'
  if (['PENDING','REQUIRE_APPROVAL','OPEN','MEDIUM','UNKNOWN','CONNECTING','SUSPENDED'].includes(v)) return 'warn'
  return 'neutral'
}
