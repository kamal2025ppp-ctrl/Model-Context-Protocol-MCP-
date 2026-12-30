<script setup>
import { ref, computed, reactive } from 'vue'
import { Gauge, X } from 'lucide-vue-next'
import { api, session, can } from '../api'
import { tr } from '../i18n'

defineEmits(['open'])
const modal = ref(), data = ref(null), config = ref(null), busy = ref(false)
const error = ref(''), saved = ref(0), offset = ref(0)
const filters = reactive({days:30,agent:'',server:'',tool:'',band:''})
const levels = computed(()=>[tr('منخفض','Low'),tr('متوسط','Medium'),tr('مرتفع','High'),tr('حرج','Critical')])
const factors = computed(()=>[
  tr('حساسية الأداة','Tool sensitivity'),tr('نوع العملية','Action'),
  tr('حساسية المورد','Resource sensitivity'),tr('سجل الرفض السابق','Prior denials'),
  tr('الرفض خلال ٥ دقائق','Denials in 5 min'),tr('سلامة التعريف والمدخلات','Definition and input integrity'),
  tr('تكرار الطلبات','Frequency'),tr('قرب انتهاء الاعتماد','Credential expiry')
])
const editable = computed(()=>session.user?.role==='SECURITY_ADMIN' && can('policy.activate'))
const total = computed(()=>filters.band==='' ? data.value.counts.reduce((a,b)=>a+b,0) : data.value.counts[filters.band])
const sum = computed(()=>config.value?.weights.reduce((a,b)=>a+Number(b),0))
const split = value=>value.trim().split(/[,،\s]+/).filter(Boolean)
async function load(start=0, init=false){
  if(busy.value)return
  busy.value=true
  error.value=''
  data.value=null
  offset.value=start
  try{
    data.value=await api('/risk',{query:{...filters,offset:start}})
    if(init && editable.value){
      const p=await api('/risk/settings')
      config.value={...p,tools:p.tools.join(', '),add:'',remove:''}
    }
  }catch{
    error.value=tr('تعذر تحميل البيانات. تحقق من صلاحياتك والمرشحات.','Unable to load. Check permissions and filters.')
  }finally{busy.value=false}
}
function open(){
  saved.value=0
  config.value=null
  modal.value.showModal()
  load(0,true)
}
async function save(){
  if(busy.value)return
  busy.value=true
  saved.value=0
  error.value=''
  const {version,weights,limits,tools,add,remove}=config.value
  try{
    const body={version,weights,limits,tools:split(tools).map(Number),add:split(add),remove:split(remove)}
    const result=await api('/risk/settings',{method:'PUT',body})
    saved.value=result.version
    config.value=null
    busy.value=false
    await load(0,true)
  }catch(e){
    error.value=e.status===409 ? tr('تغيّرت الإعدادات. أعد فتح اللوحة.','Settings changed. Reopen this panel.') :
      tr('تعذر الحفظ. تحقق من الأرقام والمعرّفات والصلاحيات.','Save failed. Check values, IDs and permissions.')
  }finally{busy.value=false}
}
function select(i){
  filters.band=filters.band===i?'':i
  load()
}
</script>
<template>
  <button class="risk-launch" :title="tr('تقييم المخاطر','Risk assessment')" @click="open();$emit('open')">
    <Gauge :size="19"/><span>{{tr('تقييم المخاطر','Risk assessment')}}</span>
  </button>
  <Teleport to="body">
    <dialog ref="modal" aria-labelledby="risk-title" @close="config=null;data=null">
      <div class="bar">
        <h2 id="risk-title">{{tr('مخاطر استدعاءات الأدوات','Tool call risk')}}</h2>
        <button :aria-label="tr('إغلاق','Close')" @click="modal.close()"><X :size="18"/></button>
      </div>
      <p>{{tr('الدرجة من ١٠٠. عند تفعيل الاستجابة الآلية قد تتطلب العملية المسموحة مراجعة إضافية. لا تمنح الدرجة أي صلاحيات.','Score out of 100. Automated response can add a review to an allowed operation. Scores never grant access.')}}</p>
      <p v-if="session.user.role==='OPERATOR'">{{tr('تظهر استدعاءات وكلائك فقط.','Only your agents’ calls appear here.')}}</p>
      <p v-if="session.user.role==='APPROVER'">{{tr('تظهر الطلبات المعلّقة التي يمكنك مراجعتها فقط.','Only pending requests eligible for your review appear here.')}}</p>
      <p v-if="error" role="alert">{{error}}</p>
      <p v-if="saved" role="status">{{tr('حُفظ الإصدار','Saved version')}} {{saved}}</p>
      <p v-if="busy" role="status">{{tr('جارٍ التحميل…','Loading…')}}</p>
      <form class="filters" @submit.prevent="load()">
        <label>{{tr('آخر أيام','Last days')}}<input v-model.number="filters.days" type="number" min="1" max="365" required></label>
        <label>{{tr('رقم الوكيل','Agent ID')}}<input v-model="filters.agent" type="number" min="1"></label>
        <label>{{tr('رقم الخادم','Server ID')}}<input v-model="filters.server" type="number" min="1"></label>
        <label>{{tr('اسم الأداة','Tool name')}}<input v-model.trim="filters.tool" dir="ltr" maxlength="160"></label>
        <button :disabled="busy">{{tr('تحديث','Refresh')}}</button>
      </form>
      <template v-if="data">
        <div class="bands">
          <button v-for="(name,i) in levels" :key="name" :aria-pressed="filters.band===i" :class="'b'+i" @click="select(i)">
            {{name}} <strong>{{data.counts[i]}}</strong>
          </button>
        </div>
        <p v-if="!data.items.length">{{tr('لا توجد استدعاءات مطابقة ضمن صلاحياتك.','No matching calls within your access.')}}</p>
        <details v-for="item in data.items" :key="item.call_id">
          <summary>
            <b :class="'b'+item.band">{{item.score}} / 100 · {{levels[item.band]}}</b>
            <bdi>{{item.tool || tr('أداة غير مسجلة','Unknown tool')}}</bdi>
            <span>{{({ALLOW:tr('سماح','Allowed'),DENY:tr('رفض','Denied'),REQUIRE_APPROVAL:tr('يتطلب موافقة','Approval required')})[item.decision]}}</span>
            <time>{{new Date(item.created_at).toLocaleString()}}</time>
          </summary>
          <p>{{tr('الوكيل','Agent')}} #{{item.agent_id}} · {{tr('الخادم','Server')}} {{item.server??'—'}} · {{tr('إصدار التقييم','Profile version')}} {{item.version}}</p>
          <p>{{tr('الاستدعاء','Call')}} <bdi>{{item.call_id}}</bdi></p>
          <p v-if="item.limits">{{tr('حدود التصنيف وقت الطلب','Thresholds at admission')}} <bdi>{{item.limits.join(' / ')}}</bdi></p>
          <p v-if="item.approval_id">{{tr('طلب الموافقة','Approval')}} <bdi>{{item.approval_id}}</bdi></p>
          <div class="grid"><div v-for="(n,i) in item.points" :key="i">{{factors[i]}} <b dir="ltr">+{{n}}<template v-if="item.weights"> / {{item.weights[i]}}</template></b></div></div>
        </details>
        <div class="bar">
          <button :disabled="!offset || busy" @click="load(offset-20)">{{tr('السابق','Previous')}}</button>
          <bdi>{{data.items.length?offset+1:0}}–{{offset+data.items.length}} / {{total}}</bdi>
          <button :disabled="offset+20>=total || busy" @click="load(offset+20)">{{tr('التالي','Next')}}</button>
        </div>
      </template>
      <details v-if="editable && config">
        <summary>{{tr('إعدادات التقييم','Scoring settings')}} · v{{config.version}}</summary>
        <form @submit.prevent="save">
          <p>{{tr('مجموع الأوزان المطلوب ١٠٠. تطبق التغييرات على الطلبات الجديدة فقط.','Weights must total 100. Changes apply only to new calls.')}} ({{sum}}/100)</p>
          <div class="grid">
            <label v-for="(name,i) in factors" :key="i">{{name}}<input type="number" min="0" max="100" required v-model.number="config.weights[i]"></label>
            <label v-for="i in 3" :key="'l'+i">{{tr('الحد الأعلى','Upper limit')}} · {{levels[i-1]}}<input type="number" min="0" max="99" required v-model.number="config.limits[i-1]"></label>
          </div>
          <p>{{tr('افصل المعرّفات بفاصلة. لا تدخل أسرارًا. عدد الموارد الحساسة','Comma-separated IDs. Never enter secrets. Sensitive resources')}} {{config.resource_count}}</p>
          <label>{{tr('أرقام الأدوات الحساسة','Sensitive tool IDs')}}<input dir="ltr" v-model="config.tools"></label>
          <label>{{tr('إضافة معرّفات موارد حساسة','Add sensitive resource IDs')}}<input dir="ltr" v-model="config.add"></label>
          <label>{{tr('إزالة معرّفات موارد','Remove resource IDs')}}<input dir="ltr" v-model="config.remove"></label>
          <button :disabled="busy || sum!==100">{{tr('حفظ إصدار جديد','Save new version')}}</button>
        </form>
      </details>
    </dialog>
  </Teleport>
