<script setup>
import { label,format,tr } from '../i18n'
defineProps({value:{type:Object,default:()=>({})}})
</script><template><div class="detail-grid"><div v-for="(v,k) in value" :key="k" class="detail-item" :class="{wide:typeof v==='object'&&v!==null || String(v??'').length>100}"><span class="muted">{{label(k)}}</span><pre v-if="typeof v==='object'&&v!==null" dir="ltr">{{JSON.stringify(v,null,2)}}</pre><span v-else class="detail-value">{{format(v,k)}}</span></div><p v-if="!Object.keys(value).length" class="muted">{{tr('لا توجد تفاصيل','No details')}}</p></div></template>
