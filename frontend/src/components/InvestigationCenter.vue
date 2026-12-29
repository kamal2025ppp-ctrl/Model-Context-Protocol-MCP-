<script setup>
import { computed, nextTick, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ScanSearch, X } from 'lucide-vue-next'
import { api, session, can } from '../api'
import { tr } from '../i18n'

defineEmits(['open'])
const route=useRoute(), box=ref(), cases=ref([]), offset=ref(0), busy=ref(false), error=ref('')
const result=ref(null), report=computed(()=>result.value?.report), focus=ref(0)
const selected=computed(()=>report.value?.evidence[focus.value])
const manage=computed(()=>session.user?.role==='SECURITY_ADMIN' && can('events.review'))
const exportable=computed(()=>session.user?.role==='AUDITOR' && can('reports.export'))
const source=ref('event_id'), identifier=ref(''), severity=ref('MEDIUM')
const finding=ref('INCONCLUSIVE'), recommendation=ref('MONITOR')
const base='/investigations'
const names=computed(()=>({
  LOW:tr('منخفض','Low'),MEDIUM:tr('متوسط','Medium'),HIGH:tr('مرتفع','High'),CRITICAL:tr('حرج','Critical'),
  CONFIRMED:tr('حادث مؤكد','Confirmed'),FALSE_POSITIVE:tr('إنذار كاذب','False positive'),INCONCLUSIVE:tr('أدلة غير كافية','Inconclusive'),
  REVIEW_POLICY:tr('مراجعة السياسة','Review policy'),REVIEW_AGENT:tr('مراجعة الوكيل','Review agent'),
  MONITOR:tr('متابعة النشاط','Monitor'),NO_ACTION:tr('لا إجراء إضافي','No further action'),
  VALID:tr('سليم محليًا','Locally valid'),INVALID:tr('خلل في السلامة','Invalid'),
  UNKNOWN:tr('غير معروف','Unknown'),ALLOW:tr('سماح','Allow'),DENY:tr('رفض','Deny'),
  REQUIRE_APPROVAL:tr('يتطلب موافقة','Approval required'),NOT_SENT:tr('لم يُرسل','Not sent'),
  SUCCEEDED:tr('نجح التنفيذ','Succeeded'),FAILED:tr('فشل التنفيذ','Failed'),BLOCKED:tr('حُجب الرد','Blocked'),
  RELEASED:tr('تم تسليم الرد','Released'),DASHBOARD:tr('لوحة التحكم','Dashboard'),
  TOOL_CALL:tr('قرار البوابة','Gateway decision'),TOOL_DISPATCH:tr('إرسال للتنفيذ','Dispatch'),
  TOOL_EXECUTION:tr('نتيجة التنفيذ','Execution outcome'),RISK_SCORED:tr('تقييم المخاطر','Risk assessment'),
  APPROVAL_CONSUMED:tr('استخدام الموافقة','Approval used'),APPROVAL_APPROVED:tr('اعتماد الطلب','Approved'),
  APPROVAL_REJECTED:tr('رفض الطلب','Rejected'),CASE_VIEW:tr('فتح التقرير','Viewed'),
  CASE_CAPTURE:tr('حفظ دليل','Evidence captured'),CASE_OPEN:tr('فتح القضية','Opened'),
  CASE_CLOSE:tr('إغلاق القضية','Closed'),CASE_JSON:tr('طلب JSON','JSON requested'),CASE_PDF:tr('طلب PDF','PDF requested')
}))
const label=k=>names.value[k]||k||'—'
const timeline=computed(()=>{
  const entries=new Map()
  for(const e of report.value?.evidence||[]){
    for(const a of e.data.timeline)entries.set('a'+a.id,{...a,call:e.call_id})
    for(const a of e.data.events)entries.set('e'+a.id,{...a,call:e.call_id,event_code:a.event_type,outcome:a.severity})
  }
  return [...entries.values()].sort((a,b)=>a.created_at.localeCompare(b.created_at)||a.id-b.id)
})
async function run(fn){
  if(busy.value)return
  busy.value=true
  error.value=''
  try{await fn()}catch(e){
    error.value=e.status===404?tr('لم يُعثر على المصدر.','Source not found.'):tr('تعذّر إتمام العملية. حدّث القضية وتحقق من المعرّف والصلاحيات.','Unable to complete. Refresh and check ID and permissions.')
  }finally{busy.value=false}
}
async function listing(n=0){
  result.value=null
  cases.value=await api(base,{query:{offset:n}})
  offset.value=n
}
function open(){
  identifier.value=''
  if(['calls','events'].includes(route.meta.key) && route.params.id){
    source.value=route.meta.key==='calls'?'call_id':'event_id'
    identifier.value=String(route.params.id)
  }
  box.value.showModal()
  run(()=>listing())
}
async function show(id,mode='view'){
  result.value=await api(base+'/'+id+'/report',{method:'POST',query:{mode}})
  focus.value=0
  if(mode==='json'){
    const url=URL.createObjectURL(new Blob([JSON.stringify(result.value,null,2)],{type:'application/json'}))
    const link=document.createElement('a')
    link.href=url
    link.download='sentinel-case-'+id+'.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  if(mode==='pdf'){
    await nextTick()
    window.print()
  }
}
async function capture(){
  const body={[source.value]:source.value==='event_id'?Number(identifier.value):identifier.value,severity:severity.value}
  const {id}=await api(report.value?base+'/'+report.value.case.id+'/capture':base,{method:'POST',body})
  identifier.value=''
  await show(id)
}
async function closeCase(){
  const id=report.value.case.id
  if(!window.confirm(tr('إغلاق القضية يرفع الحماية من الحذف الدوري عن السجلات الأصلية. ستبقى اللقطات محفوظة.','Closing releases the retention hold on original records. Snapshots remain.')))return
  await api(base+'/'+id+'/close',{method:'POST',body:{finding:finding.value,recommendation:recommendation.value,last_evidence:report.value.evidence.at(-1).id}})
  await show(id)
}
</script>
<template>
 <button class="launch" :aria-label="tr('التحقيقات الرقمية','Investigations')" @click="open();$emit('open')"><ScanSearch :size="18"/><span>{{tr('التحقيقات الرقمية','Investigations')}}</span></button>
 <Teleport to="body">
 <dialog class="casebook" ref="box" aria-labelledby="case-title" @close="result=null;cases=[]">
  <div class="line"><h2 id="case-title">{{tr('التحقيقات الرقمية','Digital investigations')}}</h2><button :aria-label="tr('إغلاق','Close')" @click="box.close()"><X :size="18"/></button></div>
  <p v-if="error" role="alert">{{error}}</p>
  <fieldset :disabled="busy">
   <form class="line" v-if="manage && !report?.case.closed" @submit.prevent="run(capture)">
    <select v-model="source" @change="identifier=''" :aria-label="tr('المصدر','Source')"><option value="event_id">{{tr('رقم التنبيه','Event ID')}}</option><option value="call_id">{{tr('معرّف الاستدعاء','Call ID')}}</option></select>
    <input v-model.trim="identifier" required dir="ltr" maxlength="36" :placeholder="tr('معرّف المصدر','Source ID')">
    <select v-if="!report" v-model="severity" :aria-label="tr('الخطورة','Severity')"><option v-for="s in ['LOW','MEDIUM','HIGH','CRITICAL']" :key="s" :value="s">{{label(s)}}</option></select>
    <button>{{report?tr('إضافة لقطة','Capture snapshot'):tr('فتح قضية','Open case')}}</button>
   </form>
   <template v-if="!report">
    <p v-if="!cases.length && !busy">{{tr('لا توجد قضايا في هذه الصفحة.','No cases on this page.')}}</p>
    <div v-for="c in cases" :key="c.id" class="line card">
     <strong>#{{c.id}} · {{label(c.severity)}}</strong><span>{{c.closed?tr('مغلقة','Closed'):tr('مفتوحة','Open')}}</span>
     <span>{{tr('المحقق','Investigator')}} #{{c.investigator}}</span><bdi>{{c.opened}}</bdi>
     <button v-if="session.user.role!=='SYSTEM_ADMIN'" @click="run(()=>show(c.id))">{{tr('التفاصيل','Details')}}</button>
    </div>
    <div class="line"><button :disabled="!offset" @click="run(()=>listing(offset-25))">{{tr('السابق','Previous')}}</button><button :disabled="cases.length<25" @click="run(()=>listing(offset+25))">{{tr('التالي','Next')}}</button></div>
   </template>
   <template v-else>
    <div class="line actions">
     <button @click="run(()=>listing(offset))">{{tr('القضايا','Cases')}}</button>
     <button @click="run(()=>show(report.case.id))">{{tr('إعادة التحقق','Verify again')}}</button>
     <template v-if="exportable"><button @click="run(()=>show(report.case.id,'json'))">JSON</button><button @click="run(()=>show(report.case.id,'pdf'))">{{tr('طباعة / حفظ PDF','Print / Save PDF')}}</button></template>
    </div>
    <h3>MCP Sentinel · {{tr('قضية','Case')}} #{{report.case.id}} · {{label(report.case.severity)}}</h3>
    <p>{{tr('المحقق','Investigator')}} #{{report.case.investigator}} · {{report.case.opened}} · {{report.case.closed||tr('مفتوحة','Open')}}</p>
    <p v-if="report.case.closed">{{label(report.case.finding)}} · {{label(report.case.recommendation)}}</p>
    <div class="card" :class="{warn:report.audit!=='VALID'||!report.snapshots_match||!report.case_matches}">
     {{tr('سجل التدقيق','Audit log')}} · {{label(report.audit)}} — {{tr('بصمات الأدلة','Evidence fingerprints')}} · {{report.snapshots_match?tr('متطابقة','Matched'):tr('غير متطابقة','Mismatch')}}
     <p v-if="!report.case_matches" role="alert">{{tr('بيانات القضية لا تطابق سجل التدقيق.','Case metadata does not match the audit log.')}}</p>
     <p>{{tr('التحقق محلي ويشمل اللقطات المحفوظة فقط. أضف لقطة جديدة لتوثيق أي تطورات.','Local verification of saved snapshots. Capture again to document later changes.')}}</p>
    </div>
    <h3>{{tr('التسلسل الزمني','Timeline')}} · UTC</h3>
    <ol><li v-for="(a,i) in timeline" :key="i">
      <bdi>{{a.created_at}}</bdi> · {{label(a.event_code)}} · {{label(a.outcome)}} <span v-if="a.user_id">#{{a.user_id}}</span>
      <button v-if="a.call" @click="focus=report.evidence.findLastIndex(e=>e.call_id===a.call)">{{tr('العلاقات','Relationships')}} #{{a.call.slice(0,8)}}</button>
      <small v-if="a.details?.approval_id">{{a.details.approval_id}}</small>
    </li></ol>
    <h3>{{tr('الأدلة وخريطة العلاقات','Evidence and relationships')}}</h3>
    <div class="line"><button v-for="(e,i) in report.evidence" :key="e.id" :aria-pressed="selected?.id===e.id" @click="focus=i">#{{e.id}}</button></div>
    <section v-for="(e,i) in report.evidence" :key="e.id" :class="{inactive:i!==focus}">
     <p>#{{e.id}} · {{e.captured}} · <bdi>{{e.call_id||e.event_id}}</bdi></p>
     <template v-for="c in [e.data.call]" :key="e.id">
      <template v-if="c">
       <div class="map">
        <div>{{label(c.channel)}} {{c.actor?'#'+c.actor:''}}</div>
        <div>{{tr('الوكيل','Agent')}} #{{c.agent_id}}</div>
        <div>{{c.tool||'—'}} · {{tr('الخادم','Server')}} {{c.server??'—'}}</div>
        <div>{{tr('السياسة','Policy')}} {{c.policy_id??'—'}} · v{{c.policy_version??'—'}}</div>
        <div>{{label(c.decision)}} · {{c.reason_code}} · {{c.score??'—'}}/100</div>
        <div>{{label(c.execution_status)}} · {{label(c.response_status)}}</div>
       </div>
       <p>{{tr('العملية','Action')}} · {{label(c.action)}} · {{tr('المالك وقت الطلب','Owner at admission')}} {{c.owner_at_admission??'—'}}</p>
       <p v-if="c.approval_id">{{tr('الموافقة','Approval')}} {{c.approval_id}} · {{c.approval_status}} · {{tr('المراجع','Reviewer')}} {{c.reviewer_id??'—'}}</p>
       <small>{{tr('بصمة السياسة','Policy digest')}} · {{c.policy_hash||'—'}}</small>
       <small>{{tr('تعريف الأداة','Definition')}} v{{c.definition_version??'—'}} · {{c.definition_hash||'—'}}</small>
      </template>
     </template>
     <p v-for="a in e.data.events" :key="a.id">#{{a.id}} · {{a.event_type}} · {{a.review_status}}</p>
     <small>SHA-256 · {{e.digest}}</small>
    </section>
    <h3>{{tr('سجل حيازة الأدلة','Custody history')}}</h3>
    <p v-for="a in report.custody" :key="a.id">{{a.created_at}} · #{{a.user_id}} · {{label(a.event_code)}}</p>
    <small>{{report.generated}} · SHA-256 · {{result.sha256}}</small>
    <form v-if="manage && !report.case.closed && session.user.id===report.case.investigator" class="line" @submit.prevent="run(closeCase)">
     <select v-model="finding"><option v-for="s in ['CONFIRMED','FALSE_POSITIVE','INCONCLUSIVE']" :key="s" :value="s">{{label(s)}}</option></select>
     <select v-model="recommendation"><option v-for="s in ['REVIEW_POLICY','REVIEW_AGENT','MONITOR','NO_ACTION']" :key="s" :value="s">{{label(s)}}</option></select>
     <button>{{tr('إغلاق القضية','Close case')}}</button>
    </form>
   </template>
  </fieldset>
 </dialog>
 </Teleport>
