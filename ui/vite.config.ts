import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'
import { readFileSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs'
const root = resolve(__dirname),
  web = resolve(root, '../src/main/webapp')
// The built UI is same-origin. A backend is only needed for the Vite dev
// proxy and is supplied by the environment for portable deployments.
const backend = process.env.CAMPUS_UI_BACKEND || process.env.CAMPUS_BACKEND_URL
export default defineConfig(({ command }) => ({
  root,
  base: command === 'build' ? '/ui-dist/' : '/',
  plugins: [
    {
      // Load route-only controls synchronously with their page and styles.
      // Legacy Options API controls remain registered globally in main.ts.
      name: 'campus-route-controls',
      enforce: 'pre',
      transform(source,id) {
        if(!id.endsWith('.vue')||!source.includes('<el-'))return
        const lazy = new Set('alert checkbox-group collapse collapse-item date-picker dropdown dropdown-item dropdown-menu form form-item input-number tab-pane tabs tag divider option progress radio-button radio-group result select step steps switch table table-column'.split(' '))
        const tags = Array.from(new Set(Array.from(source.matchAll(/<el-([\w-]+)(?=\s|\/?>)/g),m=>m[1])))
          .filter(t=>lazy.has(t))
        if(!tags.length)return
        if(id.endsWith('/services/CampusPlan.vue') && tags.every(t=>t==='date-picker') && source.includes('ElDatePicker,ElTimePicker}'))return
        const names=tags.map(t=>'El'+t.split('-').map(k=>k.charAt(0).toUpperCase()+k.slice(1)).join(''))
        const inject=["import { "+names.join(',')+" } from 'element-plus'",
          ...tags.map(t=>"import 'element-plus/es/components/"+t+"/style/css'")].join('\n')
        const setup=/<script\s+setup[^>]*>/
        if (!setup.test(source))this.error('Register non-setup Element controls in main.ts: '+id)
        return source.replace(setup,m=>m+'\n'+inject+'\n')
      }
    },
    {
      name: 'responsive-artwork',
      enforce: 'pre',
      transform(source,id) {
        if(!id.endsWith('/shore.css')&&!id.endsWith('/PersonalCard.vue'))return
        const rewritten=source.replace(
          /((?:(?:\.\.\/)+|\.\/|\/)(?:assets\/)?images\/)(guide|bay)\.webp/g,
          '$1$2-217.webp',
        )
        if(/\b(?:guide|bay)\.webp\b/.test(rewritten))this.error('Unconverted responsive artwork: '+id)
        return rewritten
      }
    },
    vue({ template: { transformAssetUrls: { includeAbsolute: false } } }),
    {
      name: 'war-entry',
      closeBundle() {
        if(command!=='build')return
        const ocr=resolve(web,'ui-dist/ocr')
        mkdirSync(ocr,{recursive:true})
        for(const name of ['tesseract.js/dist/worker.min.js','tesseract.js-core/tesseract-core-lstm.wasm.js','@tesseract.js-data/chi_sim/4.0.0_best_int/chi_sim.traineddata.gz']){
          copyFileSync(resolve(root,'../node_modules',name),resolve(ocr,name.split('/').pop()!))
        }
        const entry=readFileSync(resolve(web,'ui-dist/index.html'),'utf8')
        const ui=entry.match(/src="\/ui-dist\/assets\/(index-[\w-]+\.js)"/)?.[1]
        const build=readFileSync(resolve(root,'release.properties'),'utf8').trim()
        if(!ui||!/^build=[\w.-]+$/.test(build))throw Error('Invalid UI release entry')
        mkdirSync(resolve(web,'WEB-INF'),{recursive:true})
        // The servlet container can advertise a legacy charset. The UTF-8 BOM
        // also protects classic scripts that inherit the document encoding.
        const html='\uFEFF'+entry.replace(/^\uFEFF/,'')
        writeFileSync(resolve(web,'ui-dist/index.html'),html)
        writeFileSync(resolve(web,'index.html'),html)
        writeFileSync(resolve(web,'WEB-INF/release.properties'),build+'\nui='+ui+'\n')
      },
    },
  ],
  build: {
    outDir: resolve(web, 'ui-dist'),
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks: {
          framework: ['vue', 'pinia', 'vue-router'],
          charts: [
            'echarts/core',
            'echarts/charts',
            'echarts/components',
            'echarts/renderers',
          ],
        },
      },
    },
  },
  server: {
    host: process.env.CAMPUS_UI_HOST || '0.0.0.0',
    ...(backend ? { proxy: Object.fromEntries(
      [
        '/api/',
        '/ai/',
        '/assets/',
        '/classic.html',
        '/vue.js',
        '/scan.js',
        '/echarts.js',
        '/display.html',
        '/room-screen.html',
        '^/.*\\.jsp',
        '/live',
      ].map((k) => [k, { target: backend, ws: k === '/live' }]),
    ) } : {}),
  },
}))
