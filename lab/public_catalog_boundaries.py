"""Run only against a disposable catalog-fifteen-fixture started by local_run.py."""
import argparse, datetime as dt, json, pathlib, subprocess, time, urllib.parse, urllib.request, uuid

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('port',type=int)
    ap.add_argument('h2_port',type=int)
    ap.add_argument('h2_jar')
    ap.add_argument('output',type=pathlib.Path)
    args=ap.parse_args()
    jdbc=f'jdbc:h2:tcp://127.0.0.1:{args.h2_port}/./campus;MODE=MySQL;DATABASE_TO_LOWER=TRUE'
    def sql(statement):
        return subprocess.check_output(['java','-cp',args.h2_jar,'org.h2.tools.Shell','-url',jdbc,'-user','sa','-password','','-sql',statement],encoding='utf8',errors='replace')
    assert 'catalog-fifteen-fixture' in sql('CALL DATABASE_PATH()')
    def get(route):
        with urllib.request.urlopen(f'http://127.0.0.1:{args.port}'+route,timeout=15) as r:return json.load(r)
    now=int(time.time());day=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(hour=0,minute=0,second=0,microsecond=0)
    start=int(day.timestamp());ident=uuid.uuid4().hex
    place='boundary-'+ident
    # A registered additional venue deliberately has no coordinates in the six-building map.
    sql(f"INSERT INTO campus_venues VALUES('{ident}','{place}',40,'','open','',1)")
    ranges=[('overnight',start-90,start+90),('ended-at-midnight',start-600,start),('starts-tomorrow',start+86400,start+86600),('QA-'+ident+'-internal',start,start+86400)]
    for label,a,b in ranges:
        result=sql(f"INSERT INTO events(title,place,capacity,phase,starts,ends,deadline) VALUES('{label}','{place}',20,'live',{a},{b},{a})")
        assert 'Error:' not in result,result
    for label,persons in [('overnight',['in','booked']),('QA-'+ident+'-internal',['in'])]:
        for j,status in enumerate(persons):
            ticket=str(uuid.uuid4())
            result=sql(f"INSERT INTO tickets(event_id,student,state,token) SELECT id,'student{j}','{status}','{ticket}' FROM events WHERE title='{label}' AND place='{place}';INSERT INTO entry_history(ticket_id,event_id,venue_name,at_time) SELECT id,event_id,'{place}',{now-5} FROM tickets WHERE token='{ticket}'")
            assert 'Error:' not in result,result
    q=urllib.parse.urlencode(dict(period='today',metric='arrived',place=place))
    rows=get('/board-metrics.jsp?'+q)['rows'];assert [(r['title'],r['arrived'],r['booked']) for r in rows]==[('overnight',1,2)],rows
    data=get('/api/board');observed=[r for r in data['entries'] if r['venue_name']==place];assert len(observed)==1 and observed[0]['n']==1
    assert sum(r['n'] for r in data['trend'])==1
    assert len([r for r in data['events'] if r['place']==place])==3
    result={'environment':'disposable Tomcat + H2, synthetic fixture','date':day.date().isoformat(),'overlapsMidnightIncluded':True,'endsAtMidnightExcluded':True,'startsTomorrowExcluded':True,'unmappedVenueIncluded':True,'validArrivals':1,'excludedTestArrival':1,'ignoredHistoryWithoutValidTicket':1,'confirmedTickets':2}
    args.output.write_text(json.dumps(result,indent=2),encoding='utf8')
    print('Boundary, unmapped venue, positive attendance, invalid history and QA exclusions passed.')
if __name__=='__main__':main()
