import { format, label, tr, utcTime } from './i18n'

export const reportNames={
 security:['التقرير الأمني','Security report'],
 performance:['تقرير الأداء','Performance report'],
 decisions:['تقرير القرارات الأمنية','Security decisions report'],
 tools:['تقرير الأدوات','Tools report'],
 agents:['تقرير العملاء','Agents report']
}
const names={
 total_events:['إجمالي التنبيهات','Total alerts'],total_calls:['إجمالي الاستدعاءات','Total calls'],
 severity:['درجات الخطورة','Severity levels'],review_status:['حالات المراجعة','Review states'],
 decisions:['القرارات الأمنية','Security decisions'],execution:['حالات التنفيذ','Execution states'],
 responses:['حالات الاستجابة','Response states'],denial_rate:['نسبة الرفض','Denial rate'],
 sample_count:['عدد عينات القياس','Recorded samples'],mean_ms:['متوسط الزمن (ms)','Mean time (ms)'],
 min_ms:['أقل زمن (ms)','Minimum time (ms)'],max_ms:['أعلى زمن (ms)','Maximum time (ms)'],
 p95_ms:['المئين 95 (ms)','P95 time (ms)'],period:['الفترة','Period']
}
export const reportLabel=k=>names[k]?tr(...names[k]):label(k)
export const reportValue=(k,v)=>k==='denial_rate'&&typeof v==='number'?(v*100).toFixed(1)+'%':format(v,k)
export const reportColor=k=>({ALLOW:'green',allowed:'green',SUCCEEDED:'green',succeeded:'green',CONNECTED:'green',CLOSED:'green',RELEASED:'green',DENY:'red',denied:'red',denial_rate:'red',HIGH:'red',FAILED:'red',ERROR:'red',BLOCKED:'red',blocked:'red',MEDIUM:'amber',REQUIRE_APPROVAL:'amber',requires_approval:'amber',OPEN:'amber',UNKNOWN:'amber',LOW:'blue',total_calls:'blue',calls:'blue',ACKNOWLEDGED:'violet',p95_ms:'violet',mean_ms:'cyan',min_ms:'green',max_ms:'amber',total_events:'red',sample_count:'blue'}[k]||'neutral')
export const reportPalette={green:'#15803d',red:'#be123c',amber:'#a16207',blue:'#2563eb',violet:'#7e22ce',cyan:'#0e7490',neutral:'#64748b'}
export function reportSections(payload){
 return Object.entries(payload||{}).filter(([k,v])=>k!=='period'&&k!=='items'&&v&&typeof v==='object'&&!Array.isArray(v))
}
export function reportScalars(payload){
 return Object.entries(payload||{}).filter(([k,v])=>!['period','metric','includes_upstream_execution','items','total','offset','limit'].includes(k)&&(typeof v!=='object'||v===null))
}
export function reportNote(kind){
 return kind==='performance'?tr('زمن المعالجة المسجل يشمل تنفيذ الأداة عند الاقتضاء؛ وليس قياسًا مستقلًا لزمن البوابة.','Recorded processing includes upstream execution where applicable; it is not isolated gateway overhead.'):kind==='security'?tr('عدد الأحداث لا يعني عدد هجمات مؤكدة.','Event counts do not represent confirmed attacks.'):kind==='decisions'?tr('السماح لا يعني نجاح التنفيذ. نسبة الرفض من إجمالي الاستدعاءات.','Allow does not imply successful execution. Denial rate is based on all recorded calls.'):''
}
// All report values are inserted as text nodes, never HTML. No remote fonts or services.
export function populatePrintReport(doc,payload,{kind,demo,language,embedded=false}){
 doc.documentElement.lang=language;doc.documentElement.dir=language==='ar'?'rtl':'ltr'
 doc.title='MCP Sentinel — '+tr(...reportNames[kind])
 const style=doc.createElement('style')
 style.textContent=`
 @page{size:A4;margin:15mm}
 *{box-sizing:border-box}
 body{font:13px/1.7 "Noto Sans Arabic","IBM Plex Sans Arabic",Tahoma,"Segoe UI",Arial,sans-serif;color:#18242a;background:#fff;margin:0;padding:20px}
 h1,h2,h3,p{margin:0 0 8px} h1{font-size:26px} h2{font-size:18px} h3{font-size:15px}
 header{border-bottom:3px solid #0e7490;padding-bottom:14px;margin-bottom:16px}
 .brand{font-weight:700;color:#0e7490;letter-spacing:1px}
 .meta,.note{font-size:12px;color:#475569} .demo{border:1px solid #a16207;background:#fff7df;padding:8px;margin-bottom:12px}
 section{margin:16px 0;break-inside:avoid} table{width:100%;border-collapse:collapse;font-size:11px;table-layout:auto}
 th,td{text-align:start;border:1px solid #cbd5e1;padding:7px;overflow-wrap:anywhere;word-break:break-word}
 th{background:#e8eff4;color:#163b52} thead{display:table-header-group} tr{break-inside:avoid}
 .bar{height:6px;background:#e2e8f0;margin-top:4px}.bar>span{display:block;height:100%}
 .notice{padding:10px;border:1px solid #cbd5e1;background:#f8fafc}
 .print-actions{display:flex;gap:8px;margin-bottom:15px} button{padding:9px 14px;border:1px solid #0e7490;background:#0e7490;color:white;border-radius:4px;cursor:pointer}
 .records{break-inside:auto} footer{border-top:1px solid #cbd5e1;margin-top:20px;padding-top:8px;font-size:11px;color:#475569}
 @media print{body{padding:0} .print-actions{display:none} *{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
 `
 doc.head.replaceChildren(style)
 doc.title='MCP Sentinel — '+tr(...reportNames[kind])
 const body=doc.body;body.replaceChildren()
 const el=(tag,parent,text,cls)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;parent.append(node);return node}
 if(!embedded){
  const actions=el('div',body,undefined,'print-actions')
  const print=el('button',actions,tr('طباعة / حفظ PDF','Print / Save PDF'));print.type='button';print.onclick=()=>doc.defaultView.print()
 }
 const header=el('header',body)
 el('div',header,'MCP SENTINEL','brand');el('h1',header,tr(...reportNames[kind]))
 el('p',header,tr('تاريخ الإنشاء: ','Generated: ')+utcTime(new Date().toISOString())+' UTC','meta')
 if(payload.period)el('p',header,tr('الفترة (UTC): ','Period (UTC): ')+utcTime(payload.period.start)+' — '+utcTime(payload.period.end),'meta')
 if(demo)el('p',body,tr('بيئة اختبار معزولة — بيانات تاريخية اصطناعية وعمليات حقيقية؛ ليست قياسات إنتاجية.','Isolated demo — synthetic historical records and live operations; not production metrics.'),'demo')
 const note=reportNote(kind);if(note)el('p',body,note,'notice')
 function table(parent,headers,rows){
  const t=el('table',parent),head=el('thead',t),hr=el('tr',head),tb=el('tbody',t)
  headers.forEach(v=>el('th',hr,v));rows.forEach(row=>{const r=el('tr',tb);row.forEach(v=>el('td',r,v))});return t
 }
 const scalars=reportScalars(payload)
 if(scalars.length){const s=el('section',body);el('h2',s,tr('المؤشرات الرئيسية','Key indicators'));table(s,[tr('المؤشر','Indicator'),tr('القيمة','Value')],scalars.map(([k,v])=>[reportLabel(k),reportValue(k,v)]))}
 for(const [k,values] of reportSections(payload)){
  const s=el('section',body);el('h2',s,reportLabel(k))
  const entries=Object.entries(values),total=entries.reduce((n,[,v])=>n+(typeof v==='number'?v:0),0)
  const t=table(s,[tr('الحالة','State'),tr('العدد','Count'),tr('النسبة','Share')],entries.map(([state,value])=>[format(state),format(value),total?((value/total)*100).toFixed(1)+'%':'0.0%']))
  Array.from(t.tBodies[0].rows).forEach((row,i)=>{const [state,value]=entries[i],bar=el('div',row.cells[2],undefined,'bar'),fill=el('span',bar);fill.style.width=(total?value/total*100:0)+'%';fill.style.background=reportPalette[reportColor(state)]})
 }
 if(Array.isArray(payload.items)){
  const s=el('section',body,undefined,'records');el('h2',s,tr('السجلات المجمعة','Aggregated records'))
  el('p',s,tr('السجلات المصدّرة: ','Exported records: ')+payload.items.length+' / '+payload.total,'meta')
  if(payload.items.length<payload.total)el('p',s,tr('التصدير محدود بأول 1000 سجل وفق واجهة التصدير الحالية.','Export is limited to the first 1,000 records by the current export endpoint.'),'notice')
  const cols=['id','name','calls','allowed','denied','requires_approval','succeeded','blocked']
  table(s,cols.map(reportLabel),payload.items.map(row=>cols.map(k=>reportValue(k,row[k]))))
 }
 el('footer',body,tr('MCP Sentinel · بيانات مجمعة من واجهة التصدير المصرح بها.','MCP Sentinel · Aggregated data from the authorized export endpoint.'))
}
