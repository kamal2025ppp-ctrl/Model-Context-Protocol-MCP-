<script setup>
import { useRoute } from 'vue-router'
import { tr } from '../i18n'
import { home } from '../routes'
const route=useRoute()
</script><template><div class="panel empty"><h1>{{route.meta.status}}</h1><p>{{route.meta.status===403?tr('لا تمتلك الصلاحية','Access denied'):tr('الصفحة غير موجودة','Page not found')}}</p><RouterLink :to="'/'+home()">{{tr('العودة','Return to workspace')}}</RouterLink></div></template>
