import { createApp } from 'vue'
import App from './App.vue'
import router from './routes'
import { restoreSession } from './api'
import './style.css'
await restoreSession()
createApp(App).use(router).mount('#app')
