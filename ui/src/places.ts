export const themes=['羽毛球','讲座','阅读','摄影','音乐','志愿','运动','能源','检索','科技','社团','校园']
export function topic(title:string){
 const i=[/羽毛球/,/青年学术|论坛|讲座(?!.*能源)/,/阅读|读书|文学|共读|旧书/,/摄影|影像|展览/,/音乐|乐队|演出/,/志愿|公益|环保/,/接力|跑|体育|田径|运动/,/能源|风力/,/检索|馆藏/,/科技|编程|机械|机器人|科创/,/招新|社团/].findIndex(r=>r.test(title))
 return title.includes('能源')?7:i<0?11:i
}
export function shanghai(t:number){
 return new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
}
