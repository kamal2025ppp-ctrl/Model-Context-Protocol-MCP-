<script setup>
import { ref } from 'vue'
import { ShieldCheck, LockKeyhole, Eye, EyeOff, Sun, Moon } from 'lucide-vue-next'
import { login,session } from '../api'
import { tr,lang,theme } from '../i18n'
import { useRouter } from 'vue-router'
import { home } from '../routes'
const username=ref(''),password=ref(''),show=ref(false),busy=ref(false),error=ref('')
const router=useRouter()
async function submit(){busy.value=true;error.value='';try{await login(username.value,password.value);password.value='';router.replace('/'+home())}catch(e){error.value=e.status===401?tr('بيانات الدخول غير صحيحة','Invalid credentials'):e.message}finally{busy.value=false}}
</script>
<template>
 <div class="login-page"><div class="login-controls"><button data-action="info" @click="lang=lang==='ar'?'en':'ar'">{{lang==='ar'?'EN':'عربي'}}</button><button data-action="warning" @click="theme=theme==='dark'?'light':'dark'" :aria-label="tr('المظهر','Theme')"><component :is="theme==='dark'?Sun:Moon" :size="18"/></button></div>
 <section class="login-hero"><div class="logo large"><ShieldCheck :size="45"/></div><div class="eyebrow">{{tr("منصة أمن المؤسسات","ENTERPRISE SECURITY")}}</div><h1>MCP Sentinel</h1><p>{{tr('بوابة أمنية لحماية استدعاءات أدوات الذكاء الاصطناعي','Secure the tools behind your AI agents.')}}</p><div class="architecture"><span>AI Agent</span><span class="wire"></span><strong>Sentinel</strong><span class="wire"></span><span>MCP Tools</span></div><div class="login-features">Authentication · OPA · Audit · Human Approval</div></section>
 <section class="login-card panel"><LockKeyhole :size="26" class="accent"/><h2>{{tr('تسجيل الدخول','Sign in')}}</h2><p class="muted">{{tr('للمستخدمين المصرح لهم فقط','Authorized operators only')}}</p><div v-if="session.demo" class="demo-banner">{{tr("بيئة اختبار محلية — استخدم حسابات الاختبار","Local demo — use the demo accounts")}}</div><form @submit.prevent="submit"><label>{{tr('اسم المستخدم','Username')}}<input v-model="username" autocomplete="username" required maxlength="64" data-testid="username"></label><label>{{tr('كلمة المرور','Password')}}<div class="input-group"><input v-model="password" :type="show?'text':'password'" autocomplete="current-password" required maxlength="128" data-testid="password"><button type="button" data-action="neutral" :aria-pressed="show" @click="show=!show" aria-label="Show or hide password"><component :is="show?EyeOff:Eye" :size="18"/></button></div></label><div v-if="error" class="alert bad" role="alert">{{error}}</div><button class="primary full" data-action="success" :aria-busy="busy" :disabled="busy" type="submit">{{busy?tr('جار التحقق…','Signing in…'):tr('دخول آمن','Secure sign in')}}</button></form><p class="tiny muted">{{tr('تتم المصادقة عبر السيرفر الحقيقي.','Authentication is handled by the live server.')}}</p></section></div>
</template>
