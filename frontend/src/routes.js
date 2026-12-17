import { createRouter, createWebHashHistory } from 'vue-router'
import { session, can } from './api'
import { tr } from './i18n'
export const modules = [
 ['dashboard','الرئيسية','Overview','LayoutDashboard',['dashboard.read']],
 ['users','المستخدمون والأدوار','Users & roles','Users',['users.manage']],
 ['agents','عملاء MCP','MCP clients','Bot',['agents.manage']],
 ['servers','خوادم MCP','MCP servers','Server',['servers.manage','servers.read']],
 ['tools','الأدوات','Tools','Wrench',['tools.read']],
 ['discovery','الاكتشاف والتعريفات','Discovery','ScanSearch',['tools.read']],
 ['calls','استدعاءات الأدوات','Tool calls','Activity',['calls.read']],
 ['events','التنبيهات الأمنية','Security alerts','ShieldAlert',['events.read']],
 ['decisions','القرارات الأمنية','Decisions','ShieldCheck',['calls.read']],
 ['policies','السياسات','Policies','FileLock2',['policy.read']],
 ['approvals','الموافقات البشرية','Human approval','UserCheck',['approvals.read','approvals.status']],
 ['audit','سجلات التدقيق','Audit logs','ClipboardList',['audit.read']],
 ['reports','التقارير','Reports','ChartNoAxesCombined',['reports.read']],
 ['settings','الإعدادات والصيانة','Settings','Settings',['settings.manage']]
].map(([key,ar,en,icon,permissions])=>({key,ar,en,icon,permissions}))
export const approverModules = [
 {key:'review-home',ar:'الرئيسية',en:'Overview',icon:'LayoutDashboard',permissions:['approvals.read']},
 modules.find(m=>m.key==='approvals'),
 {key:'my-decisions',ar:'سجل قراراتي',en:'My decisions',icon:'ClipboardList',permissions:['approvals.review']},
 {key:'review-notifications',ar:'الإشعارات',en:'Notifications',icon:'Bell',permissions:['approvals.read']},
 {key:'account',ar:'حسابي',en:'My account',icon:'UserCircle',permissions:[]}
]
export const operatorModules = [
 {key:'operator-home',ar:'الرئيسية',en:'Operations overview',icon:'LayoutDashboard',permissions:['servers.operate']},
 modules.find(m=>m.key==='servers'),
 {key:'account',ar:'حسابي',en:'My account',icon:'UserCircle',permissions:[]}
]
export const title = key => { const m=[...modules,...approverModules,...operatorModules].find(x=>x.key===key); return m ? tr(m.ar,m.en) : key==='account'?tr('حسابي','My account'):key==='login'?tr('تسجيل الدخول','Sign in'):key }
export function home() {
 const role=session.user?.role
 if(role==='OPERATOR')return can('servers.operate')?'operator-home':'account'
 if(role==='APPROVER')return can('approvals.read')?'review-home':'account'
 if(role==='AUDITOR')return can('audit.read')?'audit':'account'
 if(['SYSTEM_ADMIN','SECURITY_ADMIN'].includes(role))return can('dashboard.read')?'dashboard':modules.find(x=>can(...x.permissions))?.key||'account'
 return 'account'
}
const Page=()=>import('./views/Workspace.vue')
const router=createRouter({history:createWebHashHistory('/ui/'),routes:[
 {path:'/',redirect:'/login'},
 {path:'/session-resume',redirect:()=>'/'+home()},
 {path:'/login',component:()=>import('./views/Login.vue')},
 {path:'/account',component:Page,meta:{key:'account'}},
 {path:'/operator-home',component:()=>import('./views/OperatorWorkspace.vue'),meta:{key:'operator-home',permissions:['servers.operate'],operatorOnly:true}},
 ...approverModules.filter(m=>!['approvals','account'].includes(m.key)).map(m=>({path:'/'+m.key,component:()=>import('./views/ApproverWorkspace.vue'),meta:{key:m.key,permissions:m.permissions,approverOnly:true}})),
 ...modules.map(m=>({path:'/'+m.key,component:Page,meta:{key:m.key,permissions:m.permissions}})),
 ...['users','agents','servers','tools','calls','events','policies','approvals','audit'].map(key=>({path:'/'+key+'/:id',component:Page,meta:{key,permissions:modules.find(x=>x.key===key).permissions}})),
 {path:'/discovery/definition/:id',component:Page,meta:{key:'definition',permissions:['tools.read']}},
 {path:'/policies/new',component:Page,meta:{key:'policy-new',permissions:['policy.create']}},
 {path:'/forbidden',component:()=>import('./views/ErrorPage.vue'),meta:{status:403}},
 {path:'/:pathMatch(.*)*',component:()=>import('./views/ErrorPage.vue'),meta:{status:404}}
]})
router.beforeEach(to=>{
 if(to.path==='/login') return true
 if(!session.user) return '/login'
 if(to.meta.operatorOnly && session.user.role!=='OPERATOR') return '/forbidden'
 if(to.meta.approverOnly && session.user.role!=='APPROVER') return '/forbidden'
 if(to.meta.permissions && !can(...to.meta.permissions)) return '/forbidden'
 return true
})
export default router
