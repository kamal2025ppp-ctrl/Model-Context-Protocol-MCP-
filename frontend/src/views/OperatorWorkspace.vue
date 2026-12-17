<script setup>
import { ref,onMounted,onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { Server,Plug,Unplug,Clock3,Ban,RefreshCw,Activity } from 'lucide-vue-next'
import { api,session } from '../api'
import { tr,format,errorText,utcTime } from '../i18n'
import DataTable from '../components/DataTable.vue'
import AnimatedNumber from '../components/AnimatedNumber.vue'
const router=useRouter(),summary=ref(null),servers=ref(null),loading=ref(false),error=ref('')
let timer,controller,active=true
const states=[{key:'CONNECTED',tone:'approved',icon:Plug},{key:'CONNECTING',tone:'pending',icon:Clock3},{key:'DISCONNECTED',tone:'rejected',icon:Unplug},{key:'DISABLED',tone:'expired',icon:Ban}]
async function load(){
 if(!active||loading.value)return
 loading.value=true;error.value='';controller=new AbortController()
 try{
  const [s,p]=await Promise.all([api('/servers/overview',{signal:controller.signal}),api('/servers',{query:{limit:10},signal:controller.signal})])
  if(active){summary.value=s;servers.value=p}
 }catch(e){if(active&&e.name!=='AbortError')error.value=errorText(e)}
 finally{if(active)loading.value=false}
}
onMounted(()=>{load();timer=setInterval(()=>{if(!document.hidden)load()},15000)})
onBeforeUnmount(()=>{active=false;clearInterval(timer);controller?.abort()})
</script>
<template>
 <div class="page-header"><div><div class="eyebrow">MCP SENTINEL / {{tr('مساحة التشغيل','Operations workspace')}}</div><h1>{{tr('لوحة التشغيل','Operations overview')}}</h1><p>{{tr('مرحبًا، ','Welcome, ')}}{{session.user.display_name}} · {{tr('متابعة اتصالات الخوادم المسجلة','Monitor registered server connections')}}</p></div><div class="toolbar"><button data-action="info" :disabled="loading" @click="load"><RefreshCw :size="16"/>{{tr('تحديث','Refresh')}}</button></div></div>
 <div v-if="error" class="alert bad" role="alert">{{error}}</div>
 <section class="panel reviewer-intro"><div><h2>{{tr('مركز العمليات التشغيلية','Server operations center')}}</h2><p>{{tr('يمكنك الاتصال بالخوادم المفعلة وفصلها وفحص الاتصال. تسجيل الخوادم وتعديلها والسياسات الأمنية ليست ضمن صلاحياتك.','Connect, disconnect and test enabled registered servers. Server registration, configuration and security policies are outside this role.')}}</p></div><RouterLink class="reviewer-link" to="/servers"><Server :size="18"/>{{tr('عرض الخوادم','View servers')}}</RouterLink></section>
 <div v-if="loading&&!summary" class="panel empty" aria-live="polite">{{tr('جار تحميل البيانات من السيرفر…','Loading server data…')}}</div>
 <template v-if="summary">
  <section class="panel reviewer-personal"><div><Activity :size="22"/><span>{{tr('إجمالي الخوادم المسجلة','Total registered servers')}}</span><strong><AnimatedNumber :value="summary.total"/></strong></div><span class="muted">{{tr('وقت الرصد (UTC)','Observed at (UTC)')}} · <span dir="auto">{{utcTime(summary.as_of)}}</span></span></section>
  <section class="reviewer-stats operator-stats"><div v-for="state in states" :key="state.key" class="approval-filter reviewer-metric" :class="state.tone"><span class="approval-filter-label"><component :is="state.icon" :size="18"/>{{format(state.key)}}</span><strong><AnimatedNumber :value="summary.states[state.key]"/></strong><small>{{tr('حالة الاتصال','Connection state')}}</small></div></section>
 </template>
 <section v-if="servers" class="panel operator-servers"><div class="panel-title"><h3>{{tr('خوادم MCP','MCP servers')}}</h3><RouterLink to="/servers">{{tr('عرض الكل','View all')}}</RouterLink></div><p class="muted">{{tr('تحديث تلقائي كل 15 ثانية أثناء عرض الصفحة. حالة الاتصال ليست اختبار جاهزية شاملًا.','Refreshes every 15 seconds while visible. Connection state is not an end-to-end readiness test.')}}</p><DataTable :rows="servers.items" :columns="['name','connection_state','profile_available','last_seen_at']" clickable @open="row=>router.push('/servers/'+row.id)"/></section>
</template>
