import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'
import { readFileSync, writeFileSync, mkdirSync, copyFileSync } from 'node:fs'
const root = resolve(__dirname),
  web = resolve(root, '../src/main/webapp')
const backend = process.env.CAMPUS_UI_BACKEND || 'http://127.0.0.1:18088'
export default defineConfig(({ command }) => ({
  root,
  base: command === 'build' ? '/ui-dist/' : '/',
  plugins: [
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
    host: '127.0.0.1',
    proxy: Object.fromEntries(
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
    ),
  },
}))
