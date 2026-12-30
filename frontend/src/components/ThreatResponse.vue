<script setup>
import { computed, ref } from 'vue'
import { ShieldAlert, RefreshCw, X } from 'lucide-vue-next'
import { api, can } from '../api'
import { tr } from '../i18n'

const emit = defineEmits(['open'])
const dialog = ref(), data = ref(), draft = ref(), offset = ref(0)
const busy = ref(false), error = ref(''), notice = ref(''), selection = ref(null)
const title = computed(() => tr('الاستجابة للتهديدات', 'Threat response'))
const fields = computed(() => [
  ['threshold', tr('عدد الطلبات المرفوضة', 'Denied requests'), 2, 50],
  ['window_seconds', tr('خلال مدة بالثواني', 'Window in seconds'), 10, 3600],
  ['hold_minutes', tr('مدة العزل بالدقائق', 'Hold in minutes'), 0, 1440],
  ['review_score', tr('درجة طلب الموافقة من ١٠٠', 'Review score out of 100'), 1, 100]
])
const date = stamp => new Date(stamp).toLocaleString(document.documentElement.lang)
const eventLabel = state => ({
  OPEN: tr('بانتظار المراجعة','Open'), ACKNOWLEDGED: tr('قيد التحقيق','Acknowledged'),
  CLOSED: tr('أغلقه مسؤول الأمن','Closed by security')
})[state] || tr('مؤرشف','Archived')
let generation = 0
async function refresh(start=0, change=null) {
  if (busy.value) return
  const id = ++generation
  busy.value = true
  error.value = notice.value = ''
  selection.value = null
  try {
    if (change) {
      await change()
      if (id !== generation) return
      notice.value = tr('سُجّل التغيير في سجل التدقيق.', 'Change recorded in the audit log.')
    }
    const result = await api('/threat-response', {query:{offset:start}})
    if (id !== generation) return
    data.value = result
    draft.value = {...result.rules}
    offset.value = start
  } catch (e) {
    if (id !== generation) return
    error.value = e.status === 409
      ? tr('تغيرت الحالة أو لم تكتمل المراجعة. حدّث اللوحة قبل المتابعة.', 'State changed or review incomplete. Refresh before continuing.')
      : tr('تعذر تأكيد الحالة. حدّث اللوحة وتحقق من الصلاحيات.', 'Could not confirm state. Refresh and check permissions.')
  } finally {
    if (id === generation) busy.value = false
  }
}
function open() {
  dialog.value.showModal()
  emit('open')
  refresh()
}
function clear() {
  generation++
  data.value = draft.value = selection.value = null
  busy.value = false
}
function save() {
  refresh(0, () => api('/threat-response', {method:'PUT', body:draft.value}))
}
function release(row) {
  refresh(0, () => api('/threat-response/' + row.call_id + '/release', {method:'POST'}))
}
</script>

