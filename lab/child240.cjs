// Compile nested components in isolated browser suites, preserving synthetic identity.
const fs=require('node:fs')
const {parse,compileScript,compileStyle}=require('vue/compiler-sfc')
module.exports=function children(style, readSource=path=>fs.readFileSync(path,'utf8')){
 return {name:'campus-children',setup(build){
  build.onLoad({filter:/\.vue$/},({path})=>{
   const id='data-v-cm240'+Buffer.from(path.split(/[\\/]/).pop()).toString('hex')
   const {descriptor,errors}=parse(readSource(path),{filename:path})
   if(errors.length)throw errors[0]
   const script=compileScript(descriptor,{id,inlineTemplate:true,genDefaultAs:'Child'})
   for(const block of descriptor.styles){
    const css=compileStyle({filename:path,id,source:block.content,scoped:block.scoped})
    if(css.errors.length)throw css.errors[0]
    style.code+='\n'+css.code
   }
   const code=script.content.replace(/import \{useCampus\} from '(?:\.\.\/services\/|\.\/)store'/,"const useCampus=()=>({user:'fixture',role:'student'})")
   return {loader:'ts',contents:code+"\nChild.__scopeId='"+id+"';export default Child"}
  })
 }}
}
