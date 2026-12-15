(()=>{
 const hash=location.hash.replace(/^#\/?/,'')
 const [name,query]=hash.split('?')
 const routes={catalog:'events',journeys:'events?wallet=1',inbox:'notices',assistant:'chat',chat:'chat',workChat:'chat',accounts:'accounts',audit:'audit',overview:'screen','venue-overview':'map',guide:'guides',wish:'wishes',buddy:'buddies',plan:'schedule',tools:'apps',create:'events?create=1'}
 if(/^(invite|reset)\/[A-Za-z0-9_-]{2,32}\/[A-Za-z0-9_-]{43}$/.test(hash))return location.replace('/#'+hash)
 const match=/^(?:work|event)\/(\d+)$/.exec(name)
 let dest=match?'events?id='+match[1]:Object.hasOwn(routes,name)?routes[name]:'apps'
 if(name.startsWith('campus/')){
  const params=new URLSearchParams(query)
  params.set('venue',decodeURIComponent(name.slice(7)))
  dest='screen?'+params
 }
 location.replace('/#/'+dest)
})()