</template>
<style scoped>
.risk-launch{display:flex;align-items:center;gap:12px;margin:6px 12px;padding:10px;color:var(--accent);background:transparent;border:1px solid var(--border);border-radius:6px}
.collapsed .risk-launch span{display:none}
dialog{width:min(920px,94vw);max-height:88dvh;margin:auto;padding:clamp(14px,3vw,28px);border:1px solid var(--border);border-radius:12px;background:var(--surface);color:var(--text);overflow:auto;overflow-wrap:anywhere}
dialog::backdrop{background:#05090caa}
.bar,.filters,.bands{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:14px 0}
.filters{align-items:end}
label,.bands button{flex:1;min-width:110px;display:block}
input,button{padding:9px;border-radius:5px;border:1px solid var(--border);background:var(--surface2);color:inherit;font:inherit}
input{display:block;width:100%;margin:4px 0}
button,summary{cursor:pointer}
button:disabled{opacity:.5}
button[aria-pressed=true]{outline:2px solid currentColor}
details{border-top:1px solid var(--border);padding:12px 0}
summary>*{margin-inline-end:14px}
time,p,label{font-size:13px;color:var(--muted);line-height:1.7}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;font-size:13px}
.grid b,strong{float:inline-end}
.b0{color:var(--good)}.b1{color:var(--accent)}.b2{color:var(--warn)}.b3,[role=alert]{color:var(--bad)}
</style>
