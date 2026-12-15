(function(root){
  const defaults={schemaVersion:1,featuredEventIds:[],media:{},eventMedia:{},venues:[],schedule:{warnOnOverlap:true,includeOffered:true}};
  function parse(raw){
    if(!raw || raw.schemaVersion!==1)throw Error('不支持的展示配置版本');
    if(!Array.isArray(raw.venues||[])||!Array.isArray(raw.featuredEventIds||[])||(raw.featuredEventIds||[]).some(id=>!Number.isSafeInteger(id)))throw Error('场馆与推荐列表格式错误');
    if(Object.values(raw.schedule||{}).some(v=>typeof v!=='boolean'))throw Error('提醒规则必须是布尔值');
    const media={};
    for(const [key,value] of Object.entries(raw.media||{})){
      if(!value || !/^[\w.-]+\.(webp|png|jpe?g)$/i.test(value.file)||!/^https:\/\//.test(value.source)||!value.credit)throw Error('摄影素材配置不完整');
      media[key]={...value};
    }
    const venues=raw.venues||[],names=new Set();
    for(const v of venues){
      if(!v.name||names.has(v.name))throw Error('场馆名称为空或重复');
      names.add(v.name);
      if((v.x!=null||v.y!=null)&&![v.x,v.y].every(n=>Number.isFinite(n)&&n>=0&&n<=100))throw Error('场馆坐标须为 0–100 的百分比');
    }
    for(const k of [...[raw.heroMedia].filter(Boolean),...Object.values(raw.eventMedia||{}),...venues.map(v=>v.media).filter(Boolean)])if(!Object.hasOwn(media,k))throw Error('未定义的素材 '+k);
    return {...defaults,...raw,venues,media,schedule:{...defaults.schedule,...raw.schedule}};
  }
  function asset(c,e){const key=c.eventMedia[e.id]??c.venues.find(v=>v.name===e.place)?.media;return c.media[key]||null}
  function conflicts(c,target,events,mine){
    if(!target||!c.schedule.warnOnOverlap)return [];
    return events.filter(e=>{const state=mine[e.id]?.state;return e.id!==target.id && e.phase==='live' &&
      (state==='booked'||state==='in'||(state==='offered'&&c.schedule.includeOffered)) &&
      e.starts<target.ends && target.starts<e.ends}).sort((a,b)=>a.starts-b.starts||a.id-b.id);
  }
  const api={defaults,parse,asset,conflicts};root.CampusCatalog=api;
  if(typeof module!=='undefined')module.exports=api;
})(globalThis);
