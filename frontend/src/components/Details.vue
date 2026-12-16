<script setup>
import { label,tr } from '../i18n'
import DetailValue from './DetailValue.vue'
defineProps({value:{type:Object,default:()=>({})}})
</script>
<template><div class="detail-grid"><div v-for="(v,k) in value" :key="k" class="detail-item" :class="{wide:typeof v==='object'&&v!==null || String(v??'').length>100}"><span class="detail-label">{{label(k)}}</span><DetailValue :value="v" :field-key="k"/></div><p v-if="!Object.keys(value).length" class="muted">{{tr('لا توجد تفاصيل','No details')}}</p></div></template>
