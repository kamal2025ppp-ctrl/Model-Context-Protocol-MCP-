<script setup>
import { label, format, tone, tr } from '../i18n'
defineProps({rows:{type:Array,default:()=>[]},columns:{type:Array,default:()=>[]},total:Number,offset:{type:Number,default:0},limit:{type:Number,default:25},clickable:Boolean})
defineEmits(['open','page'])
const badgeKeys=['decision','status','review_status','execution_status','response_status','severity','connection_state','is_active','is_enabled','credential_valid','integrity_valid','outcome']
</script><template>
<div class="table-wrap"><table><thead><tr><th v-for="c in columns" :key="c">{{label(c)}}</th><th v-if="clickable">{{tr('التفاصيل','Details')}}</th></tr></thead><tbody><tr v-for="(row,i) in rows" :key="row.id??i"><td v-for="c in columns" :key="c" :title="format(row[c],c)"><span v-if="badgeKeys.includes(c)&&row[c]!=null" class="status" :class="tone(row[c])">{{format(row[c],c)}}</span><span v-else :class="{mono:c==='id'||c.endsWith('_hash')||c.endsWith('_id')}">{{format(row[c],c)}}</span></td><td v-if="clickable"><button class="small" @click="$emit('open',row)">{{tr('عرض','Open')}}</button></td></tr><tr v-if="!rows.length"><td :colspan="columns.length+(clickable?1:0)" class="empty">{{tr('لا توجد نتائج','No matching records')}}</td></tr></tbody></table></div>
<div class="pagination" v-if="total!==undefined"><span>{{total}} {{tr('سجل','records')}} · {{total?offset+1:0}}–{{Math.min(offset+limit,total)}}</span><button :disabled="offset===0" @click="$emit('page',Math.max(0,offset-limit))">{{tr('السابق','Previous')}}</button><button :disabled="offset+limit>=total" @click="$emit('page',offset+limit)">{{tr('التالي','Next')}}</button></div>
</template>
