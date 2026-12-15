<script setup>
import { onMounted, onBeforeUnmount, watch, ref } from 'vue'
import Chart from 'chart.js/auto'
import { theme } from '../i18n'
const props=defineProps({title:String,type:String,labels:Array,datasets:Array})
const canvas=ref(null);let chart
function render(){if(!canvas.value)return;chart?.destroy();const color=theme.value==='dark'?'#94a3b8':'#52677e';chart=new Chart(canvas.value,{type:props.type||'line',data:{labels:props.labels,datasets:props.datasets},options:{responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{labels:{color}}},scales:['doughnut','pie'].includes(props.type)?undefined:{x:{ticks:{color},grid:{color:theme.value==='dark'?'#263449':'#d6e0eb'}},y:{beginAtZero:true,ticks:{color},grid:{color:theme.value==='dark'?'#263449':'#d6e0eb'}}}}})}
onMounted(render);watch(()=>[props.labels,props.datasets,props.type,theme.value],render,{deep:true});onBeforeUnmount(()=>chart?.destroy())
</script><template><section class="panel chart-panel"><h3>{{title}}</h3><div class="chart-area"><canvas ref="canvas" :aria-label="title" role="img"></canvas></div></section></template>
