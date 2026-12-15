import { build } from 'vite'
import vue from '@vitejs/plugin-vue'
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
const dest = 'outputs/contest173/'
mkdirSync(dest, { recursive: true })
const result = await build({
  configFile: false, define: { "process.env.NODE_ENV": JSON.stringify("production") },
  plugins: [vue()],
  build: {
    lib: {
      entry: 'competition/planner/entry.ts',
      name: 'CampusMind',
      formats: ['iife'],
    },
    write: false,
    cssCodeSplit: false,
    rollupOptions: { output: { inlineDynamicImports: true } },
  },
})
const a = [result].flat()[0].output
const script = a
  .find((x) => x.type === 'chunk')
  .code.replaceAll('</script', '<\\/script')
const style = a.find((x) => x.fileName.endsWith('.css')).source
const license = readFileSync('node_modules/vue/LICENSE', 'utf8')
writeFileSync(
  dest + 'CampusMind.html',
  '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CampusMind · 行程实验室</title><style>' +
    style +
    '</style><div id="app"></div><script>' +
    script +
    '</script><!--' +
    license +
    '--></html>',
)

