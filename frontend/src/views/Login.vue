<script setup>
import { ref } from 'vue'
import { ShieldCheck, LockKeyhole, Eye, EyeOff, Sun, Moon, UserRound, ArrowRight, LogIn, Shield, Activity, FileCheck2, Server, Bot, Languages, LoaderCircle } from 'lucide-vue-next'
import { login,logout,session } from '../api'
import { tr,lang,theme,errorText,roleLabel } from '../i18n'
import { useRouter } from 'vue-router'
import { home } from '../routes'
const username=ref(''),password=ref(''),show=ref(false),busy=ref(false),error=ref('')
const router=useRouter()
async function submit(){if(busy.value||session.user)return;busy.value=true;error.value='';try{await login(username.value,password.value);password.value='';await router.replace('/'+home())}catch(e){error.value=e.code==='SESSION_IDENTITY_MISMATCH'?tr('لم تتطابق هوية الجلسة. أعد تسجيل الدخول.','Session identity mismatch. Sign in again.'):e.status===401?tr('بيانات الدخول غير صحيحة','Invalid credentials'):errorText(e)}finally{busy.value=false}}
async function switchAccount(){if(busy.value)return;busy.value=true;error.value='';try{await logout();username.value='';password.value='';show.value=false}catch(e){error.value=errorText(e)}finally{busy.value=false}}
</script>
<template>
 <main class="login-page login-v2">
  <header class="login-top">
   <div class="login-brand"><div class="login-mark"><ShieldCheck :size="27" :stroke-width="1.7"/></div><div><strong>MCP Sentinel</strong><small>{{tr('بوابة الثقة الصفرية','ZERO-TRUST GATEWAY')}}</small></div></div>
   <div class="login-controls"><button type="button" data-action="neutral" @click="lang=lang==='ar'?'en':'ar'"><Languages :size="17"/>{{lang==='ar'?'EN':'عربي'}}</button><button type="button" data-action="neutral" @click="theme=theme==='dark'?'light':'dark'" :aria-label="tr('المظهر','Theme')"><component :is="theme==='dark'?Sun:Moon" :size="19"/></button></div>
  </header>
  <div class="login-layout">
   <section class="login-hero">
    <div class="login-kicker"><span></span>{{tr('منصة أمن المؤسسات','ENTERPRISE SECURITY PLATFORM')}}</div>
    <h1>{{tr('الثقة تبدأ','Trust starts')}}<br/><em>{{tr('بالتحقق.','with verification.')}}</em></h1>
    <p>{{tr('راقب استدعاءات أدوات الذكاء الاصطناعي، وطبّق سياسات الوصول، واحتفظ بسجل واضح لكل قرار أمني.','Monitor AI tool calls, enforce access policies and maintain a clear record of security decisions.')}}</p>
    <div class="login-flow" aria-label="MCP Gateway">
     <div class="login-flow-node"><Bot :size="24"/><strong>{{tr('وكيل الذكاء الاصطناعي','AI agent')}}</strong></div><ArrowRight class="direction-arrow login-flow-arrow" :size="20"/>
     <div class="login-flow-node sentinel"><ShieldCheck :size="27"/><strong>Sentinel</strong></div><ArrowRight class="direction-arrow login-flow-arrow" :size="20"/>
     <div class="login-flow-node"><Server :size="24"/><strong>{{tr('خوادم MCP','MCP servers')}}</strong></div>
    </div>
    <div class="login-capabilities"><span><Shield :size="17"/>{{tr('سياسات الوصول','Access policies')}}</span><span><Activity :size="17"/>{{tr('مراقبة العمليات','Activity monitoring')}}</span><span><FileCheck2 :size="17"/>{{tr('التدقيق والموافقات','Audit & approval')}}</span></div>
   </section>
   <section class="login-card panel" aria-labelledby="login-title">
    <div class="login-card-top"><div class="login-lock"><LockKeyhole :size="25" :stroke-width="1.8"/></div><span class="login-private"><ShieldCheck :size="15"/>{{tr('وصول محمي','Protected access')}}</span></div>
    <div><h2 id="login-title">{{tr('تسجيل الدخول','Sign in')}}</h2><p class="muted">{{tr('ادخل إلى مساحة العمل المخصصة لدورك.','Access the workspace assigned to your role.')}}</p></div>
    <div v-if="session.demo" class="demo-banner">{{tr('بيئة اختبار محلية — استخدم حسابات الاختبار','Local demo — use the demo accounts')}}</div>
    <div v-if="session.user" class="active-session-card">
     <p>{{tr('توجد جلسة نشطة باسم:','Currently signed in as:')}}</p><strong dir="ltr" data-testid="active-username">{{session.user.username}}</strong><small>{{roleLabel(session.user.role)}}</small>
     <button type="button" data-action="success" :disabled="busy" @click="router.replace('/'+home())"><ArrowRight class="direction-arrow" :size="17"/>{{tr('متابعة إلى حسابي','Continue to my workspace')}}</button>
     <button type="button" data-action="neutral" :disabled="busy" @click="switchAccount">{{tr('تسجيل الخروج وتبديل الحساب','Sign out and switch account')}}</button>
     <div v-if="error" class="alert bad" role="alert">{{error}}</div>
    </div>
    <form v-else @submit.prevent="submit">
     <label>{{tr('اسم المستخدم','Username')}}<div class="login-field"><UserRound :size="19" aria-hidden="true"/><input v-model="username" dir="ltr" autocomplete="username" required maxlength="64" :disabled="busy" data-testid="username" :placeholder="tr('أدخل اسم المستخدم','Enter username')"></div></label>
     <label>{{tr('كلمة المرور','Password')}}<div class="login-field"><LockKeyhole :size="19" aria-hidden="true"/><input v-model="password" dir="ltr" :type="show?'text':'password'" autocomplete="current-password" required maxlength="128" :disabled="busy" data-testid="password" :placeholder="tr('أدخل كلمة المرور','Enter password')"><button type="button" class="login-eye" :aria-pressed="show" @click="show=!show" :aria-label="tr('إظهار أو إخفاء كلمة المرور','Show or hide password')"><component :is="show?EyeOff:Eye" :size="18"/></button></div></label>
     <div v-if="error" class="alert bad" role="alert">{{error}}</div>
     <button class="primary full login-submit" data-action="success" :aria-busy="busy" :disabled="busy" type="submit"><LoaderCircle v-if="busy" class="button-spinner" :size="19"/><LogIn v-else :size="19"/>{{busy?tr('جار التحقق…','Signing in…'):tr('دخول آمن','Secure sign in')}}</button>
    </form>
    <div class="login-card-footer"><ShieldCheck :size="16"/><p>{{tr('يتم التحقق من هويتك وصلاحياتك عبر الخادم.','Your identity and permissions are verified by the server.')}}</p></div>
   </section>
  </div>
  <footer class="login-bottom"><span>© MCP Sentinel</span><span>{{tr('بيئة عمل أمنية خاصة','Private security workspace')}}</span></footer>
 </main>
</template>
