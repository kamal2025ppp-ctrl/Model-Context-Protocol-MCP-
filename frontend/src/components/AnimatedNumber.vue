<script setup>
import { ref,watch,onBeforeUnmount } from 'vue'
import { format } from '../i18n'
const props=defineProps({value:{default:null},duration:{type:Number,default:650}})
const displayed=ref(null)
let frame=0,initialized=false
watch(()=>props.value,value=>{
 cancelAnimationFrame(frame)
 if(typeof value!=='number'||!Number.isFinite(value)){displayed.value=value;return}
 const reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches
 const start=initialized&&typeof displayed.value==='number'?displayed.value:0
 initialized=true
 if(reduce||start===value){displayed.value=value;return}
 const began=performance.now(),duration=Math.max(1,props.duration)
 displayed.value=start
 const tick=now=>{
  const progress=Math.min(1,(now-began)/duration),eased=1-Math.pow(1-progress,3)
  const next=start+(value-start)*eased
  displayed.value=progress===1?value:Number.isInteger(value)?Math.round(next):Math.round(next*100)/100
  if(progress<1)frame=requestAnimationFrame(tick)
 }
 frame=requestAnimationFrame(tick)
},{immediate:true})
onBeforeUnmount(()=>cancelAnimationFrame(frame))
</script>
<template><span class="animated-number" :data-value="value" :aria-label="format(value)"><span aria-hidden="true">{{format(displayed)}}</span></span></template>
