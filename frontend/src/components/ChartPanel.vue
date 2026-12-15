<script setup>
import { onMounted, onBeforeUnmount, watch, ref } from 'vue'
import Chart from 'chart.js/auto'
import { theme, lang } from '../i18n'
const props=defineProps({title:String,type:String,labels:Array,datasets:Array})
const canvas=ref(null)
let chart
function render(){
 if(!canvas.value)return
 chart?.destroy()
 const css=getComputedStyle(document.documentElement)
 const token=name=>css.getPropertyValue(name).trim()
 const color=token('--muted'),grid=token('--border'),surface=token('--surface')
 const font={family:token(lang.value==='ar'?'--font-ar':'--font-sans'),size:11}
 const circular=['doughnut','pie'].includes(props.type)
 chart=new Chart(canvas.value,{
  type:props.type||'line',
  data:{labels:props.labels,datasets:props.datasets},
  options:{
   responsive:true,maintainAspectRatio:false,animation:false,
   layout:{padding:4},
   elements:{line:{borderWidth:2,tension:0},point:{radius:2,hoverRadius:4},bar:{borderRadius:3},arc:{borderColor:surface,borderWidth:2}},
   plugins:{legend:{position:'bottom',rtl:lang.value==='ar',labels:{color,font,usePointStyle:true,boxWidth:8,padding:14}},tooltip:{rtl:lang.value==='ar',titleFont:font,bodyFont:font,backgroundColor:surface,titleColor:token('--text'),bodyColor:token('--text'),borderColor:grid,borderWidth:1,padding:10}},
   scales:circular?undefined:{x:{ticks:{color,font,maxRotation:45},grid:{display:false},border:{color:grid}},y:{beginAtZero:true,ticks:{color,font},grid:{color:grid},border:{display:false}}}
  }
 })
}
onMounted(render)
watch(()=>[props.labels,props.datasets,props.type,theme.value,lang.value],render,{deep:true,flush:'post'})
onBeforeUnmount(()=>chart?.destroy())
</script>
<template><section class="panel chart-panel"><h3>{{title}}</h3><div class="chart-area"><canvas ref="canvas" :aria-label="title" role="img"></canvas></div></section></template>
