<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
const props = defineProps<{ busy?: boolean }>(),
  emit = defineEmits<{ capture: [Blob] }>(),
  video = ref<HTMLVideoElement>(),
  error = ref(''),
  ready = ref(false)
let stream: MediaStream | undefined,
  alive = true
async function start() {
  try {
    error.value = ''
    const media = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user' },
      audio: false,
    })
    if (!alive) {
      media.getTracks().forEach((t) => t.stop())
      return
    }
    stream = media
    video.value!.srcObject = media
  } catch {
    error.value = '无法打开摄像头。请检查浏览器权限并关闭其他正在用相机的应用。'
  }
}
function take() {
  if (!ready.value || props.busy) return
  const v = video.value!,
    canvas = document.createElement('canvas')
  canvas.width = Math.min(960, v.videoWidth)
  canvas.height = (v.videoHeight * canvas.width) / v.videoWidth
  canvas.getContext('2d')!.drawImage(v, 0, 0, canvas.width, canvas.height)
  canvas.toBlob(
    (b) => {
      if (b && alive) emit('capture', b)
    },
    'image/jpeg',
    0.9,
  )
}
onMounted(start)
onBeforeUnmount(() => {
  alive = false
  stream?.getTracks().forEach((t) => t.stop())
})
</script>
<template>
  <video
    ref="video"
    class="camera"
    autoplay
    muted
    playsinline
    @loadeddata="ready = true"
  /><el-alert v-if="error" :title="error" type="warning" /><el-button
    v-if="error"
    @click="start"
    >重新连接</el-button
  ><el-button
    v-else
    type="primary"
    :disabled="!ready"
    :loading="busy"
    @click="take"
    >拍摄并提交</el-button
  >
</template>
