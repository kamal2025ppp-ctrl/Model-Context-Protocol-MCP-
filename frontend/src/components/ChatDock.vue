<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { MessageSquareText, Minimize2, Maximize2, Minus } from 'lucide-vue-next'
import { tr } from '../i18n'

const emit = defineEmits(['open'])
const panel = ref(null)
const frame = ref(null)
const loaded = ref(false)
const expanded = ref(false)
const title = computed(() => tr('محادثة الوكلاء', 'Agent chat'))

async function openChat() {
  emit('open')
  loaded.value = true
  await nextTick()
  panel.value?.showModal()
}
function onMessage(event) {
  if (event.origin === location.origin && event.source === frame.value?.contentWindow &&
      event.data === 'sentinel:minimize') panel.value?.close()
}
onMounted(() => window.addEventListener('message', onMessage))
onBeforeUnmount(() => window.removeEventListener('message', onMessage))
</script>

<template>
  <button class="chat-entry" data-testid="chat-menu" :aria-label="title" :title="title"
          aria-haspopup="dialog" @click="openChat">
    <MessageSquareText :size="19"/><span>{{ title }}</span>
  </button>
  <Teleport to="body">
    <button class="chat-bubble" data-testid="chat-bubble" :aria-label="title" :title="title"
            aria-haspopup="dialog" @click="openChat">
      <MessageSquareText :size="23"/>
    </button>
    <dialog ref="panel" class="chat-panel" :class="{ expanded }" :aria-label="title"
            @click.self="panel.close()">
      <div class="chat-heading">
        <MessageSquareText :size="19"/><strong>{{ title }}</strong>
        <button class="resize-chat" :aria-label="expanded ? tr('استعادة الحجم','Restore size') : tr('توسيع','Expand')"
                @click="expanded=!expanded">
          <component :is="expanded ? Minimize2 : Maximize2" :size="17"/>
        </button>
        <button data-testid="minimize-chat" :aria-label="tr('تصغير المحادثة','Minimize chat')" @click="panel.close()">
          <Minus :size="20"/>
        </button>
      </div>
      <iframe v-if="loaded" ref="frame" src="/ui/chat/?dashboard=1" :title="title"/>
    </dialog>
  </Teleport>
</template>

<style scoped>
.chat-entry,.chat-bubble,.chat-heading,.chat-heading button{display:flex;align-items:center;justify-content:center;gap:10px;font:600 14px Arial,sans-serif}
.chat-entry{margin:6px 0;flex:none;min-height:40px;background:var(--surface2);color:var(--ui-green);border:1px solid var(--line);border-radius:10px;cursor:pointer}
:global(.collapsed) .chat-entry span{display:none}
.chat-bubble{position:fixed;inset-inline-end:20px;bottom:20px;z-index:12;width:50px;height:50px;border-radius:50%;background:#88dfc1;border:1px solid #b9efdc;color:#10251f;box-shadow:0 5px 20px #0004;cursor:pointer}
.chat-bubble:hover{background:#acf1d9}
.chat-panel{position:fixed;inset: auto;inset-inline-end:16px;bottom:16px;margin:0;padding:0;border:1px solid #3b4848;border-radius:17px;background:#111517;color:#ecf5f2;width:min(580px,calc(100vw - 32px));height:min(780px,calc(100dvh - 32px));max-width:none;max-height:none;overflow:hidden}
.chat-panel::backdrop{background:#05090d55}
.chat-panel.expanded{width:calc(100vw - 32px);height:calc(100dvh - 32px)}
.chat-heading{height:48px;background:#1b2426;padding:0 14px;color:#86dec0}
.chat-heading strong{margin-inline-end:auto;color:#eef4f3}
.chat-heading button{background:none;border:none;color:inherit;cursor:pointer;width:32px;height:32px;border-radius:7px}
.chat-heading button:hover{background:#344444}
iframe{display:block;width:100%;height:calc(100% - 48px);border:none}
@media(max-width:620px){
 .chat-panel,.chat-panel.expanded{inset:0;width:100vw;height:100dvh;border:0;border-radius:0}
 .chat-heading .resize-chat{display:none}
 .chat-bubble{bottom:12px;inset-inline-end:12px;width:44px;height:44px}
}
</style>
