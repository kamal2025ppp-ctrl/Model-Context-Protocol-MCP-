<script setup>
import { ref, watch, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ShieldCheck, Shield, Circle, Menu, Sun, Moon, LogOut, LayoutDashboard, Users, Bot, Server, Wrench, ScanSearch, Activity, ShieldAlert, FileLock2, UserCheck, ClipboardList, ChartNoAxesCombined, Settings } from 'lucide-vue-next'
const icons={ShieldCheck,Shield,Circle,Menu,Sun,Moon,LogOut,LayoutDashboard,Users,Bot,Server,Wrench,ScanSearch,Activity,ShieldAlert,FileLock2,UserCheck,ClipboardList,ChartNoAxesCombined,Settings}
import { session, can, logout } from './api'
import { modules, title } from './routes'
import { tr, lang, theme } from './i18n'
const route=useRoute(), router=useRouter(), collapsed=ref(false), mobile=ref(false), error=ref('')
const matchMediaMobile=()=>window.matchMedia('(max-width:780px)').matches
const navigationSections=[
 {ar:'نظرة عامة',en:'OVERVIEW',keys:['dashboard']},
 {ar:'البنية والأدوات',en:'INFRASTRUCTURE',keys:['users','agents','servers','tools','discovery']},
 {ar:'عمليات الأمن',en:'SECURITY OPERATIONS',keys:['calls','events','decisions','policies','approvals']},
 {ar:'الحوكمة والإدارة',en:'GOVERNANCE',keys:['audit','reports','settings']}
]
const navGroups=computed(()=>navigationSections.map(group=>({...group,items:modules.filter(m=>group.keys.includes(m.key)&&can(...m.permissions))})).filter(group=>group.items.length))
const selectedModule=m=>route.path==='/' + m.key || route.path.startsWith('/' + m.key + '/')

watch(()=>session.user, v=>{if(!v && route.path!=='/login')router.replace('/login')})
watch(()=>route.fullPath,()=>{mobile.value=false;error.value=''})
const signOutBusy=ref(false)
async function signOut(){if(signOutBusy.value)return;signOutBusy.value=true;try{await logout();router.replace('/login')}catch(e){error.value=e.message}finally{signOutBusy.value=false}}
</script>
<template>
 <RouterView v-if="route.path==='/login' || !session.user"/>
 <div v-else class="shell" :class="{collapsed}">
  <button v-if="mobile" class="mobile-overlay" @click="mobile=false"  :aria-label="tr('إغلاق القائمة','Close menu')"></button>
  <aside class="sidebar" :class="{mobile}">
   <div class="brand"><div class="logo"><icons.ShieldCheck :size="28"/></div><div class="brand-text"><strong>MCP Sentinel</strong><small>ZERO TRUST GATEWAY</small></div></div>
   <nav id="workspace-navigation" :aria-label="tr('مساحة العمل','Workspace')"><div v-for="group in navGroups" :key="group.en" class="nav-group"><div class="nav-caption">{{tr(group.ar,group.en)}}</div><RouterLink v-for="m in group.items" :key="m.key" :to="'/'+m.key" :aria-label="tr(m.ar,m.en)" :title="tr(m.ar,m.en)" :class="{selected:selectedModule(m)}"><component :is="icons[m.icon] || icons.Circle" :size="18" aria-hidden="true"/><span>{{tr(m.ar,m.en)}}</span></RouterLink></div></nav>
   <div class="sidebar-foot"><icons.Shield :size="16"/><span>{{tr('مساحة عمل أمنية محلية','Local security workspace')}}</span></div>
  </aside>
  <div class="main">
   <header class="topbar">
    <button class="icon-button menu-toggle" @click="matchMediaMobile()?mobile=!mobile:collapsed=!collapsed" :aria-label="tr('القائمة','Menu')" aria-controls="workspace-navigation" :aria-expanded="mobile || !collapsed"><icons.Menu/></button>
    <div class="breadcrumb">MCP Sentinel <span>/</span> {{title(route.meta.key || '')}}</div>
    <div class="top-actions">
     <button @click="lang=lang==='ar'?'en':'ar'">{{lang==='ar'?'EN':'عربي'}}</button>
     <button class="icon-button" @click="theme=theme==='dark'?'light':'dark'" :aria-label="tr('المظهر','Theme')"><component :is="theme==='dark'?icons.Sun:icons.Moon" :size="18"/></button>
     <RouterLink class="account-link" to="/account"><span class="avatar">{{session.user.display_name?.slice(0,1)}}</span><span><b>{{session.user.display_name}}</b><small>{{session.user.role}}</small></span></RouterLink>
     <button class="icon-button" @click="signOut" :disabled="signOutBusy" :aria-label="tr('تسجيل الخروج','Sign out')"><icons.LogOut :size="18"/></button>
    </div>
   </header>
   <main class="content"><div v-if="session.demo" class="demo-banner"><strong>{{tr("بيئة اختبار معزولة","Isolated test environment")}}</strong> · {{tr("سجلات تاريخية اصطناعية + عمليات حقيقية عبر السيرفر. ليست قياسات إنتاجية.","Synthetic historical records plus live API operations. Not production metrics.")}}</div><div v-if="error" class="alert bad">{{error}}</div><RouterView :key="route.fullPath"/></main>
   <footer> MCP Sentinel · {{tr('واجهة مرتبطة بخدمات FastAPI','FastAPI-connected dashboard')}} </footer>
  </div>
 </div>
</template>
