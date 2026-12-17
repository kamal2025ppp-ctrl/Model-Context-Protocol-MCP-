import { createApp } from 'vue'
import App from './App.vue'
import router from './routes'
import { restoreSession, watchBrowserSession } from './api'
import './style.css'
import './workspace.css'
restoreSession().finally(() => {watchBrowserSession();createApp(App).use(router).mount('#app')})
