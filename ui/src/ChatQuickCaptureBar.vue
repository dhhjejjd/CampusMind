<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { ImagePlus, ShieldCheck } from 'lucide-vue-next'

const props = defineProps<{ busy: boolean }>()
const emit = defineEmits<{ capture: [file: File] }>()

const fileInput = ref<HTMLInputElement>()
const SUPPORTED = new Set(['image/png', 'image/jpeg', 'image/webp'])

function openPicker() {
  if (!props.busy) fileInput.value?.click()
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || props.busy) return
  emit('capture', file)
}

function onWindowPaste(event: ClipboardEvent) {
  if (props.busy) return
  const items = event.clipboardData?.items
  if (!items) return
  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    if (item.kind === 'file' && SUPPORTED.has(item.type)) {
      const file = item.getAsFile()
      if (file) {
        event.preventDefault()
        emit('capture', file)
        return
      }
    }
  }
}

onMounted(() => window.addEventListener('paste', onWindowPaste))
onBeforeUnmount(() => window.removeEventListener('paste', onWindowPaste))
</script>

<template>
  <div class="quick-capture-bar" aria-label="群通知截图快捷入口">
    <div class="quick-capture-copy">
      <ImagePlus :size="15" aria-hidden="true" />
      <span>粘贴 / 上传群通知截图，一键拆解待办与预约</span>
      <small class="quick-capture-tag">
        <ShieldCheck :size="12" aria-hidden="true" />
        <span>本地离线去 EXIF · 零落库预览</span>
      </small>
    </div>
    <input
      ref="fileInput"
      type="file"
      accept="image/png,image/jpeg,image/webp"
      hidden
      @change="onFileChange"
    />
    <button type="button" class="quick-capture-btn" :disabled="busy" @click="openPicker">
      上传群通知截图
    </button>
  </div>
</template>

<style scoped>
.quick-capture-bar{display:flex;align-items:center;justify-content:space-between;gap:8px 10px;flex-wrap:wrap;min-width:0;margin:0 0 8px;padding:7px 10px;border-radius:10px;border:1px dashed var(--el-color-primary-light-5);background:var(--el-color-primary-light-9);font-size:12.5px;overflow-wrap:anywhere}
.quick-capture-copy{flex:1 1 220px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;color:var(--el-color-primary-dark-2);font-weight:600;line-height:1.45}
.quick-capture-tag{display:inline-flex;align-items:center;gap:3px;padding:1px 7px;border-radius:999px;background:var(--el-color-success-light-9);border:1px solid var(--el-color-success-light-7);color:var(--el-color-success-dark-2);font-size:11px;font-weight:600}
.quick-capture-btn{flex:none;min-height:36px;padding:0 11px;border-radius:8px;border:1px solid var(--el-color-primary-light-5);background:var(--surface,var(--el-bg-color));color:var(--el-color-primary-dark-2);font:inherit;font-size:12.5px;font-weight:600;cursor:pointer}
.quick-capture-btn:disabled{opacity:.6;cursor:default}
@media(max-width:640px){.quick-capture-btn{min-height:44px}}
</style>
