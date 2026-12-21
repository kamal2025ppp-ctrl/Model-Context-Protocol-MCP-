<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { RefreshCw, Plus, ArrowLeft, Download, ShieldCheck, X, Save, Activity, ShieldAlert, UserCheck, Server, Shield, Bell, CheckCircle2, XCircle, Clock3, RotateCcw, Pencil, Eye, Trash2, Plug, Unplug, Copy, Search, LockKeyhole, FileDown, ChevronLeft, Ban } from 'lucide-vue-next'
import { api, session, can } from '../api'
import { title } from '../routes'
import { tr,label,format,lang,theme,errorText,utcTime } from '../i18n'
import DataTable from '../components/DataTable.vue'
import Details from '../components/Details.vue'
import FieldInput from '../components/FieldInput.vue'
import ChartPanel from '../components/ChartPanel.vue'
import AnimatedNumber from '../components/AnimatedNumber.vue'
import { reportNames,reportLabel,reportValue,reportColor,reportPalette,reportSections,reportScalars,reportNote,populatePrintReport } from '../reportPresentation'
import { roles,decisions,field,listConfig,tabNames,detailTabs,settingKeys,settingNames,definitionCols,callCols,eventCols,auditCols,reasonStates } from '../catalog'
const route=useRoute(),router=useRouter()
const key=route.meta.key,id=route.params.id,detail=Boolean(id),isNew=key==='policy-new'
const tabs=computed(()=>detail?(detailTabs[key]||[]).filter(t=>!(key==='servers'&&t[0]==='tools'&&!can('tools.read'))):(tabNames[key]||[]))
const tab=ref(tabs.value[0]?.[0]||'overview'),offset=ref(0),limit=ref(25)
const filters=reactive({}),data=ref(null),record=ref(null),extras=ref({}),loading=ref(false),error=ref(''),toast=ref(''),modal=ref(null),saving=ref(false),modalError=ref(''),ruleDraft=ref([]),settingsDraft=reactive({}),auto=ref(key==='approvals'),period=ref(7),lastUpdate=ref(''),clock=ref(Date.now())
let controller, timer, tick, debounce, sequence=0, returnFocus
const dialogRef=ref(null)
const auditCheck=ref(null),auditChecking=ref(false)
async function checkAudit(){
 auditChecking.value=true;auditCheck.value=null
 try{auditCheck.value=await api('/audit/integrity',{method:'POST'})}
 catch{auditCheck.value={status:'UNAVAILABLE'}}
 finally{auditChecking.value=false}
}
const loadingText=computed(()=>tr('جار تحميل البيانات من السيرفر…','Loading server data…'))
const reportSummary=computed(()=>key==='reports'&&!['tools','agents'].includes(tab.value))
const pageTitle=computed(()=>key==='dashboard'?tr('لوحة العمليات الأمنية','Security operations dashboard'):key==='definition'?tr('تفاصيل التعريف','Definition details'):isNew?tr('إنشاء سياسة','New policy'):title(key))
const columns=computed(()=>{
 if(detail){
  if(tab.value==='sessions')return listConfig.account.cols
  if(tab.value==='activity')return callCols.filter(x=>!['agent_id','action','processing_ms'].includes(x))
  if(tab.value==='tools')return listConfig.tools.cols
  if(tab.value==='versions')return key==='tools'?definitionCols:listConfig.policies.cols
  if(key==='policies'&&tab.value==='rules')return ['agent_id','tool_name','definition_hash','action','resource','effect']
 }
 if(key==='users'&&tab.value==='roles')return ['id','code','name']
 if(key==='users'&&tab.value==='permissions')return ['id','code','description']
 if(key==='discovery'&&tab.value==='history')return ['id','user_id','object_ref','outcome','details','created_at']
 if(key==='settings'&&tab.value==='backups')return ['id','size_bytes']
 return listConfig[key]?.cols||[]
})
const filterFields=computed(()=>detail||key==='dashboard'||key==='settings'||key==='account'||key==='users'&&tab.value!=='users'||key==='discovery'&&['history','discover'].includes(tab.value)?[]:listConfig[key]?.filters||[])
const paginated=computed(()=>Array.isArray(data.value?.items))
const clickable=computed(()=>detail?['sessions','activity','tools','versions'].includes(tab.value):['users','agents','servers','tools','discovery','calls','events','decisions','policies','approvals','audit','reports','account'].includes(key)&&!(key==='users'&&tab.value==='permissions')&&!(key==='discovery'&&tab.value==='history')&&!(key==='account'&&tab.value==='profile')&&!reportSummary.value)
const related=computed(()=>{
 const r=record.value;if(!r)return []
 return [
  ['calls',r.call_id,'calls.read',tr('الاستدعاء المرتبط','Related call')],
  ['definition',r.definition_id,'tools.read',tr('التعريف المرتبط','Related definition')],
  ['policies',r.policy_id,'policy.read',tr('السياسة المرتبطة','Related policy')],
  ['agents',r.agent_id,'agents.manage',tr('العميل المرتبط','Related agent')],
  ['servers',r.server_id,'servers.read',tr('الخادم المرتبط','Related server')]
 ].filter(([k,v,p])=>v&&(can(p)||k==='servers'&&can('servers.manage'))).map(([k,v,p,label])=>({label,to:k==='definition'?'/discovery/definition/'+v:'/'+k+'/'+v}))
})
const settingsItems=computed(()=>extras.value.settings?.items?.filter(x=>(settingKeys[tab.value]||[]).includes(x.key))||[])
const decisionCards=[{state:'ALLOW',tab:'allowed',icon:ShieldCheck},{state:'DENY',tab:'denied',icon:ShieldAlert},{state:'REQUIRE_APPROVAL',tab:'pending',icon:UserCheck},{state:'PENDING',tab:null,icon:Clock3}]
const decisionClass=state=>'decision-'+String(state).toLowerCase().replaceAll('_','-')
const decisionTotal=computed(()=>decisionCards.reduce((sum,item)=>sum+Number(extras.value.stats?.[item.state]||0),0))
function decisionShare(state){return decisionTotal.value?(Number(extras.value.stats?.[state]||0)/decisionTotal.value*100).toFixed(1):'0.0'}
const decisionChart=computed(()=>[{label:tr('العدد','Count'),data:decisionCards.map(item=>Number(extras.value.stats?.[item.state]||0)),backgroundColor:theme.value==='light'?['#166534','#be123c','#a16207','#64748b']:['#4ade80','#fb7185','#fbbf24','#94a3b8'],borderWidth:0}])
const eventGroups=[{key:'severity',states:['HIGH','MEDIUM','LOW']},{key:'review_status',states:['OPEN','ACKNOWLEDGED','CLOSED']}]
const eventIcon=state=>({HIGH:ShieldAlert,MEDIUM:Bell,LOW:Shield,OPEN:Clock3,ACKNOWLEDGED:UserCheck,CLOSED:CheckCircle2}[state]||Shield)
const eventClass=state=>'event-'+String(state||'unknown').toLowerCase()
const approvalStatesUI=['PENDING','APPROVED','REJECTED','EXPIRED','CONSUMED','INVALIDATED']
const approvalTone=status=>({PENDING:'pending',APPROVED:'approved',REJECTED:'rejected',EXPIRED:'expired',CONSUMED:'consumed',INVALIDATED:'invalidated'}[status]||'expired')
const effectiveApprovalStatus=computed(()=>['PENDING','APPROVED'].includes(record.value?.status)&&countdown.value===0?'EXPIRED':record.value?.status)
const approvalClock=computed(()=>countdown.value===null?'—':String(Math.floor(countdown.value/60)).padStart(2,'0')+':'+String(countdown.value%60).padStart(2,'0'))
const approvalProgress=computed(()=>{const duration=(Date.parse(record.value?.expires_at)-Date.parse(record.value?.created_at))/1000;return duration>0?Math.min(100,Math.max(0,(countdown.value||0)/duration*100)):0})
const countdown=computed(()=>{if(key!=='approvals'||!record.value?.expires_at)return null;return Math.max(0,Math.ceil((Date.parse(record.value.expires_at)-clock.value)/1000))})
function windowQuery(){if(period.value==='custom'){if(!filters.start||!filters.end)throw new Error(tr('حدد بداية ونهاية الفترة','Select both period boundaries'));return {start:new Date(filters.start).toISOString(),end:new Date(filters.end).toISOString()}}const end=new Date(),start=new Date(end.getTime()-period.value*86400000);return {start:start.toISOString(),end:end.toISOString()}}
function query(){const q={offset:offset.value,limit:limit.value};for(const f of filterFields.value){const v=filters[f.key];if(v!==undefined&&v!=='')q[f.key]=f.type==='datetime-local'?new Date(v).toISOString():v}return q}
function switchTab(t){if(saving.value||tab.value===t)return;clearTimeout(debounce);tab.value=t;offset.value=0;limit.value=detail&&key==='tools'&&t==='versions'?10:25;data.value=null;load()}
function changePage(o){offset.value=o;load()}
function changeLimit(n){limit.value=n;offset.value=0;load()}
function resetFilters(){for(const k of Object.keys(filters))delete filters[k];offset.value=0;load()}
watch(filters,()=>{clearTimeout(debounce);if(key==='dashboard'&&period.value==='custom'&&(!filters.start||!filters.end))return;debounce=setTimeout(()=>{offset.value=0;load()},350)})
async function load(){
 const current=++sequence;controller?.abort();controller=new AbortController();const signal=controller.signal
 loading.value=true;error.value='';const get=(path,q)=>api(path,{query:q,signal})
 try{
  let d=null,r=record.value,e={}
  const q=query()
  if(isNew){if(!ruleDraft.value.length)ruleDraft.value=[blankRule()]}
  else if(key==='dashboard'){
   const w=windowQuery()
   const [overview,charts,activity,status]=await Promise.all([get('/dashboard/overview',w),get('/dashboard/charts',w),get('/dashboard/activity'),get('/dashboard/system-status')])
   d=overview;e={charts,activity,status}
   const optional=async(allowed,path,query)=>{if(!allowed)return null;try{return await get(path,query)}catch(err){if(err.name==='AbortError'||err.status===401)throw err;return null}}
   const [servers,approvals,topTools]=await Promise.all([
    optional(can('servers.manage','servers.read'),'/servers',{offset:0,limit:5}),
    optional(can('approvals.read'),'/approvals',{offset:0,limit:5,status:'PENDING'}),
    optional(can('reports.read'),'/reports/tools',{...w,offset:0,limit:5})
   ])
   e={...e,servers,approvals,topTools}
  }else if(key==='settings'){
   e.settings=await get('/settings')
   if(tab.value==='backups')d=await get('/backups',q)
   if(tab.value==='retention')e.retention=await get('/maintenance/retention')
   if(tab.value==='health'){e.status=await get('/dashboard/system-status');e.readiness=await get('/health/readiness')}
  }else if(key==='account'){
   if(tab.value==='profile')d=await get('/auth/me')
   else d=await get('/auth/sessions',q)
  }else if(detail){
   const base=key==='definition'?'/definitions/'+id:'/'+key+'/'+id
   r=await get(base)
   if(key==='users'&&tab.value==='sessions')d=await get(base+'/sessions',q)
   else if(key==='agents'&&tab.value==='activity')d=await get(base+'/activity',q)
   else if(key==='servers'&&tab.value==='tools')d=await get('/tools',{...q,server_id:id})
   else if(key==='tools'&&tab.value==='versions')d=await get(base+'/definitions',{...q,limit:Math.min(limit.value,20)})
   else if(key==='tools'&&tab.value==='integrity')d=await get(base+'/integrity')
   else if(key==='tools'&&['metadata','schemas'].includes(tab.value)){const versions=await get(base+'/definitions',{offset:0,limit:1});const latest=versions.items[0];d=latest?(tab.value==='metadata'?{definition_hash:latest.definition_hash,review_status:latest.review_status,integrity_valid:latest.integrity_valid,indicators:latest.indicators,description:latest.definition?.description,annotations:latest.definition?.annotations,resource_binding:latest.resource_binding}:{inputSchema:latest.definition?.inputSchema,outputSchema:latest.definition?.outputSchema,resource_binding:latest.resource_binding}):{}}
   else if(key==='calls'&&tab.value!=='overview')d=await get(base+'/'+tab.value,tab.value==='timeline'?q:undefined)
   else if(key==='policies'&&tab.value==='versions')d=await get('/policies/versions',q)
   else if(key==='definition'&&tab.value==='schemas')d={inputSchema:r.definition?.inputSchema,outputSchema:r.definition?.outputSchema,resource_binding:r.resource_binding}
   else if(key==='definition'&&tab.value==='compare')d=null
   else if(key==='policies'&&tab.value==='rego')d={rego_source:r.rego_source}
   else if(key==='policies'&&tab.value==='rules')d={items:r.rules}
   else if(key==='policies'){const {rego_source,rules,...summary}=r;d=summary}
   else d=r
  }else if(key==='users'&&tab.value!=='users')d=await get('/'+tab.value)
  else if(key==='discovery'){
   if(tab.value==='discover')d=await get('/servers',q)
   else if(tab.value==='history')d=await get('/discovery/history',q)
   else d=await get('/tools',{...q,...(tab.value==='pending'?{status:'PENDING'}:tab.value==='suspended'?{status:'SUSPENDED'}:{})})
  }else if(key==='decisions'){[d,e.stats]=await Promise.all([get('/decisions/'+tab.value,q),get('/decisions/statistics',q)])}
  else if(key==='reports')d=await get('/reports/'+tab.value,q)
  else if(key==='approvals'||key==='events'){[d,e.stats]=await Promise.all([get('/'+key,q),get('/'+key+'/stats',key==='events'?{start:q.start,end:q.end}:undefined)])}
  else d=await get('/'+key,q)
  if(current!==sequence)return
  data.value=d;record.value=r;extras.value=e;lastUpdate.value=new Date().toLocaleTimeString()
  if(e.settings){for(const item of e.settings.items)settingsDraft[item.key]=item.value}
  if(d?.total>0&&offset.value>=d.total){offset.value=Math.floor((d.total-1)/limit.value)*limit.value;return load()}
 }catch(e){if(e.name!=='AbortError'&&current===sequence){error.value=errorText(e);data.value=null;record.value=null;extras.value={}}}
 finally{if(current===sequence)loading.value=false}
}
function openRow(row){
 if(key==='users'&&!detail&&tab.value==='roles'){showResult(tr('صلاحيات الدور','Role permissions'),()=>api('/roles/'+row.id+'/permissions'));return}
 if((key==='account'&&tab.value==='sessions')||(key==='users'&&detail&&tab.value==='sessions')){if(!row.active){showResult(tr('تفاصيل الجلسة','Session details'),async()=>row);return}confirmAction(tr('إلغاء الجلسة','Revoke session'),()=>api('/auth/sessions/'+row.id,{method:'DELETE'}));return}
 let target=key
 if(key==='discovery')target=tab.value==='discover'?'servers':'tools'
 if(key==='decisions'||detail&&key==='agents'&&tab.value==='activity')target='calls'
 if(key==='reports')target=tab.value
 if(detail&&key==='servers')target='tools'
 if(detail&&key==='policies'&&tab.value==='versions'){router.push('/policies/'+row.id);return}
 if(detail&&key==='tools'&&tab.value==='versions') {router.push('/discovery/definition/'+row.id);return}
 if(key==='reports'&&!can(target==='agents'?'agents.manage':'tools.read')){showResult(tr('تفاصيل التقرير','Report row'),async()=>row);return}
 router.push('/'+target+'/'+row.id)
}
function openModal(title,fields,initial,execute,options={}){
 returnFocus=document.activeElement;modalError.value='';modal.value={title,fields,values:{...initial},execute,options,result:null};nextTick(()=>{const dialog=dialogRef.value;if(dialog){const control=dialog.querySelector('input:not([disabled]),select:not([disabled]),textarea:not([disabled]),button:not([disabled])');(control||dialog).focus()}})
}
function closeModal(){if(!saving.value){const refresh=modal.value?.options.done&&(!modal.value?.options.read||modal.value?.options.refresh);modal.value=null;modalError.value='';nextTick(()=>returnFocus?.isConnected&&returnFocus.focus());if(refresh)load()}}
function dialogKeys(e){if(e.key==='Escape'){e.preventDefault();closeModal()}if(e.key==='Tab'){const list=[...dialogRef.value.querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href]')];if(!list.length)return;const first=list[0],last=list.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}}}
function confirmAction(t,execute,description=tr('سيتم تنفيذ العملية على السيرفر الحقيقي.','This operation changes live server state.'),actionTone='danger'){openModal(t,[],{},execute,{description,actionTone})}
async function showResult(t,execute,refresh=false){openModal(t,[],{},execute,{read:true,refresh});await submitModal()}
async function submitModal(){
 if(saving.value||!modal.value||modal.value.options.done)return;saving.value=true;modalError.value=''
 try{
  const m=modal.value
  if(m.values.password_confirm!==undefined&&m.values.password_confirm!==m.values.password)throw new Error(tr('كلمتا المرور غير متطابقتين','Passwords do not match'))
  if(m.values.new_password_confirm!==undefined&&m.values.new_password_confirm!==m.values.new_password)throw new Error(tr('كلمتا المرور غير متطابقتين','Passwords do not match'))
  const {password_confirm,new_password_confirm,...v}=m.values
  const result=await m.execute(v)
  if(m.options.read||m.options.keep){m.result=result;m.fields=[];m.values={};m.options.done=true}
  else {modal.value=null;toast.value=tr('تمت العملية بنجاح','Operation completed');await load()}
 }catch(e){modalError.value=errorText(e);if(e.status===409){await load();modalError.value+=tr(' — تغيرت البيانات؛ أغلق النافذة وأعد فتحها.',' — State changed; close and reopen the dialog.')}}finally{saving.value=false;await nextTick();if(modal.value){const dialog=dialogRef.value;if(dialog&&!dialog.contains(document.activeElement))dialog.focus()}}
}
const write=(path,body,method='POST')=>api(path,{method,body})
const nameField=field('name','text',undefined,{maxlength:100})
const noteField=field('note','textarea',undefined,{maxlength:500})
function addUser(){openModal(tr('إضافة مستخدم','Create user'),[field('username','text',undefined,{minlength:3,maxlength:64,pattern:'[a-z][a-z0-9_.-]{2,63}'}),field('display_name','text',undefined,{maxlength:100}),field('password','password',undefined,{minlength:12,maxlength:128}),field('password_confirm','password',undefined,{minlength:12,maxlength:128}),field('role','select',roles)],{role:'APPROVER'},v=>write('/users',v))}
async function addAgent(){try{const owners=(await api('/users',{query:{active:true,limit:100}})).items;openModal(tr('إضافة عميل','Create agent'),[nameField,field('owner_id','select',owners.map(x=>({value:x.id,label:x.display_name+' (#'+x.id+')'})),{numeric:true})],{owner_id:session.user.id},v=>write('/agents',v))}catch(e){error.value=errorText(e)}}
function addServer(){openModal(tr('تسجيل خادم','Register server'),[nameField,field('profile_key','text',undefined,{maxlength:64,pattern:'[a-z][a-z0-9_-]{0,63}'})],{},v=>write('/servers',v))}
function editRecord(){
 const r=record.value
 if(key==='users')openModal(tr('تعديل المستخدم','Edit user'),[field('username','text',undefined,{minlength:3,maxlength:64,pattern:'[a-z][a-z0-9_.-]{2,63}'}),field('display_name','text',undefined,{maxlength:100}),field('role','select',roles)],{username:r.username,display_name:r.display_name,role:r.role},v=>write('/users/'+id,v,'PATCH'))
 if(key==='agents')openModal(tr('تعديل العميل','Edit agent'),[nameField,field('owner_id','number')],{name:r.name,owner_id:r.owner_id},v=>write('/agents/'+id,v,'PATCH'))
 if(key==='servers')openModal(tr('تعديل الخادم','Edit server'),[nameField],{name:r.name},v=>write('/servers/'+id,v,'PATCH'))
}
function changeStatus(){
 const r=record.value;const flag=key==='servers'?'is_enabled':'is_active'
 const url='/'+key+'/'+id+(key==='servers'?'':'/status')
 confirmAction(r[flag]?tr('تعطيل','Disable'):tr('إعادة تفعيل','Enable'),()=>write(url,{[flag]:!r[flag]},'PATCH'),tr('تغيير الحالة قد يبطل الجلسات أو الاعتمادات والموافقات المرتبطة.','This change may revoke associated sessions, credentials or approvals.'),r[flag]?'danger':'success')
}
function issueCredential(){openModal(tr('إصدار اعتماد جديد','Issue credential'),[],{},()=>write('/agents/'+id+'/credentials'),{keep:true,description:tr('سيُبطل الاعتماد القديم. يظهر الاعتماد الجديد مرة واحدة فقط.','Revokes the previous credential. The new credential is shown only once.')})}
function serverAction(op){openModal(tr('عملية الخادم','Server operation')+' · '+format(op),[],{},()=>write('/servers/'+id+'/'+op),{keep:true,actionTone:op==='connect'?'success':op==='disconnect'?'warning':'violet'})}
function serverOpDisabled(op){const r=record.value;if(loading.value||!r)return true;if(op==='disconnect'||op==='test')return r.connection_state!=='CONNECTED';return !r.is_enabled||!r.profile_available||r.connection_state==='CONNECTED'}
function discoverServer(){const connected=(data.value?.items||[]).filter(x=>x.connection_state==='CONNECTED'&&x.is_enabled);if(!connected.length){error.value=tr('لا يوجد خادم متصل في الصفحة الحالية.','No connected server on this page.');return}openModal(tr('اكتشاف أدوات خادم','Discover server tools'),[field('server_id','select',connected.map(x=>({value:x.id,label:x.name+' (#'+x.id+')'})),{numeric:true})],{server_id:connected[0].id},v=>write('/servers/'+v.server_id+'/discover'),{keep:true})}
function toolStatus(status){confirmAction(format(status),()=>write('/tools/'+id+'/status',{status},'PATCH'),undefined,status==='SUSPENDED'?'warning':'danger')}
function reviewDefinition(approve){
 const r=record.value, schema=r.definition?.inputSchema||{}
 const names=(schema.required||[]).filter(k=>['string','integer'].includes(schema.properties?.[k]?.type))
 const fs=approve?[field('action','select',['read','write']),field('resource_argument','select',names),noteField,field('acknowledge_indicators','checkbox')]:[noteField]
 openModal(approve?tr('اعتماد التعريف','Approve definition'):tr('رفض التعريف','Reject definition'),fs,{action:'read',resource_argument:names[0]||'',acknowledge_indicators:false},v=>write('/definitions/'+id+'/'+(approve?'approve':'reject'),approve?{expected_hash:r.definition_hash,note:v.note,binding:{action:v.action,resource_argument:v.resource_argument},acknowledge_indicators:v.acknowledge_indicators}:{expected_hash:r.definition_hash,note:v.note}),{actionTone:approve?'success':'danger'})
}
async function compareDefinition(){try{const versions=await api('/tools/'+record.value.tool_id+'/definitions',{query:{limit:20}});const choices=versions.items.filter(x=>String(x.id)!==String(id));if(!choices.length){showResult(tr('مقارنة التعريفات','Compare definitions'),async()=>({message:tr('لا يوجد إصدار آخر محفوظ لهذه الأداة.','No other stored version for this tool.')}));return}openModal(tr('مقارنة التعريفات','Compare definitions'),[field('other_id','select',choices.map(x=>({value:x.id,label:'v'+x.version_no+' — #'+x.id})),{numeric:true})],{other_id:choices[0].id},async v=>{const comparison=await api('/definitions/'+id+'/compare',{query:{other_id:v.other_id}});const previous=await api('/definitions/'+v.other_id);return {...comparison,previous:previous.definition,current:record.value.definition}},{keep:true,comparison:true})}catch(e){error.value=errorText(e)}}
function eventReview(op){openModal(op==='acknowledge'?tr('مراجعة التنبيه','Review alert'):tr('إغلاق التنبيه','Resolve alert'),[field('reason','select',reasonStates)],{reason:'CONFIRMED'},v=>write('/events/'+id+'/'+op,v),{eventAction:op,description:tr('سيتم تسجيل قرار المراجعة في سجل التدقيق.','The review decision will be recorded in the audit log.')})}
function approvalReview(op){
 const title=op==='approve'?tr('تأكيد الموافقة','Confirm approval'):op==='reject'?tr('تأكيد الرفض','Confirm rejection'):tr('سحب الموافقة','Revoke approval')
 const description=op==='approve'?tr('تسمح الموافقة بإعادة تقديم الطلب نفسه وفق السياسة الحالية؛ لا يتم تنفيذ الأداة تلقائيًا.','Approval permits a matching retry under the current policy; it does not execute the tool automatically.'):op==='reject'?tr('سيُرفض هذا الطلب ويُسجل قرارك في سجل التدقيق.','This request will be rejected and your decision recorded in the audit log.'):tr('سيُسحب الاعتماد الممنوح لهذا الطلب قبل استخدامه.','The unused approval for this request will be revoked.')
 openModal(title,[noteField],{},v=>write('/approvals/'+id+'/'+op,v),{description,approvalAction:op})
}
function blankRule(){return {agent_id:'',tool_name:'',definition_hash:'',action:'read',resource:'',effect:'ALLOW'}}
const ruleFields=[field('agent_id','number'),field('tool_name','text',undefined,{maxlength:128}),field('definition_hash','text',undefined,{pattern:'[0-9a-f]{64}',maxlength:64}),field('action','select',['read','write']),field('resource','text',undefined,{maxlength:128,pattern:'[A-Za-z0-9_.:\\-]{1,128}'}),field('effect','select',['ALLOW','DENY','REQUIRE_APPROVAL'])]
function editPolicy(){ruleDraft.value=record.value.rules.map(x=>({...x}));tab.value='edit'}
async function savePolicy(){
 if(saving.value)return;
 saving.value=true;error.value=''
 try{const body={rules:ruleDraft.value};const res=await write(isNew?'/policies':'/policies/'+id,isNew?body:{...body,expected_hash:record.value.policy_hash},isNew?'POST':'PATCH');if(isNew)router.push('/policies/'+res.id);else{tab.value='overview';toast.value=tr('تم الحفظ','Saved');await load()}}catch(e){error.value=errorText(e)}finally{saving.value=false}
}
function policyOp(op){const body={expected_hash:record.value.policy_hash};if(op==='validate')showResult(tr('نتيجة التحقق','Validation result'),()=>write('/policies/'+id+'/validate',body));else confirmAction(format(op),()=>write('/policies/'+id+'/'+op,body),tr('تغيير السياسة النشطة يبطل الموافقات المفتوحة.','Changing the active policy invalidates outstanding approvals.'),op==='activate'?'success':op==='rollback'?'warning':'danger')}
function policyTest(){const first=record.value.rules[0]||blankRule();openModal(tr('اختبار قرار السياسة','Test policy decision'),[...ruleFields.filter(f=>f.key!=='effect'),field('expected','select',['ALLOW','DENY','REQUIRE_APPROVAL'])],{...first,expected:first.effect||'DENY'},v=>{const {expected,effect,...target}=v;return write('/policies/'+id+'/test',{expected_hash:record.value.policy_hash,target,expected})},{keep:true})}
function passwordChange(){openModal(tr('تغيير كلمة المرور','Change password'),[field('current_password','password'),field('new_password','password',undefined,{minlength:12,maxlength:128}),field('new_password_confirm','password',undefined,{minlength:12,maxlength:128})],{},async v=>{await write('/auth/change-password',v);session.user=null})}
async function saveSettings(){
 const values={};for(const item of extras.value.settings.items)if(item.editable&&settingsDraft[item.key]!==item.value)values[item.key]=Number(settingsDraft[item.key])
 if(!Object.keys(values).length){toast.value=tr('لا توجد تغييرات','No changes');return}
 confirmAction(tr('حفظ الإعدادات','Save settings'),()=>write('/settings',{expected_revision:extras.value.settings.revision,values},'PATCH'),undefined,'success')
}
function exportData(){const q=query();delete q.limit;delete q.offset;let exportQuery=key==='audit'?{start:q.start,end:q.end,event_code:q.event_code,call_id:q.call_id,user_id:q.user_id,agent_id:q.agent_id,outcome:q.outcome}:{start:q.start,end:q.end,kind:tab.value};openModal(tr('تصدير JSON','Export JSON'),[field('limit','number',undefined,{min:1,max:1000})],{limit:1000},v=>api(key==='audit'?'/audit/export':'/reports/export',{query:{...exportQuery,...v},file:true}))}
async function copyCredential(){try{await navigator.clipboard.writeText(modal.value.result.credential);toast.value=tr('تم النسخ','Copied')}catch{modalError.value=tr('انسخ الاعتماد يدويًا','Copy the credential manually')}}
const metricItems=computed(()=>{
 if(key==='dashboard'&&data.value){const d=data.value;return [
 [tr('إجمالي الاستدعاءات','Total calls'),d.calls.total_calls,'accent'],[tr('المسموحة','Allowed'),d.calls.decisions.ALLOW,'good'],[tr('المرفوضة','Denied'),d.calls.decisions.DENY,'bad'],
 [tr('الموافقات المعلقة','Pending approvals'),d.inventory.pending_approvals,'warn'],[tr('الأحداث الأمنية','Security events'),d.security.total_events,'warn'],[tr('النتائج المحجوبة','Blocked responses'),d.calls.responses.BLOCKED,'bad'],
 [tr('الأدوات النشطة','Active tools'),d.inventory.active_tools,'accent'],[tr('الخوادم المتصلة','Connected servers'),extras.value.status?.servers?.CONNECTED,'good'],
 [tr('متوسط زمن المعالجة ms','Mean processing ms'),d.performance.mean_ms,'accent'],[tr('P95 معالجة ms','P95 processing ms'),d.performance.p95_ms,'accent'],
 [tr('الاعتمادات الصالحة','Valid credentials'),d.inventory.valid_agent_credentials,'good'],[tr('التنبيهات المفتوحة','Open alerts'),d.inventory.open_events,'warn']]}
 const stats=extras.value.stats;if(!stats)return []
 const flat=key==='events'?{...stats.severity,...stats.review_status}:stats
 return Object.entries(flat).map(([k,v])=>[format(k),v,k==='DENY'||k==='HIGH'?'bad':k==='ALLOW'||k==='APPROVED'?'good':'accent'])
})
const colors=['#73b98b','#ce7a78','#caa461','#909b96','#719187','#b2bcb7']
function series(label,values,color){return {label,data:values,borderColor:color,backgroundColor:color,tension:.25}}
function distribution(obj){const semantic={ALLOW:'#73b98b',DENY:'#ce7a78',REQUIRE_APPROVAL:'#caa461',HIGH:'#ce7a78',MEDIUM:'#caa461',LOW:'#909b96',SUCCEEDED:'#73b98b',FAILED:'#ce7a78',UNKNOWN:'#caa461',BLOCKED:'#ce7a78',RELEASED:'#73b98b',ERROR:'#ce7a78',OPEN:'#caa461',CLOSED:'#73b98b',PENDING:'#909b96'};return [{label:tr('العدد','Count'),data:Object.values(obj||{}),backgroundColor:Object.keys(obj||{}).map((k,i)=>semantic[k]||colors[i%colors.length]),borderWidth:0}]}
const daily=computed(()=>extras.value.charts?.items||[])
const headlineMetrics=[{index:7,icon:Server},{index:0,icon:Activity},{index:3,icon:UserCheck},{index:11,icon:Bell}]
const serverRows=computed(()=>extras.value.servers?.items||[])
const approvalRows=computed(()=>extras.value.approvals?.items||[])
const topTools=computed(()=>extras.value.topTools?.items||[])
const activityEntries=computed(()=>Object.entries(extras.value.activity||{}).sort(([a],[b])=>['events','calls','audit'].indexOf(a)-['events','calls','audit'].indexOf(b)))
const reportMetrics=computed(()=>reportSummary.value?reportScalars(data.value):[])
const reportGroups=computed(()=>reportSummary.value?reportSections(data.value):[])
const pdfBusy=ref(false)
const pdfPreview=ref(null),pdfFrame=ref(null),pdfDialog=ref(null)
let pdfReturnFocus=null
function closePDF(){
 pdfPreview.value=null
 nextTick(()=>pdfReturnFocus?.isConnected&&pdfReturnFocus.focus())
}
function printPDF(){pdfFrame.value?.contentWindow?.focus();pdfFrame.value?.contentWindow?.print()}
function pdfKeys(e){
 if(e.key==='Escape'){e.preventDefault();closePDF()}
 if(e.key==='Tab'){
  const buttons=[...pdfDialog.value.querySelectorAll('button:not(:disabled),iframe')]
  if(e.shiftKey&&document.activeElement===buttons[0]){e.preventDefault();buttons.at(-1)?.focus()}
  else if(!e.shiftKey&&document.activeElement===buttons.at(-1)){e.preventDefault();buttons[0]?.focus()}
 }
}
async function exportPDF(){
 if(pdfBusy.value||loading.value||!data.value||!can('reports.export'))return
 pdfBusy.value=true;error.value=''
 const kind=tab.value,period=data.value.period,language=lang.value,demo=session.demo
 pdfReturnFocus=document.activeElement
 try{
  const payload=await api('/reports/export',{query:{kind,start:period?.start,end:period?.end,offset:0,limit:1000}})
  // Use an inert document for serialization; the frame contains no executable scripts.
  const doc=document.implementation.createHTMLDocument('')
  populatePrintReport(doc,payload,{kind,demo,language,embedded:true})
  pdfPreview.value='<!doctype html>'+doc.documentElement.outerHTML
  await nextTick();pdfDialog.value?.focus()
 }catch(e){error.value=errorText(e)}
 finally{pdfBusy.value=false}
}
function reportDistribution(values){return [{label:tr('العدد','Count'),data:Object.values(values),backgroundColor:Object.keys(values).map(k=>reportPalette[reportColor(k)]),borderWidth:0}]}
function refreshVisible(){if(auto.value&&!document.hidden&&!loading.value&&!saving.value&&!modal.value&&(key==='approvals'||(!detail&&['dashboard','events'].includes(key))))load()}
onMounted(()=>{load();timer=setInterval(refreshVisible,15000);document.addEventListener('visibilitychange',refreshVisible);tick=setInterval(()=>{clock.value=Date.now()},1000)})
onBeforeUnmount(()=>{controller?.abort();clearInterval(timer);clearInterval(tick);clearTimeout(debounce);document.removeEventListener('visibilitychange',refreshVisible)})
</script>
<template>
<div class="page-header" :class="{'dashboard-header':key==='dashboard'}"><div><div v-if="key!=='dashboard'" class="eyebrow">MCP SENTINEL / {{pageTitle}}</div><h1>{{pageTitle}} <span v-if="detail" class="muted">#{{String(id).length>12?String(id).slice(0,8):id}}</span></h1><p>{{key==='dashboard'?tr('نظرة شاملة على نشاط أدوات MCP والقرارات والتنبيهات الأمنية.','Monitor MCP tool activity, security decisions and alerts.'):tr('بيانات مباشرة من قاعدة النظام عبر API','Live records from the server API')}} <span v-if="lastUpdate">· {{lastUpdate}}</span></p></div><div class="toolbar"><button v-if="detail||isNew" @click="router.back()" data-action="neutral"><ArrowLeft :size="15"/>{{tr('رجوع','Back')}}</button><button @click="load" :disabled="loading" data-action="info"><RefreshCw :size="16"/>{{tr('تحديث','Refresh')}}</button><button v-if="!detail&&key==='users'&&tab==='users'" class="primary" @click="addUser" data-action="blue"><Plus :size="16"/>{{tr('إضافة مستخدم','New user')}}</button><button v-if="!detail&&key==='agents'" class="primary" @click="addAgent" data-action="blue"><Plus :size="16"/>{{tr('إضافة عميل','New agent')}}</button><button v-if="!detail&&key==='servers'&&can('servers.manage')" class="primary" @click="addServer" data-action="blue"><Plus :size="16"/>{{tr('تسجيل خادم','New server')}}</button><button v-if="!detail&&key==='policies'&&can('policy.create')" class="primary" @click="router.push('/policies/new')" data-action="blue"><Plus :size="16"/>{{tr('إنشاء سياسة','New policy')}}</button><button v-if="key==='reports'&&can('reports.export')" class="report-pdf-button" :disabled="pdfBusy||loading||!data" @click="exportPDF" data-action="danger"><Download :size="16"/>{{pdfBusy?tr('جار التجهيز…','Preparing…'):tr('تصدير PDF','Export PDF')}}</button><button v-if="!detail&&['audit','reports'].includes(key)&&can('reports.export')" @click="exportData" data-action="blue"><Download :size="16"/>{{tr('تصدير','Export')}}</button></div></div>
<div v-if="toast" class="toast" role="status">{{toast}} <button class="small" @click="toast=''" data-action="neutral"><X :size="13"/></button></div>
<div v-if="error" class="alert bad" role="alert">{{error}} <button @click="load" data-action="info"><RefreshCw :size="16" aria-hidden="true"/>{{tr('إعادة التحميل','Reload')}}</button></div>
<section v-if="key==='audit'&&!detail" class="panel">
 <div class="panel-title"><h3>{{tr('سلامة سجلات التدقيق','Audit integrity')}}</h3><button @click="checkAudit" :disabled="auditChecking" data-action="info"><ShieldCheck :size="16"/>{{auditChecking?tr('جار الفحص…','Checking…'):tr('فحص السلامة','Verify integrity')}}</button></div>
 <p v-if="auditCheck" role="status" :class="auditCheck.status==='INVALID'?'alert bad':'muted'" data-testid="audit-integrity-status">
 {{auditCheck.status==='VALID'?tr('السلسلة المحلية والسجلات متطابقة. نقطة التحقق الخارجية لم تُفحص.','Local chain matches records. External checkpoint not verified.'):auditCheck.status==='INVALID'?tr('اكتُشف خلل في السجلات. راجع التنبيهات الأمنية.','Integrity failure detected. Review security alerts.'):auditCheck.status==='LIMIT'?tr('تجاوز الفحص الحد المدعوم.','Inspection limit reached.'):tr('تعذر التحقق من السجلات.','Verification unavailable.')}}
 <span v-if="auditCheck.checked_at"> · {{format(auditCheck.checked_at,'created_at')}} · {{tr('عناصر السلسلة المفحوصة','Chain entries checked')}} {{auditCheck.checked_entries}}</span>
 </p>
</section>
<div v-if="tabs.length" class="tabs"><button v-for="t in tabs" :key="t[0]" :class="{active:tab===t[0]}" :aria-pressed="tab===t[0]" @click="switchTab(t[0])">{{tr(t[1],t[2])}}</button></div>
<div v-if="key==='dashboard'" class="panel toolbar dashboard-toolbar"><label>{{tr('الفترة','Period')}}<select :aria-label="tr('الفترة','Period')" v-model="period" @change="period!=='custom'&&load()"><option :value="1">{{tr('آخر 24 ساعة','24 hours')}}</option><option :value="7">{{tr('آخر 7 أيام','7 days')}}</option><option :value="30">{{tr('آخر 30 يومًا','30 days')}}</option><option :value="90">{{tr('آخر 90 يومًا','90 days')}}</option><option value="custom">{{tr("مخصصة","Custom")}}</option></select></label><template v-if="period==='custom'"><label>{{tr("من","From")}}<input type="datetime-local" v-model="filters.start"></label><label>{{tr("إلى","To")}}<input type="datetime-local" v-model="filters.end"></label></template><label class="check"><input type="checkbox" v-model="auto">{{tr('تحديث تلقائي','Auto refresh')}}</label><button @click="showResult(tr('فحص الجاهزية','Readiness'),()=>api('/health/readiness'))" data-action="violet"><ShieldCheck :size="16"/>{{tr('فحص الجاهزية','Readiness check')}}</button></div>
<div v-if="loading" class="panel empty" aria-live="polite">{{loadingText}}</div>
<section v-if="key==='approvals'&&!detail&&extras.stats" class="approval-summary" :aria-label="tr('حالات الموافقات','Approval states')">
 <button v-for="state in approvalStatesUI" :key="state" type="button" class="approval-filter" :class="approvalTone(state)" :aria-pressed="filters.status===state" @click="filters.status=filters.status===state?'':state"><span class="approval-filter-label"><component :is="state==='PENDING'?Clock3:state==='APPROVED'?CheckCircle2:state==='REJECTED'?XCircle:state==='EXPIRED'?Clock3:state==='CONSUMED'?ShieldCheck:RotateCcw" :size="16" aria-hidden="true"/>{{format(state)}}</span><strong><AnimatedNumber :value="extras.stats[state]"/></strong><small>{{tr('عرض الطلبات','View requests')}}</small></button>
</section>
<section v-if="key==='events'&&!detail&&extras.stats" class="event-summary" :aria-label="tr('مؤشرات التنبيهات الأمنية','Security alert indicators')">
 <div v-for="group in eventGroups" :key="group.key" class="event-filter-group">
  <div class="event-group-heading"><h3>{{group.key==='severity'?tr('درجات الخطورة','Severity levels'):tr('حالات المراجعة','Review states')}}</h3><button type="button" class="small" :aria-pressed="!filters[group.key]" @click="filters[group.key]=''">{{tr('الكل','All')}}</button></div>
  <div class="event-filter-grid"><button v-for="state in group.states" :key="state" type="button" class="event-filter" :class="eventClass(state)" :aria-pressed="filters[group.key]===state" @click="filters[group.key]=filters[group.key]===state?'':state"><span><component :is="eventIcon(state)" :size="17" aria-hidden="true"/>{{format(state)}}</span><strong><AnimatedNumber :value="extras.stats[group.key]?.[state]"/></strong><small>{{tr('عرض التنبيهات','View alerts')}}</small></button></div>
 </div>
</section>
<section v-if="key==='decisions'&&extras.stats" class="decision-summary" :aria-label="tr('مؤشرات القرارات الأمنية','Security decision indicators')">
 <component v-for="item in decisionCards" :is="item.tab?'button':'div'" :key="item.state" class="decision-filter" :class="decisionClass(item.state)" :type="item.tab?'button':undefined" :aria-pressed="item.tab?tab===item.tab:undefined" @click="item.tab&&switchTab(item.tab)">
  <span class="decision-filter-label"><component :is="item.icon" :size="19" aria-hidden="true"/>{{format(item.state)}}</span><strong><AnimatedNumber :value="extras.stats[item.state]"/></strong><div class="decision-share"><span>{{decisionShare(item.state)}}%</span><span>{{item.tab?tr('عرض السجلات','View records'):tr('إحصاء فقط','Summary only')}}</span></div><div class="decision-meter" aria-hidden="true"><span :style="{width:decisionShare(item.state)+'%'}"></span></div>
 </component>
</section>
<div v-if="metricItems.length&&key!=='dashboard'&&key!=='approvals'&&key!=='events'&&key!=='decisions'" class="metrics"><div class="metric" v-for="m in metricItems" :key="m[0]"><span>{{m[0]}}</span><strong :class="m[2]"><AnimatedNumber :value="m[1]"/></strong></div></div>
<template v-if="key==='dashboard'&&data">
 <div class="dashboard-grid">
  <section class="panel overview-panel soc-overview">
   <div class="panel-title"><h3>{{tr('نظرة أمنية عامة','Security overview')}}</h3><ShieldCheck :size="16" class="muted"/></div>
   <div class="metrics dashboard-metrics"><div v-for="m in headlineMetrics" :key="m.index" class="metric headline-metric"><strong :class="metricItems[m.index][2]"><AnimatedNumber :value="metricItems[m.index][1]"/></strong><div class="headline-label"><component :is="m.icon" :size="15" :stroke-width="1.65" :class="metricItems[m.index][2]"/><span>{{metricItems[m.index][0]}}</span></div></div></div>
   <ChartPanel :title="tr('نشاط استدعاءات الأدوات عبر الزمن','Call activity')" type="line" area :labels="daily.map(x=>x.date)" :datasets="[series(tr('المسموحة','Allowed'),daily.map(x=>x.allowed),'#73b98b'),series(tr('المرفوضة','Denied'),daily.map(x=>x.denied),'#ce7a78'),series(tr('تتطلب موافقة','Require approval'),daily.map(x=>x.requires_approval),'#caa461')]"/>
  </section>
  <section class="panel signal-panel soc-signals"><div class="panel-title"><h3>{{tr('المؤشرات الأمنية','Security indicators')}}</h3><ShieldAlert :size="16" class="muted"/></div><ChartPanel :title="tr('مستويات الخطورة','Event severity')" type="doughnut" :summary="tr('الأحداث الأمنية','Security events')" :labels="Object.keys(data.security.severity).map(x=>format(x))" :datasets="distribution(data.security.severity)"/><div class="metrics"><div class="metric" v-for="i in [2,5]" :key="i"><span>{{metricItems[i][0]}}</span><strong :class="metricItems[i][2]"><AnimatedNumber :value="metricItems[i][1]"/></strong></div></div></section>
  <section class="panel soc-tools"><div class="panel-title"><h3>{{tr('نشاط استدعاءات الأدوات','Tool call activity')}}</h3><Activity :size="16" class="muted"/></div><div class="soc-total"><strong><AnimatedNumber :value="data.calls.total_calls"/></strong><span>{{tr('الاستدعاءات في الفترة','Calls in selected period')}}</span></div><div class="spark-bars" aria-hidden="true"><span v-for="day in daily.slice(-30)" :key="day.date" :style="{height:(day.calls/Math.max(1,...daily.map(x=>x.calls))*100)+'%'}"></span></div><h3>{{tr('أعلى الأدوات استخدامًا','Most used tools')}}</h3><div v-if="extras.topTools" class="soc-record-scroll" tabindex="0" role="region" :aria-label="tr('الأدوات الأكثر استخدامًا','Most used tools records')"><div class="soc-list-row" v-for="tool in topTools" :key="tool.id"><RouterLink v-if="can('tools.read')" :to="'/tools/'+tool.id">{{tool.name}}</RouterLink><span v-else>{{tool.name}}</span><strong>{{format(tool.calls)}}</strong><small>{{data.calls.total_calls?(tool.calls/data.calls.total_calls*100).toFixed(1):'0.0'}}%</small></div><p v-if="!topTools.length" class="muted">{{tr('لا توجد استدعاءات مسجلة','No recorded calls')}}</p></div><p v-else class="muted">{{tr('البيانات غير متاحة','Data unavailable')}}</p></section>
  <section v-for="[n,part] in activityEntries.filter(([n])=>n==='events')" :key="n" class="panel activity-panel activity-events"><div class="panel-title"><h3>{{tr('التنبيهات الأمنية الأخيرة','Recent security events')}}</h3><RouterLink v-if="can('events.read')" to="/events">{{tr('عرض الكل','View all')}}</RouterLink></div><DataTable event-palette :rows="part.items.slice(0,5)" :columns="['created_at','severity','event_type','review_status']" :clickable="can('events.read')" @open="r=>router.push('/events/'+r.id)"/></section>
  <ChartPanel class="decision-panel" :title="tr('توزيع قرارات السياسات','Security decisions')" type="doughnut" :summary="tr('إجمالي القرارات','Total decisions')" :labels="Object.keys(data.calls.decisions).map(x=>format(x))" :datasets="distribution(data.calls.decisions)"/>
  <section class="panel soc-servers"><div class="panel-title"><h3>{{tr('حالة خوادم MCP','MCP server status')}}</h3><RouterLink v-if="can('servers.manage','servers.read')" to="/servers">{{tr('عرض الكل','View all')}}</RouterLink></div><DataTable v-if="extras.servers" :rows="serverRows" :columns="['name','connection_state','last_seen_at']" :clickable="can('servers.manage','servers.read')" @open="r=>router.push('/servers/'+r.id)"/><p v-else class="muted">{{tr('البيانات غير متاحة','Data unavailable')}}</p></section>
  <section class="panel soc-approvals"><div class="panel-title"><h3>{{tr('طابور الموافقات البشرية','Human approval queue')}}</h3><RouterLink v-if="can('approvals.read','approvals.status')" to="/approvals">{{tr('عرض الكل','View all')}}</RouterLink></div><DataTable v-if="extras.approvals" approval-palette :rows="approvalRows" :columns="['created_at','tool_name','agent_name','status']" :clickable="can('approvals.read')" @open="r=>router.push('/approvals/'+r.id)"/><p v-else class="muted">{{tr('البيانات غير متاحة','Data unavailable')}}</p></section>
  <section v-for="[n,part] in activityEntries.filter(([n])=>n==='audit')" :key="n" class="panel soc-timeline"><div class="panel-title"><h3>{{tr('سجل الأحداث والتدقيق','Audit / event timeline')}}</h3><RouterLink v-if="can('audit.read')" to="/audit">{{tr('عرض الكل','View all')}}</RouterLink></div><div class="soc-record-scroll" tabindex="0" role="region" :aria-label="tr('سجلات التدقيق','Audit records')"><div v-for="row in part.items.slice(0,5)" :key="row.id" class="timeline-row"><span class="timeline-dot"></span><time>{{format(row.created_at,'created_at')}}</time><RouterLink v-if="can('audit.read')" :to="'/audit/'+row.id" :title="format(row.object_ref,'object_ref')">{{format(row.event_code,'event_code')}} · {{format(row.object_ref,'object_ref_short')}}</RouterLink><span v-else>{{format(row.event_code,'event_code')}} · {{format(row.object_ref,'object_ref_short')}}</span><small>{{format(row.outcome)}}</small></div><p v-if="!part.items.length" class="muted">{{tr('لا توجد سجلات','No records')}}</p></div></section>
  <section v-for="[n,part] in activityEntries.filter(([n])=>n==='calls')" :key="n" class="panel activity-panel activity-calls"><div class="panel-title"><h3>{{tr('أحدث استدعاءات الأدوات','Recent tool calls')}}</h3><RouterLink v-if="can('calls.read')" to="/calls">{{tr('عرض الكل','View all')}}</RouterLink></div><DataTable decision-palette :rows="part.items" :columns="callCols" :clickable="can('calls.read')" @open="r=>router.push('/calls/'+r.id)"/></section>
  <section class="panel status-panel"><div class="panel-title"><h3>{{tr('حالة الخدمات','System status')}}</h3></div><Details :value="extras.status||{}"/></section>
  <section class="panel soc-operational"><h3>{{tr('المؤشرات التشغيلية','Operational indicators')}}</h3><div class="metrics"><div class="metric" v-for="i in [1,4,6,8,9,10]" :key="i"><span>{{metricItems[i][0]}}</span><strong :class="metricItems[i][2]"><AnimatedNumber :value="metricItems[i][1]"/></strong></div></div></section>
  <div class="charts dashboard-charts">
   <ChartPanel :title="tr('الأحداث والنتائج المحجوبة','Events and blocked results')" type="bar" :labels="daily.map(x=>x.date)" :datasets="[series(tr('الأحداث','Events'),daily.map(x=>x.events),'#caa461'),series(tr('المحجوبة','Blocked'),daily.map(x=>x.blocked_responses),'#ce7a78')]"/>
   <ChartPanel :title="tr('مستويات الخطورة','Event severity')" type="doughnut" :labels="Object.keys(data.security.severity).map(x=>format(x))" :datasets="distribution(data.security.severity)"/>
   <ChartPanel :title="tr('حالات التنفيذ','Execution states')" type="bar" :labels="Object.keys(data.calls.execution).map(x=>format(x))" :datasets="distribution(data.calls.execution)"/>
   <ChartPanel :title="tr('النتائج المحجوبة يوميًا','Daily blocked responses')" type="line" :labels="daily.map(x=>x.date)" :datasets="[series(tr('المحجوبة','Blocked'),daily.map(x=>x.blocked_responses),'#ce7a78')]"/>
  </div>
 </div>
</template>
<template v-else-if="isNew||key==='policies'&&tab==='edit'">
 <form class="panel" @submit.prevent="savePolicy"><h3>{{tr('قواعد السياسة','Policy rules')}}</h3><p class="muted">{{tr('الحد الأقصى 64 قاعدة، ويُمنع كل ما لم يُسمح به صراحةً.','Up to 64 rules; unmatched requests are denied.')}}</p><div class="rule" v-for="(rule,i) in ruleDraft" :key="i"><FieldInput v-for="f in ruleFields" :key="f.key" :field="f" v-model="rule[f.key]"/><button type="button" class="danger" @click="ruleDraft.splice(i,1)" data-action="danger"><Trash2 :size="16" aria-hidden="true"/>{{tr('حذف القاعدة','Remove rule')}}</button></div><div class="actions"><button type="button" :disabled="ruleDraft.length>=64" @click="ruleDraft.push(blankRule())"><Plus :size="16"/>{{tr('إضافة قاعدة','Add rule')}}</button><button class="primary" data-action="success" type="submit" :disabled="saving" :aria-busy="saving"><Save :size="16"/>{{tr('حفظ المسودة','Save draft')}}</button></div></form>
</template>
<template v-else-if="key==='settings'&&extras.settings">
 <section class="panel" v-if="settingsItems.length"><h3>{{tr('إعدادات السيرفر','Server settings')}}</h3><form @submit.prevent="saveSettings"><label v-for="item in settingsItems" :key="item.key">{{settingNames[item.key]?tr(...settingNames[item.key]):item.key}}<input type="number" :disabled="!item.editable" :min="item.minimum" :max="item.maximum" v-model.number="settingsDraft[item.key]" required><small>{{item.editable?item.minimum+' – '+item.maximum:tr('حد ثابت','Fixed limit')}} · {{tr('الافتراضي','Default')}} {{item.default}}</small></label><div class="actions"><button type="submit" class="primary" data-action="success"><Save :size="16" aria-hidden="true"/>{{tr('حفظ','Save')}}</button><button type="button" @click="load" data-action="neutral"><RefreshCw :size="16" aria-hidden="true"/>{{tr('إلغاء التغييرات','Discard changes')}}</button></div></form></section>
 <section v-if="tab==='retention'" class="panel"><h3>{{tr('معاينة التنظيف','Retention preview')}}</h3><Details :value="extras.retention||{}"/><button class="danger" @click="confirmAction(tr('تنفيذ الصيانة','Run retention'),()=>write('/maintenance/retention',{confirm:true}),tr('تُنشأ نسخة احتياطية أولًا ثم تُحذف السجلات المؤهلة فقط.','Creates a backup before removing eligible records.'))" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('تنفيذ الصيانة','Run retention')}}</button></section>
 <section v-if="tab==='backups'" class="panel"><div class="actions"><button class="primary" @click="confirmAction(tr('إنشاء نسخة احتياطية','Create backup'),()=>write('/backups'),undefined,'success')" data-action="blue"><Plus :size="16" aria-hidden="true"/>{{tr('إنشاء نسخة','Create snapshot')}}</button><button class="danger" @click="confirmAction(tr('تدوير النسخ','Rotate backups'),()=>write('/backups/rotate',{confirm:true}))" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('تدوير النسخ','Rotate')}}</button></div><DataTable :rows="data?.items||[]" :columns="columns" :total="data?.total" :offset="offset" :limit="limit" @page="changePage" @limit="changeLimit"/><p class="muted">{{tr('الاستعادة تُنفذ خارج السيرفر إلى قاعدة منفصلة باستخدام restore-safe.','Restore offline into a new database using restore-safe.')}}</p></section>
 <section v-if="tab==='health'" class="panel"><button @click="showResult(tr('سلامة قاعدة البيانات','Database integrity'),()=>api('/maintenance/integrity'))" data-action="violet"><ShieldCheck :size="16" aria-hidden="true"/>{{tr('فحص سلامة SQLite','Check SQLite integrity')}}</button><Details :value="extras.status||{}"/><Details :value="extras.readiness||{}"/></section>
 <section v-if="tab==='appearance'" class="panel"><label>{{tr('اللغة','Language')}}<select :aria-label="tr('اللغة','Language')" v-model="lang"><option value="ar">العربية</option><option value="en">English</option></select></label><label>{{tr('المظهر','Theme')}}<select :aria-label="tr('المظهر','Theme')" v-model="theme"><option value="dark">{{tr('داكن','Dark')}}</option><option value="light">{{tr('فاتح','Light')}}</option></select></label></section>
