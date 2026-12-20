-- 课堂演示样例数据。仅使用唐岛湾校区真实场馆，重复执行不会生成重复活动。
-- 先启动 H2/Tomcat，再通过数据库客户端执行本文件。

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '体育馆 · 羽毛球体验课','体育馆',20,'live','club','gate',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-900,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+3600,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-1800,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='体育馆 · 羽毛球体验课');

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '图书馆总馆 · 馆藏检索工作坊','图书馆总馆',30,'live','club2','gate2',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+7200,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+10800,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+3600,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='图书馆总馆 · 馆藏检索工作坊');

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '讲堂群 · 青年学术讲座','讲堂群',80,'live','club','gate2',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+14400,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+18000,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+10800,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='讲堂群 · 青年学术讲座');

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '田径场 · 校园接力跑','田径场',40,'live','club2','gate',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+21600,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+25200,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+18000,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='田径场 · 校园接力跑');

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '图书馆东馆 · 校园阅读会','图书馆东馆',24,'draft','club','gate',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+86400,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+90000,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())+82800,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='图书馆东馆 · 校园阅读会');

INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds,revision)
SELECT '南教楼 · 能源科普讲座','南教楼',60,'ended','club2','gate2',
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-86400,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-82800,
  DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-90000,300,1
WHERE NOT EXISTS (SELECT 1 FROM events WHERE title='南教楼 · 能源科普讲座');

INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s001','in',0,DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-120,RANDOM_UUID()
FROM events e WHERE e.title='体育馆 · 羽毛球体验课'
  AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s001');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s002','booked',0,0,RANDOM_UUID()
FROM events e WHERE e.title='体育馆 · 羽毛球体验课'
  AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s002');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s003','waiting',0,0,RANDOM_UUID()
FROM events e WHERE e.title='体育馆 · 羽毛球体验课'
  AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s003');

INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s001','booked',0,0,RANDOM_UUID() FROM events e
WHERE e.title='图书馆总馆 · 馆藏检索工作坊'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s001');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s002','booked',0,0,RANDOM_UUID() FROM events e
WHERE e.title='图书馆总馆 · 馆藏检索工作坊'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s002');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s003','booked',0,0,RANDOM_UUID() FROM events e
WHERE e.title='讲堂群 · 青年学术讲座'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s003');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s001','booked',0,0,RANDOM_UUID() FROM events e
WHERE e.title='田径场 · 校园接力跑'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s001');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s002','booked',0,0,RANDOM_UUID() FROM events e
WHERE e.title='图书馆东馆 · 校园阅读会'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s002');
INSERT INTO tickets(event_id,student,state,expires,checked_at,token)
SELECT e.id,'s001','in',0,DATEDIFF('SECOND', DATE '1970-01-01', CURRENT_TIMESTAMP())-85000,RANDOM_UUID()
FROM events e WHERE e.title='南教楼 · 能源科普讲座'
AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student='s001');
