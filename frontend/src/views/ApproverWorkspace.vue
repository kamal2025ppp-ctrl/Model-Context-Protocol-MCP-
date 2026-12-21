<script setup>
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Clock3, CheckCircle2, XCircle, RotateCcw, ShieldCheck, Bell, RefreshCw, ArrowRight, ClipboardList } from 'lucide-vue-next'
import { api, session } from '../api'
import { tr, format, errorText } from '../i18n'
import DataTable from '../components/DataTable.vue'
import AnimatedNumber from '../components/AnimatedNumber.vue'
const route=useRoute(),router=useRouter(),key=route.meta.key
const loading=ref(false),error=ref(''),stats=ref(null),pending=ref(null),history=ref(null),offset=ref(0),limit=ref(25),updated=ref('')
let controller,timer,active=true
const isHome=key==='review-home',isHistory=key==='my-decisions'
const states=[{key:'PENDING',tone:'pending',icon:Clock3},{key:'APPROVED',tone:'approved',icon:CheckCircle2},{key:'REJECTED',tone:'rejected',icon:XCircle},{key:'EXPIRED',tone:'expired',icon:Clock3},{key:'CONSUMED',tone:'consumed',icon:ShieldCheck},{key:'INVALIDATED',tone:'invalidated',icon:RotateCcw}]
const heading=computed(()=>isHome?tr('مساحة الموافقات البشرية','Approval workspace'):isHistory?tr('سجل قراراتي','My decisions'):tr('إشعارات الطلبات','Request notifications'))
async function load(){
 if(!active||loading.value)return
 loading.value=true;error.value='';controller=new AbortController()
 const get=(path,query)=>api(path,{query,signal:controller.signal})
 try{
  if(isHome){const [s,p,h]=await Promise.all([get('/approvals/stats'),get('/approvals',{status:'PENDING',limit:5}),get('/approvals/my-decisions',{limit:5})]);if(active){stats.value=s;pending.value=p;history.value=h}}
  else if(isHistory){const h=await get('/approvals/my-decisions',{offset:offset.value,limit:limit.value});if(active)history.value=h}
  else{const p=await get('/approvals',{status:'PENDING',offset:offset.value,limit:limit.value});if(active)pending.value=p}
  if(active)updated.value=new Date().toLocaleTimeString()
 }catch(e){if(active&&e.name!=='AbortError')error.value=errorText(e)}
 finally{if(active)loading.value=false}
}
function changePage(v){offset.value=v;load()}
function changeLimit(v){limit.value=v;offset.value=0;load()}
function openApproval(row){const id=isHistory?row.approval_id:row.approval_id||row.id;if(id)router.push('/approvals/'+encodeURIComponent(id))}
const historyCols=['reviewed_at','tool_name','agent_name','status']
function refreshVisible(){if(!document.hidden&&!isHistory)load()}
onMounted(()=>{load();if(!isHistory){timer=setInterval(refreshVisible,5000);document.addEventListener('visibilitychange',refreshVisible)}})
onBeforeUnmount(()=>{active=false;clearInterval(timer);document.removeEventListener('visibilitychange',refreshVisible);controller?.abort()})
</script>
<template>
 <div class="page-header"><div><div class="eyebrow">MCP SENTINEL / {{tr('مساحة الموافقات','Approval workspace')}}</div><h1>{{heading}}</h1><p>{{isHome?tr('مرحبًا، ','Welcome, ')+session.user.display_name:isHistory?tr('قرارات المراجعة المسجلة باسم حسابك فقط.','Recorded review decisions made by your account only.'):tr('طلبات الموافقة المعلقة حاليًا، تتحدث كل 5 ثوانٍ أثناء فتح الصفحة.','Currently pending approval requests, refreshed every 5 seconds while this page is visible.')}}</p><p v-if="updated">{{tr('آخر تحديث','Last updated')}} · {{updated}}</p></div><div class="toolbar"><button data-action="info" :disabled="loading" @click="load"><RefreshCw :size="16"/>{{tr('تحديث','Refresh')}}</button></div></div>
 <div v-if="error" class="alert bad" role="alert">{{error}}</div>
 <div v-if="loading&&!stats&&!pending&&!history" class="panel empty" aria-live="polite">{{tr('جار تحميل البيانات من السيرفر…','Loading server data…')}}</div>
 <template v-if="isHome&&stats">
  <section class="panel reviewer-intro"><div><h2>{{tr('مركز مراجعة الطلبات','Request review center')}}</h2><p>{{tr('راجع طلبات الأدوات قبل السماح بإعادة تنفيذها. الموافقة لا تنفذ الأداة تلقائيًا.','Review tool requests before permitting a retry. Approval does not execute the tool automatically.')}}</p></div><RouterLink class="reviewer-link" to="/approvals"><ShieldCheck :size="18"/>{{tr('فتح الموافقات','Open approvals')}}</RouterLink></section>
  <section class="reviewer-stats" :aria-label="tr('إحصائيات جميع طلبات الموافقة','All approval request statistics')"><div v-for="state in states" :key="state.key" class="approval-filter reviewer-metric" :class="state.tone"><span class="approval-filter-label"><component :is="state.icon" :size="18"/>{{format(state.key)}}</span><strong><AnimatedNumber :value="stats[state.key]"/></strong><small>{{tr('جميع الطلبات','All requests')}}</small></div></section>
  <section class="panel reviewer-personal"><div><ClipboardList :size="22"/><span>{{tr('إجمالي قراراتي المسجلة','My recorded decisions')}}</span><strong><AnimatedNumber :value="history?.total"/></strong></div><RouterLink class="reviewer-link" to="/my-decisions">{{tr('سجل قراراتي','My decisions')}}<ArrowRight :size="16" class="direction-arrow"/></RouterLink></section>
 </template>
 <section v-if="!isHistory&&pending" class="panel reviewer-queue"><div class="panel-title"><h3><Bell :size="19"/>{{tr('طلبات تنتظر المراجعة','Requests awaiting review')}}</h3><span class="approval-state pending">{{pending.total}}</span><RouterLink v-if="isHome" to="/review-notifications">{{tr('عرض الإشعارات','View notifications')}}</RouterLink></div><p class="muted">{{tr('هذه قائمة الطلبات المعلقة وليست سجل إشعارات مقروءة أو غير مقروءة.','This is the pending queue, not a read/unread notification history.')}}</p><DataTable approval-palette :rows="pending.items" :columns="['tool_name','agent_name','status','created_at','expires_at']" :total="isHome?undefined:pending.total" :offset="offset" :limit="limit" :clickable="true" @open="openApproval" @page="changePage" @limit="changeLimit"/></section>
 <section v-if="(isHome||isHistory)&&history" class="panel reviewer-history"><div class="panel-title"><h3><ClipboardList :size="19"/>{{isHome?tr('آخر قراراتي','My recent decisions'):tr('سجل قراراتي','My decision history')}}</h3><RouterLink v-if="isHome" to="/my-decisions">{{tr('عرض الكل','View all')}}</RouterLink></div><p class="muted">{{tr('تعرض هذه السجلات القرار وقت المراجعة، وليس الحالة الحالية للطلب.','These records show the decision at review time, not the current request status.')}}</p><DataTable approval-palette :rows="history.items" :columns="historyCols" :total="isHome?undefined:history.total" :offset="offset" :limit="limit" @page="changePage" @limit="changeLimit"/></section>
</template>