</template>
<template v-else>
 <section v-if="key==='approvals'&&detail&&record" class="panel approval-review" :class="approvalTone(effectiveApprovalStatus)" :inert="loading||saving">
 <div class="approval-review-heading"><div class="approval-review-icon"><Clock3 v-if="effectiveApprovalStatus==='PENDING'" :size="24"/><CheckCircle2 v-else-if="['APPROVED','CONSUMED'].includes(effectiveApprovalStatus)" :size="24"/><XCircle v-else :size="24"/></div><div class="approval-review-title"><small>{{tr('مراجعة طلب الأداة','Tool request review')}}</small><h2>{{format(record.tool_name,'tool_name')}}</h2><p>{{format(record.agent_name,'agent_name')}} · {{format(record.action)}}</p></div><span class="approval-state" :class="approvalTone(effectiveApprovalStatus)"><span class="approval-indicator"></span>{{format(effectiveApprovalStatus)}}</span></div>
 <div v-if="['PENDING','APPROVED'].includes(effectiveApprovalStatus)" class="approval-expiry" :class="{urgent:countdown<=30}"><div><span><Clock3 :size="15"/> {{tr('الوقت المتبقي','Remaining')}}</span><strong dir="ltr">{{approvalClock}}</strong></div><div class="approval-progress" role="progressbar" :aria-label="tr('الوقت المتبقي','Remaining time')" :aria-valuenow="Math.round(approvalProgress)" aria-valuemin="0" aria-valuemax="100"><span :style="{width:approvalProgress+'%'}"></span></div></div>
 <div class="approval-review-context"><div><small>{{tr('المورد المطلوب','Requested resource')}}</small><strong>{{format(record.arguments_safe?.resource??record.resource_key,'resource_key')}}</strong></div><div><small>{{tr('قرار السياسة','Policy decision')}}</small><strong>{{format(record.decision)}}</strong></div><div><small>{{tr('حالة التنفيذ','Execution state')}}</small><strong>{{format(record.execution_status)}}</strong></div></div>
 <div class="approval-decision-footer"><p>{{effectiveApprovalStatus==='PENDING'?tr('راجع تفاصيل الطلب قبل اتخاذ القرار. الموافقة لا تنفذ الأداة تلقائيًا.','Review the request before deciding. Approval does not execute the tool automatically.'):effectiveApprovalStatus==='APPROVED'?tr('تمت الموافقة؛ يمكن سحبها قبل الاستخدام وانتهاء الصلاحية.','Approved; it may be revoked before use and expiry.'):tr('لا توجد إجراءات مراجعة متاحة لهذه الحالة.','No review actions are available for this state.')}}</p><div v-if="can('approvals.review')&&countdown>0" class="approval-decision-actions"><template v-if="record.status==='PENDING'"><button class="approval-action approve" @click="approvalReview('approve')"><CheckCircle2 :size="18"/>{{tr('موافقة','Approve')}}</button><button class="approval-action reject" @click="approvalReview('reject')"><XCircle :size="18"/>{{tr('رفض','Reject')}}</button></template><button v-if="record.status==='APPROVED'" class="approval-action revoke" @click="approvalReview('revoke')"><RotateCcw :size="17"/>{{tr('سحب الموافقة','Revoke')}}</button></div></div>
 </section>
 <section v-if="key==='events'&&detail&&record" class="panel event-review" :class="eventClass(record.severity)" :inert="loading||saving">
 <div class="event-review-head"><span class="event-review-icon"><component :is="eventIcon(record.severity)" :size="26"/></span><div class="event-review-name"><small>{{tr('تفاصيل التنبيه الأمني','Security alert details')}}</small><h2>{{format(record.event_type,'event_type')}}</h2><p>{{format(record.created_at,'created_at')}}</p></div><span class="status event-badge" :class="eventClass(record.severity)">{{format(record.severity)}}</span><span class="status event-badge" :class="eventClass(record.review_status)">{{format(record.review_status)}}</span></div>
 <div class="event-review-footer"><p>{{record.review_status==='OPEN'?tr('راجع تفاصيل التنبيه قبل تسجيل المراجعة.','Inspect the alert before acknowledging it.'):record.review_status==='ACKNOWLEDGED'?tr('تمت مراجعة التنبيه ويمكن إغلاقه وفق الصلاحيات.','Alert acknowledged; authorized reviewers may resolve it.'):tr('التنبيه مغلق؛ لا توجد إجراءات مراجعة إضافية.','Alert closed; no further review actions.')}}</p><div class="actions" v-if="can('events.review')"><button v-if="record.review_status==='OPEN'" class="event-action acknowledge" @click="eventReview('acknowledge')"><UserCheck :size="17"/>{{tr('مراجعة','Acknowledge')}}</button><button v-if="record.review_status==='ACKNOWLEDGED'" class="event-action resolve" @click="eventReview('resolve')"><CheckCircle2 :size="17"/>{{tr('إغلاق','Resolve')}}</button></div></div>
 </section>
 <div v-if="detail&&record&&key!=='approvals'&&key!=='events'" class="panel actions" :inert="loading||saving">
  <template v-if="['users','agents','servers'].includes(key)&&can(key==='users'?'users.manage':key==='agents'?'agents.manage':'servers.manage')"><button @click="editRecord" data-action="info"><Pencil :size="16" aria-hidden="true"/>{{tr('تعديل','Edit')}}</button><button :data-action="(key==='servers'?record.is_enabled:record.is_active)?'danger':'success'" @click="changeStatus"><component :is="(key==='servers'?record.is_enabled:record.is_active)?Ban:CheckCircle2" :size="16" aria-hidden="true"/>{{(key==='servers'?record.is_enabled:record.is_active)?tr('تعطيل','Disable'):tr('تفعيل','Enable')}}</button></template>
  <button v-if="key==='users'&&can('sessions.revoke')" @click="confirmAction(tr('إلغاء كل الجلسات','Revoke all sessions'),()=>write('/users/'+id+'/sessions/revoke'))" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('إلغاء الجلسات','Revoke sessions')}}</button>
  <template v-if="key==='agents'"><button class="primary" @click="issueCredential" data-action="blue"><LockKeyhole :size="16" aria-hidden="true"/>{{tr('إصدار اعتماد','Issue credential')}}</button><button class="danger" @click="confirmAction(tr('إلغاء الاعتماد','Revoke credential'),()=>write('/agents/'+id+'/credentials/revoke'))" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('إلغاء الاعتماد','Revoke credential')}}</button></template>
  <template v-if="key==='servers'"><button v-for="op in ['connect','disconnect','test']" v-show="can('servers.manage','servers.operate')" :key="op" :disabled="serverOpDisabled(op)" :data-action="op==='connect'?'success':op==='disconnect'?'warning':'violet'" @click="serverAction(op)"><component :is="op==='connect'?Plug:op==='disconnect'?Unplug:Activity" :size="16" aria-hidden="true"/>{{format(op)}}</button><button v-if="can('tools.discover')" :disabled="record.connection_state!=='CONNECTED'" @click="showResult(tr('نتيجة الاكتشاف','Discovery result'),()=>write('/servers/'+id+'/discover'),true)" data-action="violet"><ShieldCheck :size="16" aria-hidden="true"/>{{tr('اكتشاف','Discover')}}</button></template>
  <template v-if="key==='tools'"><button v-if="can('tools.discover')" @click="showResult(tr('نتيجة الفحص','Inspection'),()=>write('/tools/'+id+'/inspect'),true)" data-action="violet"><ShieldCheck :size="16" aria-hidden="true"/>{{tr('فحص الأداة','Inspect')}}</button><template v-if="can('tools.disable')"><button @click="toolStatus('SUSPENDED')" data-action="warning"><Clock3 :size="16" aria-hidden="true"/>{{tr('تعليق','Suspend')}}</button><button class="danger" @click="toolStatus('DISABLED')" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('تعطيل','Disable')}}</button></template></template>
  <template v-if="key==='definition'"><button @click="compareDefinition" data-action="violet"><Search :size="16" aria-hidden="true"/>{{tr('مقارنة إصدار','Compare version')}}</button><template v-if="record.review_status==='PENDING'&&record.integrity_valid&&can('tools.review')"><button class="primary" @click="reviewDefinition(true)" data-action="success"><CheckCircle2 :size="16" aria-hidden="true"/>{{tr('اعتماد','Approve')}}</button><button class="danger" @click="reviewDefinition(false)" data-action="danger"><XCircle :size="16" aria-hidden="true"/>{{tr('رفض','Reject')}}</button></template></template>

  <template v-if="key==='policies'"><button v-if="record.status==='DRAFT'&&can('policy.create')" @click="editPolicy" data-action="info"><Pencil :size="16" aria-hidden="true"/>{{tr('تعديل القواعد','Edit rules')}}</button><template v-if="can('policy.test')"><button @click="policyOp('validate')" data-action="violet"><ShieldCheck :size="16" aria-hidden="true"/>{{tr('تحقق','Validate')}}</button><button @click="policyTest" data-action="violet"><Activity :size="16" aria-hidden="true"/>{{tr('اختبار قرار','Test decision')}}</button></template><template v-if="can('policy.activate')"><button v-if="record.status==='DRAFT'" class="primary" @click="policyOp('activate')" data-action="success"><CheckCircle2 :size="16" aria-hidden="true"/>{{tr('تفعيل','Activate')}}</button><button v-if="record.status==='ACTIVE'" class="danger" @click="policyOp('deactivate')" data-action="danger"><Ban :size="16" aria-hidden="true"/>{{tr('إلغاء التفعيل','Deactivate')}}</button><button v-if="record.status==='RETIRED'" @click="policyOp('rollback')" data-action="warning"><RotateCcw :size="16" aria-hidden="true"/>{{tr('استرجاع','Rollback')}}</button></template></template>

 </div>
 <div v-if="detail&&related.length" class="panel actions"><RouterLink v-for="r in related" :key="r.to" :to="r.to">{{r.label}} ↗</RouterLink></div>
 <div v-if="key==='account'&&tab==='profile'" class="panel"><button @click="passwordChange" data-action="info"><LockKeyhole :size="16" aria-hidden="true"/>{{tr('تغيير كلمة المرور','Change password')}}</button></div>
 <section v-if="key==='discovery'&&tab==='discover'" class="panel"><button v-if="can('tools.discover')" class="primary" @click="discoverServer" data-action="blue"><Search :size="16" aria-hidden="true"/>{{tr('بدء الاكتشاف','Start discovery')}}</button><p class="muted">{{tr('اختر معرف خادم متصل.','Use the ID of a connected server.')}}</p></section>
 <section v-if="filterFields.length" class="panel"><div class="filters"><FieldInput v-for="f in filterFields" :key="f.key" :field="f" v-model="filters[f.key]" optional/><button @click="resetFilters" data-action="neutral"><RotateCcw :size="16" aria-hidden="true"/>{{tr('إعادة ضبط','Reset')}}</button></div></section>
 <label v-if="!detail&&['events','approvals'].includes(key)" class="check"><input v-model="auto" type="checkbox">{{tr('تحديث تلقائي كل 15 ثانية','Auto refresh every 15s')}}</label>
 <ChartPanel v-if="key==='decisions'&&extras.stats" class="decision-distribution" :title="tr('توزيع القرارات','Decision distribution')" type="doughnut" :summary="tr('إجمالي القرارات','Total decisions')" :labels="decisionCards.map(item=>format(item.state))" :datasets="decisionChart"/><section v-if="key==='reports'&&data" class="panel report-overview"><div class="panel-title"><h3>{{tr(...reportNames[tab])}}</h3><span class="report-live">{{tr('بيانات الخادم','Server data')}}</span></div><p v-if="data.period" class="report-period"><span>{{tr('الفترة (UTC)','Period (UTC)')}}</span><b dir="auto">{{utcTime(data.period.start)}}</b><span>—</span><b dir="auto">{{utcTime(data.period.end)}}</b></p><p v-if="reportNote(tab)" class="report-note">{{reportNote(tab)}}</p><div v-if="reportSummary" class="report-metrics"><div v-for="[k,v] in reportMetrics" :key="k" class="report-metric" :class="'report-'+reportColor(k)"><span>{{reportLabel(k)}}</span><strong>{{reportValue(k,v)}}</strong></div></div><div v-else class="report-metrics"><div class="report-metric report-blue"><span>{{tr('إجمالي السجلات','Total records')}}</span><strong><AnimatedNumber :value="data.total"/></strong></div><div class="report-metric report-cyan"><span>{{tr('السجلات المعروضة','Displayed records')}}</span><strong><AnimatedNumber :value="data.items?.length"/></strong></div></div></section>
 <div v-if="reportSummary&&reportGroups.length" class="charts report-charts"><ChartPanel v-for="[k,v] in reportGroups" :key="k" :title="reportLabel(k)" type="doughnut" :summary="tr('الإجمالي','Total')" :labels="Object.keys(v).map(x=>format(x))" :datasets="reportDistribution(v)"/></div>
 <section v-if="paginated" class="panel" :class="{'approval-table':key==='approvals'}" :inert="loading"><DataTable :approval-palette="key==='approvals'" :event-palette="key==='events'" :decision-palette="key==='decisions'||key==='calls'" :rows="data.items" :columns="key==='discovery'&&tab==='discover'?listConfig.servers.cols:columns" :total="data.total" :offset="offset" :limit="detail&&key==='tools'&&tab==='versions'?Math.min(limit,20):limit" :clickable="clickable" @open="openRow" @page="changePage" @limit="changeLimit"/></section>
 <template v-else-if="detail&&key==='calls'&&tab==='timeline'&&data"><section class="panel"><h3>{{tr('سجلات التدقيق','Audit trail')}}</h3><DataTable :rows="data.audit.items" :columns="auditCols" :total="data.audit.total" :offset="offset" :limit="limit" @page="changePage" @limit="changeLimit" clickable @open="r=>router.push('/audit/'+r.id)"/></section><section class="panel"><h3>{{tr('الأحداث','Events')}}</h3><DataTable :rows="data.events.items" :columns="eventCols" :total="data.events.total" :offset="offset" :limit="limit" @page="changePage" @limit="changeLimit" clickable @open="r=>router.push('/events/'+r.id)"/></section></template>
 <section v-else-if="data&&!reportSummary" class="panel" :class="{'approval-details':key==='approvals'}"><h3 v-if="key==='approvals'">{{tr('تفاصيل الطلب وسجل المراجعة','Request details and review record')}}</h3><Details :value="data"/></section>
 <section v-if="key==='definition'&&tab==='compare'" class="panel"><p>{{tr('اختر معرف تعريف سابق لنفس الأداة لعرض الحقول المتغيرة.','Select a previous definition ID for the same tool.')}}</p><button @click="compareDefinition" data-action="violet"><Search :size="16" aria-hidden="true"/>{{tr('مقارنة','Compare')}}</button></section>
