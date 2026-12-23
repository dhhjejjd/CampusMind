/** A suggestion alone does not redirect ordinary conversation. */
export function helpHandoff(value:string) {
  const text=value.trim()
  const command=/^(?:学习求助|转为求助草稿|帮我找同学讲解)(?:[：:\s]+|$)/u
  if(command.test(text))return {explicit:true,text:text.replace(command,'').trim()}
  if(/(?:没听懂|没想通|学不会|不理解|题怎么做|弄不懂|不会做|找人讲|跟不上)/u.test(text))
    return {explicit:false,text}
  return null
}