</template>
<style scoped>
.launch,.line,.map{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.launch{margin:5px 12px;color:var(--accent)}
.collapsed .launch span,.inactive{display:none}
dialog{width:min(960px,95vw);max-height:90dvh;overflow:auto;margin:auto;padding:20px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:12px;overflow-wrap:anywhere}
dialog::backdrop{background:#05090caa}
fieldset{border:none;min-width:0;padding:0}
.line{justify-content:space-between;margin:12px 0}
button,input,select,.card,.map div{border:1px solid var(--border);border-radius:6px;padding:9px;background:var(--surface2);color:inherit;max-width:100%}
button{cursor:pointer}
button[aria-pressed=true]{outline:2px solid var(--accent)}
.map{gap:18px}
.map div{position:relative;flex:1;min-width:105px;text-align:center}
.map div+div:before{content:'';position:absolute;inset-inline-start:-19px;top:50%;width:18px;border-top:2px solid var(--accent)}
li{border-inline-start:2px solid var(--accent);padding:8px 12px}
small{display:block;color:var(--muted);margin:8px 0}
.warn,[role=alert]{color:var(--bad)}
@media print{
 :global(body:has(dialog.casebook[open]) > #app){display:none!important}
 dialog[open]{display:block;position:static;max-height:none;width:100%;overflow:visible;background:white;color:black;border:none}
 dialog::backdrop{background:transparent}
 button,form,.actions{display:none!important}
 .inactive{display:block}
 section,li{break-inside:avoid}
 .card,.map div,small{background:white;color:black}
}
</style>