</template>
<Teleport to="body"><div v-if="modal" class="modal-backdrop" @click.self="closeModal"><section ref="dialogRef" class="modal" :data-module="key" :data-tone="modal.options.actionTone||'blue'" :aria-busy="saving" :class="modal.options.approvalAction?'approval-dialog '+modal.options.approvalAction:modal.options.eventAction?'event-dialog '+modal.options.eventAction:''" tabindex="-1" role="dialog" aria-modal="true" aria-labelledby="modal-title" @keydown="dialogKeys"><header><h2 id="modal-title"><ShieldCheck :size="20" aria-hidden="true"/>{{modal.title}}</h2><button @click="closeModal" :disabled="saving" :aria-label="tr('إغلاق','Close')" data-action="neutral"><X :size="18"/></button></header><p v-if="modal.options.description&&!modal.options.done" class="muted">{{modal.options.description}}</p><form @submit.prevent="submitModal"><FieldInput v-for="f in modal.fields" :key="f.key" :field="f" v-model="modal.values[f.key]" :disabled="saving"/><div v-if="modalError" class="alert bad" role="alert">{{modalError}}</div><template v-if="modal.options.done&&modal.result&&modal.options.comparison"><p>{{tr("الحقول المتغيرة","Changed fields")}}: {{modal.result.changed_fields.map(label).join(tr("، ",", "))||"—"}}</p><div class="diff-grid"><div><h3>{{tr("التعريف السابق","Previous definition")}}</h3><details class="technical-disclosure"><summary>{{tr('عرض التعريف التقني','Show technical definition')}}</summary><pre dir="ltr">{{JSON.stringify(modal.result.previous,null,2)}}</pre></details></div><div><h3>{{tr("التعريف الحالي","Current definition")}}</h3><details class="technical-disclosure"><summary>{{tr('عرض التعريف التقني','Show technical definition')}}</summary><pre dir="ltr">{{JSON.stringify(modal.result.current,null,2)}}</pre></details></div></div></template><Details v-else-if="modal.options.done&&modal.result" :value="modal.result"/><button v-if="modal.result?.credential" type="button" @click="copyCredential" data-action="info"><Copy :size="16" aria-hidden="true"/>{{tr('نسخ الاعتماد','Copy credential')}}</button><div class="actions"><button type="button" @click="closeModal" :disabled="saving" data-action="neutral"><X :size="16" aria-hidden="true"/>{{tr('إغلاق','Close')}}</button><button v-if="!modal.options.done" type="submit" class="primary" :data-action="modal.options.approvalAction||modal.options.eventAction?undefined:(modal.options.actionTone||'blue')" :aria-busy="saving" :class="modal.options.approvalAction?'approval-action '+modal.options.approvalAction:modal.options.eventAction?'event-action '+modal.options.eventAction:''" :disabled="saving"><RefreshCw v-if="saving" class="button-spinner" :size="16" aria-hidden="true"/><CheckCircle2 v-else :size="16" aria-hidden="true"/>{{saving?tr('جار التنفيذ…','Working…'):tr('تأكيد','Confirm')}}</button></div></form></section></div></Teleport>
<Teleport to="body"><div v-if="pdfPreview" class="modal-backdrop" @click.self="closePDF"><section ref="pdfDialog" class="modal pdf-preview" data-module="reports" data-tone="blue" role="dialog" aria-modal="true" aria-labelledby="pdf-preview-title" tabindex="-1" @keydown="pdfKeys"><header><h2 id="pdf-preview-title"><FileDown :size="20" aria-hidden="true"/>{{tr('معاينة تقرير PDF','PDF report preview')}}</h2><button data-action="neutral" @click="closePDF" :aria-label="tr('إغلاق المعاينة','Close preview')"><X :size="18"/></button></header><iframe ref="pdfFrame" class="pdf-frame" :title="tr('مستند التقرير','Report document')" :srcdoc="pdfPreview" sandbox="allow-same-origin allow-modals"></iframe><div class="actions pdf-actions"><button data-action="neutral" @click="closePDF">{{tr('إغلاق','Close')}}</button><button data-action="success" @click="printPDF"><FileDown :size="16" aria-hidden="true"/>{{tr('طباعة / حفظ PDF','Print / Save PDF')}}</button></div></section></div></Teleport>
</template>
