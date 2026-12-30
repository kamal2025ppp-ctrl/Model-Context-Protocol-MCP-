<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { Bell, X } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { tr } from '../i18n'

const router = useRouter()
const box = ref(), count = ref(0), list = ref([]), total = ref(0)
const unread = ref(false), offset = ref(0), failed = ref(false), saving = ref(false)
const labels = computed(()=>({
  SERVER_CONNECT:tr('اتصال بالخادم','Server connection'),
  SERVER_DISCONNECT:tr('قطع اتصال الخادم','Server disconnection'),
  SERVER_TEST:tr('فحص اتصال الخادم','Server health check'),
  AUDIT_INTEGRITY_FAILED:tr('خلل في سلامة سجل التدقيق','Audit integrity failure'),
  SECURITY_CONTROL_FAILURE:tr('تعطل إجراء أمني','Security control failure'),
  UNAUTHORIZED_TOOL_CALL:tr('استدعاء غير مصرح به','Unauthorized tool call'),
  INVALID_ARGUMENTS:tr('مدخلات أداة غير صالحة','Invalid tool arguments'),
  SECURITY_EVENT:tr('تنبيه أمني','Security alert'),
  AUTO_AGENT_CONTAINED:tr('عزل تلقائي لوكيل','Agent automatically contained'),
  RISK_HIGH:tr('استدعاء مرتفع المخاطر','High-risk call'),
  RISK_CRITICAL:tr('استدعاء حرج','Critical-risk call'),
  REQUEST_PENDING:tr('طلب ينتظر مراجعتك','Request awaiting review'),
  REQUEST_RESULT:tr('حالة طلبك','Your request status'),
  APPROVED:tr('تمت الموافقة','Approved'),REJECTED:tr('مرفوض','Rejected'),
  INVALIDATED:tr('أُلغي','Invalidated'),EXPIRED:tr('منتهي الصلاحية','Expired'),
  CONSUMED:tr('استُخدمت الموافقة','Approval used'),PENDING:tr('معلّق','Pending'),
  FAILED:tr('فشل','Failed'),SUCCESS:tr('نجح','Succeeded'),
  OPEN:tr('مفتوح','Open'),CLOSED:tr('مغلق','Closed'),ACKNOWLEDGED:tr('تم الاطلاع','Acknowledged'),
  HIGH:tr('عالية','High'),MEDIUM:tr('متوسطة','Medium'),LOW:tr('منخفضة','Low')
}))
let timer, seq=0, active=true
async function refresh(){
  if(!active || document.hidden || saving.value)return
  const id=++seq, full=box.value?.open
  try{
    const data=await api('/notifications',{query:full?{offset:offset.value,unread:unread.value}:{count_only:true}})
    if(!active || seq!==id)return
    failed.value=false
    count.value=data.unread
    if(full){
      total.value=unread.value?data.unread:data.total
      if(offset.value && offset.value>=total.value){offset.value=0;return refresh()}
      list.value=data.items
    }
  }catch{
    if(id===seq){failed.value=true;list.value=[];count.value=0;total.value=0}
  }
}
function page(n){
  offset.value=n
  list.value=[]
  refresh()
}
function open(){
  box.value.showModal()
  page(0)
}
async function mark(item,read,follow=false){
  if(saving.value)return
  saving.value=true
  seq++
  try{
    await api('/notifications/receipt',{method:'POST',body:{token:item.token,read}})
    if(active && follow && box.value.open && ['events','servers','approvals'].includes(item.page)){
      box.value.close()
      await router.push('/'+item.page+'/'+encodeURIComponent(item.ref))
    }
  }catch{
    failed.value=true
    list.value=[]
    return
  }finally{saving.value=false}
  refresh()
}
onMounted(()=>{
  refresh()
  timer=setInterval(refresh,15000)
  document.addEventListener('visibilitychange',refresh)
})
onBeforeUnmount(()=>{
  active=false
  clearInterval(timer)
  document.removeEventListener('visibilitychange',refresh)
})
</script>
<template>
  <button class="icon-button bell" :aria-label="tr('مركز الإشعارات','Notification center')+' '+count" @click="open">
    <Bell :size="18"/><b v-if="count || failed">{{failed?'!':count>99?'99+':count}}</b>
  </button>
  <Teleport to="body">
    <dialog ref="box" aria-labelledby="inbox-heading" @close="list=[];seq++">
      <div class="row">
        <h2 id="inbox-heading">{{tr('مركز الإشعارات','Notification center')}}</h2>
        <button @click="box.close()" :aria-label="tr('إغلاق','Close')"><X :size="18"/></button>
      </div>
      <p>{{tr('آخر ٣٠ يومًا · غير مقروء','Last 30 days · Unread')}} {{count}}</p>
      <div class="row">
        <label><input type="checkbox" :disabled="saving" v-model="unread" @change="page(0)"> {{tr('غير المقروء فقط','Unread only')}}</label>
        <button :disabled="saving" @click="refresh">{{tr('تحديث','Refresh')}}</button>
      </div>
      <p v-if="failed" role="alert">{{tr('تعذر تحديث الإشعارات. أعد المحاولة.','Unable to update notifications. Try again.')}}</p>
      <p v-else-if="!list.length">{{tr('لا توجد إشعارات للعرض','No notifications to display')}}</p>
      <article v-for="item in list" :key="item.token" :class="{fresh:!item.read_at}">
        <div class="row">
          <strong>{{labels[item.kind]}} · {{labels[item.state]}}</strong>
          <small :class="item.priority">{{tr('الأولوية','Priority')}} {{labels[item.priority]}}</small>
        </div>
        <p><time>{{new Date(item.stamp).toLocaleString()}}</time> · <bdi>#{{item.ref}}</bdi></p>
        <div class="row">
          <button v-if="item.page!=='receipt'" :disabled="saving" @click="mark(item,true,true)">{{tr('عرض التفاصيل','View details')}}</button>
          <button :disabled="saving" @click="mark(item,!item.read_at)">{{item.read_at?tr('تحديد كغير مقروء','Mark unread'):tr('تحديد كمقروء','Mark read')}}</button>
        </div>
      </article>
      <div class="row" v-if="total>20">
        <button :disabled="saving || !offset" @click="page(offset-20)">{{tr('السابق','Previous')}}</button>
        <bdi>{{offset+1}}–{{offset+list.length}} / {{total}}</bdi>
        <button :disabled="saving || offset+20>=total" @click="page(offset+20)">{{tr('التالي','Next')}}</button>
      </div>
    </dialog>
  </Teleport>
</template>
<style scoped>
.bell{position:relative}
.bell b{position:absolute;top:-5px;inset-inline-end:-5px;min-width:17px;padding:1px 4px;border-radius:10px;background:var(--accent);color:var(--bg);font:700 11px/15px Arial}
dialog{margin:auto;width:min(570px,94vw);max-height:85dvh;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:12px;padding:18px;overflow:auto;overflow-wrap:anywhere}
dialog::backdrop{background:#06090baa}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between}
h2{margin:0;font-size:19px}
article{padding:13px;margin-block:10px;border:1px solid var(--border);border-radius:6px}
.fresh{background:var(--surface2);border-inline-start:4px solid var(--accent)}
dialog button{padding:6px 10px;background:var(--surface3);color:var(--text);border:1px solid var(--border);border-radius:5px;cursor:pointer}
dialog button:disabled{opacity:.5}
small,p{color:var(--muted);font-size:13px}
.HIGH,[role=alert]{color:var(--bad)}
.MEDIUM{color:var(--warn)}
</style>
