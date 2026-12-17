<script setup>
import { computed } from 'vue'
import { label,format,tr,technicalKey,identifierKey } from '../i18n'
defineOptions({name:'DetailValue'})
const props=defineProps({value:{default:null},fieldKey:{type:String,default:''},depth:{type:Number,default:0}})
const object=computed(()=>props.value!==null&&typeof props.value==='object')
const entries=computed(()=>object.value?Object.entries(props.value):[])
const technical=computed(()=>technicalKey(props.fieldKey)||object.value&&props.depth>=6)
</script>
<template>
 <details v-if="technical&&value!=null" class="technical-disclosure"><summary>{{tr('عرض البيانات التقنية','Show technical data')}}</summary><pre dir="ltr">{{typeof value==='string'?value:JSON.stringify(value,null,2)}}</pre></details>
 <template v-else-if="object">
  <span v-if="!entries.length" class="muted">—</span>
  <div v-else class="structured-value" :class="{'structured-array':Array.isArray(value)}">
   <div v-for="[k,v] in entries" :key="k" class="structured-entry">
    <span v-if="!Array.isArray(value)" class="structured-label">{{label(k)}}</span>
    <DetailValue :value="v" :field-key="Array.isArray(value)?fieldKey:k" :depth="depth+1"/>
   </div>
  </div>
 </template>
 <bdi v-else class="detail-value" :class="{'mono':identifierKey(fieldKey)}" :dir="identifierKey(fieldKey)?'ltr':'auto'">{{format(value,fieldKey)}}</bdi>
</template>
