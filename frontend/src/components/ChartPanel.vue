<script setup>
import { onMounted, onBeforeUnmount, watch, ref, computed, nextTick } from 'vue'
import Chart from 'chart.js/auto'
import AnimatedNumber from './AnimatedNumber.vue'
import { theme,lang,tr } from '../i18n'
const props=defineProps({title:String,type:String,labels:Array,datasets:Array,area:Boolean,summary:String})
const canvas=ref(null);let chart,played=false
const hasData=computed(()=>props.datasets?.some(d=>d.data?.some(v=>typeof v==='number'&&v!==0)))
const isRing=computed(()=>['doughnut','pie'].includes(props.type))
const ringValues=computed(()=>props.datasets?.[0]?.data||[])
const ringTotal=computed(()=>ringValues.value.reduce((sum,value)=>sum+(typeof value==='number'&&Number.isFinite(value)?value:0),0))
const number=value=>new Intl.NumberFormat(lang.value==='ar'?'ar':'en').format(value)
const ringColors=computed(()=>props.datasets?.[0]?.backgroundColor||[])
function render(){
 chart?.destroy();chart=null
 if(!canvas.value||!hasData.value)return
 const css=getComputedStyle(document.documentElement)
 const color=css.getPropertyValue('--muted').trim(),grid=css.getPropertyValue('--line').trim()
 const font={family:css.getPropertyValue('--font').trim(),size:12}
 const animate=!played&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches
 played=true
 const datasets=props.datasets.map(d=>({...d,borderWidth:props.type==='line'?1.6:isRing.value?0:1,pointRadius:props.type==='line'?1.8:undefined,pointHoverRadius:4,fill:props.type==='line'&&(props.datasets.length===1||props.area&&d.borderColor==='#73b98b')?{target:'origin',above:typeof d.borderColor==='string'&&/^#[0-9a-f]{6}$/i.test(d.borderColor)?d.borderColor+'20':'transparent'}:false,tension:.18}))
 chart=new Chart(canvas.value,{type:props.type||'line',data:{labels:props.labels,datasets},options:{responsive:true,maintainAspectRatio:false,animation:animate?{duration:800,easing:'easeOutQuart'}:false,cutout:isRing.value?'73%':undefined,layout:{padding:4},interaction:{mode:isRing.value?'nearest':'index',intersect:false},plugins:{legend:{display:!props.summary,position:isRing.value?'bottom':'top',align:'start',rtl:lang.value==='ar',labels:{color,font,usePointStyle:true,pointStyle:'circle',boxWidth:7,boxHeight:7,padding:12}},tooltip:{rtl:lang.value==='ar',titleFont:font,bodyFont:font}},scales:isRing.value?undefined:{x:{ticks:{color,font,maxTicksLimit:7,maxRotation:0},grid:{display:false},border:{color:grid}},y:{beginAtZero:true,ticks:{color,font,maxTicksLimit:5,precision:0},grid:{color:grid},border:{display:false}}}}})
}
onMounted(render)
watch(()=>[props.labels,props.datasets,props.type,props.area,props.summary,theme.value,lang.value],async()=>{await nextTick();render()},{deep:true})
onBeforeUnmount(()=>chart?.destroy())
</script>
<template>
<section class="panel chart-panel">
 <h3>{{title}}</h3>
 <div v-if="hasData" :class="summary?'ring-summary-layout':'chart-body'">
  <div class="chart-area"><canvas ref="canvas" :aria-label="title" role="img"></canvas><div v-if="summary" class="ring-center"><strong><AnimatedNumber :value="ringTotal"/></strong><small>{{summary}}</small></div></div>
  <div v-if="summary" class="ring-legend"><div v-for="(name,i) in labels" :key="i" class="ring-legend-row"><span class="ring-dot" :style="{backgroundColor:ringColors[i]}"></span><span>{{name}}</span><strong>{{number(ringValues[i]||0)}}</strong><small>{{ringTotal?((ringValues[i]||0)/ringTotal*100).toFixed(1):'0.0'}}%</small></div></div>
 </div>
 <div v-else class="chart-empty">{{tr('لا يوجد نشاط مسجل في هذه الفترة','No recorded activity in this period')}}</div>
</section>
</template>
