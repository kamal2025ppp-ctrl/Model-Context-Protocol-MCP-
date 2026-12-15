<script setup>
import { onMounted, onBeforeUnmount, watch, ref, computed, nextTick } from 'vue'
import Chart from 'chart.js/auto'
import { theme,lang,tr } from '../i18n'
const props=defineProps({title:String,type:String,labels:Array,datasets:Array})
const canvas=ref(null);let chart
const hasData=computed(()=>props.datasets?.some(d=>d.data?.some(v=>typeof v==='number'&&v!==0)))
const isRing=computed(()=>['doughnut','pie'].includes(props.type))
function render(){
 chart?.destroy();chart=null
 if(!canvas.value||!hasData.value)return
 const css=getComputedStyle(document.documentElement)
 const color=css.getPropertyValue('--muted').trim(),grid=css.getPropertyValue('--line').trim()
 const font={family:css.getPropertyValue('--font').trim(),size:11}
 const datasets=props.datasets.map(d=>({...d,borderWidth:props.type==='line'?1.6:isRing.value?0:1,pointRadius:props.type==='line'?1.8:undefined,pointHoverRadius:4,fill:props.type==='line'&&props.datasets.length===1?{target:'origin',above:typeof d.borderColor==='string'&&/^#[0-9a-f]{6}$/i.test(d.borderColor)?d.borderColor+'20':'transparent'}:false,tension:.18}))
 chart=new Chart(canvas.value,{type:props.type||'line',data:{labels:props.labels,datasets},options:{responsive:true,maintainAspectRatio:false,animation:false,cutout:isRing.value?'73%':undefined,layout:{padding:4},interaction:{mode:isRing.value?'nearest':'index',intersect:false},plugins:{legend:{position:isRing.value?'bottom':'top',align:'start',rtl:lang.value==='ar',labels:{color,font,usePointStyle:true,pointStyle:'circle',boxWidth:7,boxHeight:7,padding:12}},tooltip:{rtl:lang.value==='ar',titleFont:font,bodyFont:font}},scales:isRing.value?undefined:{x:{ticks:{color,font,maxTicksLimit:7,maxRotation:0},grid:{display:false},border:{color:grid}},y:{beginAtZero:true,ticks:{color,font,maxTicksLimit:5,precision:0},grid:{color:grid},border:{display:false}}}}})
}
onMounted(render)
watch(()=>[props.labels,props.datasets,props.type,theme.value,lang.value],async()=>{await nextTick();render()},{deep:true})
onBeforeUnmount(()=>chart?.destroy())
</script>
<template>
<section class="panel chart-panel">
 <h3>{{title}}</h3>
 <div v-if="hasData" class="chart-area"><canvas ref="canvas" :aria-label="title" role="img"></canvas></div>
 <div v-else class="chart-empty">{{tr('لا يوجد نشاط مسجل في هذه الفترة','No recorded activity in this period')}}</div>
</section>
</template>
