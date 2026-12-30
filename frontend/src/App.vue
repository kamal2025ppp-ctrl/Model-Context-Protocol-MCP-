<script setup>
import { ref, watch, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ShieldCheck, Shield, Circle, Menu, Sun, Moon, LogOut, LayoutDashboard, Users, Bot, Server, Wrench, ScanSearch, Activity, ShieldAlert, FileLock2, UserCheck, ClipboardList, ChartNoAxesCombined, Settings, Bell, UserCircle } from 'lucide-vue-next'
const icons={ShieldCheck,Shield,Circle,Menu,Sun,Moon,LogOut,LayoutDashboard,Users,Bot,Server,Wrench,ScanSearch,Activity,ShieldAlert,FileLock2,UserCheck,ClipboardList,ChartNoAxesCombined,Settings,Bell,UserCircle}
import NotificationCenter from './components/NotificationCenter.vue'
import InvestigationCenter from './components/InvestigationCenter.vue'
import ThreatResponse from './components/ThreatResponse.vue'
import RiskPanel from './components/RiskPanel.vue'
import ChatDock from './components/ChatDock.vue'
import { session, can, logout } from './api'
import { modules, approverModules, operatorModules, title } from './routes'
import { tr, lang, theme, roleLabel, errorText } from './i18n'
const route=useRoute(), router=useRouter(), collapsed=ref(false), mobile=ref(false), error=ref('')
const media=window.matchMedia('(max-width:780px)')
const isMobile=ref(media.matches)
const menuToggle=ref(null)
function syncViewport(event){isMobile.value=event.matches;mobile.value=false}
function closeMenu(){mobile.value=false;menuToggle.value?.focus()}
function menuKey(event){if(event.key==='Escape'&&mobile.value)closeMenu()}
onMounted(()=>{media.addEventListener('change',syncViewport);window.addEventListener('keydown',menuKey)})
onBeforeUnmount(()=>{media.removeEventListener('change',syncViewport);window.removeEventListener('keydown',menuKey)})
const nav=computed(()=> (session.user?.role==='APPROVER'?approverModules:session.user?.role==='OPERATOR'?operatorModules:modules).filter(x=>!x.permissions.length||can(...x.permissions)))
watch(()=>session.user, v=>{if(!v && route.path!=='/login')router.replace('/login')})
watch(()=>route.fullPath,()=>{mobile.value=false;error.value=''})
const signOutBusy=ref(false)
async function signOut(){if(signOutBusy.value)return;signOutBusy.value=true;try{await logout();router.replace('/login')}catch(e){error.value=errorText(e)}finally{signOutBusy.value=false}}
</script>
<template>
 <RouterView v-if="route.path==='/login' || !session.user"/>
 <div v-else class="shell workspace-v2" :class="{collapsed}" :data-module="route.meta.key||'error'">
  <button v-if="mobile" class="mobile-overlay" @click="closeMenu" :aria-label="tr('إغلاق القائمة','Close menu')"></button>
  <aside id="workspace-sidebar" class="sidebar" :class="{mobile}">
   <div class="brand"><div class="logo"><icons.ShieldCheck :size="31" :stroke-width="1.8"/></div><div class="brand-text"><strong>MCP Sentinel</strong><small>{{tr('بوابة الثقة الصفرية','ZERO-TRUST GATEWAY')}}</small></div></div>
   <div class="nav-caption">{{tr('مساحة العمل','WORKSPACE')}}</div>
   <nav :aria-label="tr('مساحة العمل','Workspace')"><RouterLink v-for="m in nav" :key="m.key" :data-nav="m.key" :to="'/'+m.key" :aria-label="tr(m.ar,m.en)" :title="tr(m.ar,m.en)" :class="{selected:route.path==='/'+m.key || route.path.startsWith('/'+m.key+'/')}"><component :is="icons[m.icon] || icons.Circle" :size="19"/><span>{{tr(m.ar,m.en)}}</span></RouterLink></nav>
   <InvestigationCenter v-if="can('audit.read') && can('events.read') && can('calls.read')" :key="session.user.id+':'+session.user.role" @open="mobile=false"/>
   <ThreatResponse v-if="can('events.read')" :key="'response:'+session.user.id+':'+session.user.role" @open="mobile=false"/>
   <RiskPanel v-if="can('calls.read','approvals.review','servers.operate')" :key="session.user.id+':'+session.user.role" @open="mobile=false"/>
   <ChatDock v-if="session.demo && can('agents.manage')" :key="session.user.id" @open="mobile=false"/>
   <div class="sidebar-foot"><icons.Shield :size="16"/><span>{{tr("مساحة عمل أمنية خاصة","Private security workspace")}}</span></div>
  </aside>
  <div class="main">
   <header class="topbar">
    <button ref="menuToggle" class="icon-button menu-toggle" data-action="neutral" @click="isMobile?mobile=!mobile:collapsed=!collapsed" :aria-label="tr('القائمة','Menu')" aria-controls="workspace-sidebar" :aria-expanded="isMobile?mobile:!collapsed"><icons.Menu/></button>
    <div class="breadcrumb"><small class="workspace-label">{{session.user.role==='OPERATOR'?tr('مساحة التشغيل','OPERATIONS WORKSPACE'):session.user.role==='APPROVER'?tr('مساحة مراجعة الطلبات','APPROVAL WORKSPACE'):tr("مركز عمليات الأمن","SECURITY OPERATIONS")}}</small><strong>MCP Sentinel</strong> <span>/</span> {{title(route.meta.key || '')}}</div>
    <div class="top-actions">
     <NotificationCenter :key="session.user.id+':'+session.user.role"/>
     <button data-action="info" @click="lang=lang==='ar'?'en':'ar'">{{lang==='ar'?'EN':'عربي'}}</button>
     <button class="icon-button" data-action="warning" @click="theme=theme==='dark'?'light':'dark'" :aria-label="tr('المظهر','Theme')"><component :is="theme==='dark'?icons.Sun:icons.Moon" :size="18"/></button>
     <RouterLink class="account-link" to="/account"><span class="avatar">{{session.user.display_name?.slice(0,1)}}</span><span><b>{{session.user.display_name}}</b><small dir="ltr" data-testid="signed-in-username">{{session.user.username}}</small><small data-testid="signed-in-role" :data-role="session.user.role">{{roleLabel(session.user.role)}}</small></span></RouterLink>
     <button class="icon-button" data-action="danger" @click="signOut" :disabled="signOutBusy" :aria-label="tr('تسجيل الخروج','Sign out')"><icons.LogOut :size="18"/></button>
    </div>
   </header>
   <main class="content"><div v-if="session.demo" class="demo-banner"><strong>{{tr("بيئة اختبار معزولة","Isolated test environment")}}</strong> · {{tr("سجلات تاريخية اصطناعية + عمليات حقيقية عبر السيرفر. ليست قياسات إنتاجية.","Synthetic historical records plus live API operations. Not production metrics.")}}</div><div v-if="error" class="alert bad">{{error}}</div><RouterView :key="session.user.id+':'+session.user.role+':'+route.fullPath"/></main>
   <footer> MCP Sentinel · {{tr('واجهة مرتبطة بخدمات FastAPI','FastAPI-connected dashboard')}} </footer>
  </div>
 </div>
</template>