<template>
  <button class="response-launch" :title="title" :aria-label="title" aria-haspopup="dialog" @click="open">
    <ShieldAlert :size="19"/><span>{{ title }}</span>
  </button>
  <Teleport to="body">
    <dialog ref="dialog" aria-labelledby="response-title" @close="clear">
      <div class="row">
        <h2 id="response-title">{{ title }}</h2>
        <button :disabled="busy" :aria-label="tr('تحديث','Refresh')" @click="refresh(offset)"><RefreshCw :size="17"/></button>
        <button :aria-label="tr('إغلاق','Close')" @click="dialog.close()"><X :size="18"/></button>
      </div>
      <p role="alert" v-if="error">{{ error }}</p>
      <p role="status" v-if="busy">{{ tr('جارٍ التحقق…','Checking…') }}</p>
      <p role="status" v-else-if="notice">{{ notice }}</p>
      <template v-if="data">
        <div class="mode" :class="{on:data.enabled}" data-testid="response-mode">
          <strong>{{ data.enabled ? tr('العزل التلقائي مفعّل','Automatic containment on') : tr('العزل التلقائي متوقف','Automatic containment off') }}</strong>
          <span>{{ tr('إصدار القاعدة','Rule version') }} {{ data.rules.version }}</span>
        </div>
        <p v-if="data.direct_review" class="on">{{ tr('كل عملية مسموحة من عميل MCP مباشر تتطلب موافقة بشرية مستقلة.','Every permitted direct MCP tool request needs independent human review.') }}</p>
        <p v-else>{{ tr('تحدد السياسة ودرجة المخاطر متطلبات المراجعة للعميل المباشر.','Policy and risk rules govern review for direct clients.') }}</p>
        <p v-if="!data.enabled">{{ tr('تُحفظ القاعدة للتشغيل القادم مع تفعيل الحماية. يبقى العزل السابق ساريًا.','Rules are saved for the next protected launch. Existing holds remain in effect.') }}</p>
        <p>{{ tr('يُحتسب رفض السياسة أو طلب أداة غير متاحة لكل وكيل على حدة. بلوغ درجة الخطر يضيف مراجعة بشرية إلى العملية المسموحة فقط.', 'Policy denials and unavailable tools count per agent. Reaching the risk threshold adds human review to otherwise permitted requests.') }}</p>
        <form @submit.prevent="save">
          <div class="fields">
            <label v-for="[key,label,min,max] in fields" :key="key">
              {{ label }}
              <input type="number" v-model.number="draft[key]" :name="key" :min="min" :max="max"
                     required :disabled="busy || !can('policy.activate')"/>
            </label>
          </div>
          <p>{{ tr('صفر يعني عزلًا حتى الرفع اليدوي. المدة الموجبة تسمح بانتهاء العزل تلقائيًا. لا تعود الرموز والموافقات السابقة.', 'Zero holds until manual release. Positive durations expire automatically. Old credentials and approvals stay revoked.') }}</p>
          <button v-if="can('policy.activate')" type="submit" :disabled="busy">{{ tr('حفظ القاعدة','Save rule') }}</button>
        </form>
        <h3>{{ tr('آخر حالة عزل لكل وكيل','Latest hold per agent') }}</h3>
        <p>{{ tr('لرفع العزل يدويًا، يراجع مسؤول الأمن التنبيه ويغلقه، ثم يرفع مدير النظام العزل من هنا.', 'For manual release, security must review and close the alert first. The system administrator can then release the hold here.') }}</p>
        <p class="empty" v-if="!data.items.length">{{ tr('لا توجد حالات عزل في هذه الصفحة.','No holds on this page.') }}</p>
        <article v-for="item in data.items" :key="item.call_id">
          <div class="row">
            <strong>{{ tr('الوكيل','Agent') }} #{{ item.agent_id }}</strong>
            <b :class="{held:item.held}">{{ item.held ? tr('معزول','Held') : item.released_at ? tr('رُفع العزل','Released') : tr('انتهت المدة','Expired') }}</b>
            <time>{{ date(item.started_at) }}</time>
          </div>
          <p>{{ item.reason === 'POLICY_DENY' ? tr('رفض السياسة','Policy denial') : tr('أداة غير متاحة','Unavailable tool') }} · {{ tr('التنبيه','Alert') }} #{{ item.event_id ?? '—' }} · {{ eventLabel(item.review_status) }}</p>
          <p v-if="item.held && item.until_at">{{ tr('ينتهي في','Expires') }} {{ date(item.until_at) }}</p>
          <p v-if="item.released_at">{{ tr('رُفع في','Released') }} {{ date(item.released_at) }}</p>
          <p>{{ tr('معرّف الاستدعاء','Call ID') }} <bdi>{{ item.call_id }}</bdi></p>
          <template v-if="item.held && can('agents.manage') && item.review_status==='CLOSED'">
            <button v-if="selection!==item.call_id" :disabled="busy" @click="selection=item.call_id">{{ tr('رفع العزل','Release hold') }}</button>
            <div v-else class="row">
              <span>{{ tr('هل تحققت من معالجة السبب؟','Have you verified the remediation?') }}</span>
              <button :disabled="busy" @click="release(item)">{{ tr('تأكيد رفع العزل','Confirm release') }}</button>
              <button @click="selection=null">{{ tr('إلغاء','Cancel') }}</button>
            </div>
          </template>
        </article>
        <div class="row" v-if="offset || data.more">
          <button :disabled="busy || !offset" @click="refresh(offset-20)">{{ tr('السابق','Previous') }}</button>
          <button :disabled="busy || !data.more" @click="refresh(offset+20)">{{ tr('التالي','Next') }}</button>
        </div>
      </template>
    </dialog>
  </Teleport>
</template>

<style scoped>
.response-launch{flex:none;justify-content:flex-start;gap:12px;margin:6px 12px;padding:10px;color:var(--accent);background:transparent}
:global(.collapsed) .response-launch span{display:none}
dialog{width:min(780px,94vw);max-height:88dvh;overflow:auto;overflow-wrap:anywhere;margin:auto;padding:clamp(15px,3vw,28px);background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:12px}
dialog::backdrop{background:#05090eb0}
.row,.mode{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
h2{font-size:19px;margin:0;flex:1}
.mode{justify-content:space-between;background:var(--surface2);margin-top:20px;padding:12px;border-inline-start:3px solid currentColor;color:var(--warn)}
.on,b,[role=status]{color:var(--good)}
.held,[role=alert]{color:var(--bad)}
p,label,time{font-size:13px;line-height:1.7;color:var(--muted)}
time{margin-inline-start:auto}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,145px),1fr));gap:12px}
input{display:block;width:100%;margin-top:5px;padding:10px;border:1px solid var(--border);background:var(--bg);color:var(--text);border-radius:6px}
form,article,.empty{border-top:1px solid var(--border);padding:16px 0}
article p{margin:6px 0}
</style>
