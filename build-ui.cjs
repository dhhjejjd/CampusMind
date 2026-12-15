const fs=require('node:fs'),path=require('node:path'),esbuild=require('esbuild');
const out=path.join(__dirname,'src/main/webapp');
for(const [src,name] of [['vue/dist/vue.global.prod.js','vue.js'],['echarts/dist/echarts.min.js','echarts.js']])fs.copyFileSync(require.resolve(src),path.join(out,name));
esbuild.buildSync({stdin:{contents:"import qr from 'qrcode';import decode from 'jsqr';window.ticketQR=qr;window.decodeQR=decode;",resolveDir:__dirname},bundle:true,minify:true,outfile:path.join(out,'scan.js')});

for (const [source, dest] of [['index.full.min.js','element.js'],['index.css','element.css'],['locale/zh-cn.min.js','element-zh-cn.js']]) {
  fs.copyFileSync(require.resolve('element-plus/dist/'+source),path.join(out,'assets',dest));
}

// Shared, lazily loaded renderer used by the workbench and the standalone screens.
const twinBuild=esbuild.buildSync({
 metafile:true,entryPoints:{panel:'ui/twin/panel.js'},outdir:path.join(out,'assets/twin'),
 bundle:true,splitting:true,format:'esm',minify:true,chunkNames:'chunks/[name]-[hash]',target:'es2020'
});
const currentChunks=new Set(Object.keys(twinBuild.metafile.outputs).map(f=>path.resolve(f)));
const chunkDir=path.join(out,'assets/twin/chunks');
for (const name of fs.readdirSync(chunkDir)){
  const f=path.join(chunkDir,name);
  if(/^(?:engine|chunk)-[A-Z0-9]+\.js$/.test(name)&&!currentChunks.has(f))fs.unlinkSync(f);
}
const codecs=path.join(path.dirname(require.resolve('three')),'../examples/jsm/libs');
for(const [folder,src] of [['draco','draco/gltf'],['basis','basis']]){
 const target=path.join(out,'assets/twin-codecs',folder);
 fs.mkdirSync(target,{recursive:true});
 for(const file of fs.readdirSync(path.join(codecs,src)).filter(n=>/\.(?:js|wasm)$/.test(n)&&!n.includes('encoder')))fs.copyFileSync(path.join(codecs,src,file),path.join(target,file));
}
