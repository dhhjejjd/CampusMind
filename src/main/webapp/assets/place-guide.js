const CampusPlaces=[{"name": "体育馆", "x": 42.8082, "y": 19.3705, "id": "tdw-gym"}, {"name": "田径场", "x": 52.6541, "y": 22.7603, "id": "tdw-field"}, {"name": "图书馆总馆", "x": 54.9658, "y": 30.2663, "id": "tdw-library", "photo": "library-main.webp"}, {"name": "讲堂群", "x": 75.9846, "y": 30.569, "id": "tdw-halls"}, {"name": "图书馆东馆", "x": 83.476, "y": 47.5787, "id": "tdw-east", "photo": "library-east.webp"}, {"name": "南教楼", "x": 59.9315, "y": 53.8741, "id": "tdw-south"}];
function campusSearch(question,events,places){
  const query=question.trim(), now=Date.now()/1000;
  const place=places.find(v=>query.includes(v.name))?.name;
  const libraries=!place&&query.includes('图书馆');
  const available=/可报名|有名额|还有名额|有空位|未满/.test(query);
  const waiting=/候补|排队/.test(query);
  const tomorrow=query.includes('明天'), today=!tomorrow&&query.includes('今天');
  const later=/即将|接下来/.test(query);
  const word=query.replace(place||'图书馆','').replace(/有哪些|有什么|帮我|查找|看看|查询|找一找|请问|想看|活动|场次|今天|明天|即将|接下来|还有名额|有名额|有空位|未满|可报名|候补|排队|全校|的|有|在|[？?，。\s]/g,'');
  const day=new Date();if(tomorrow)day.setDate(day.getDate()+1);
  const rows=events.filter(e=> (!place||e.place===place)&&(!libraries||e.place.includes('图书馆'))&&
    (!(today||tomorrow)||new Date(e.starts*1000).toDateString()===day.toDateString())&&
    (!later||e.starts>=now)&&(!waiting||Number(e.waiting)>0)&&
    (!available||(e.registration_state==='open'&&Number(e.booked)+Number(e.offered||0)<Number(e.capacity)))&&
    (!word||e.title.includes(word)||e.place.includes(word))).sort((a,b)=>a.starts-b.starts||a.id-b.id);
  return {place,rows:rows.slice(0,6),summary:rows.length?'匹配 '+rows.length+' 场，按开始时间显示前 '+Math.min(rows.length,6)+' 场。':'当前公开场次中没有符合条件的活动。可以换一个场馆，或去掉时间条件。'};
}
