type Preferences = {interest:string;gap:number;paused:boolean;quiet:boolean}
type Scope = {uid:string;sync:boolean}
export type Undo = Scope & {before:Preferences;after:Preferences;until:number}
export function snapshot({interest,gap,paused,quiet}:Preferences) {
  return {interest,gap,paused,quiet}
}
export function rememberEdit(scope:Scope, before:Preferences, after:Preferences, now:number):Undo|null {
  if (!scope.uid || JSON.stringify(snapshot(before))===JSON.stringify(snapshot(after))) return null
  return {...scope,before:snapshot(before),after:snapshot(after),until:now+30000}
}
export function recoverEdit(edit:Undo|null,scope:Scope,current:Preferences,now:number) {
  if (!edit || edit.uid!==scope.uid || edit.sync!==scope.sync || now>=edit.until) return null
  return JSON.stringify(snapshot(current))===JSON.stringify(edit.after)?snapshot(edit.before):null
}
