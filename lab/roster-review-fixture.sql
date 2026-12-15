-- Run once on an isolated H2 test database only. This creates 35 synthetic ticket records.
INSERT INTO events(title,place,capacity,phase) VALUES('校园开放日 · 名单验收','图书馆总馆',40,'live');
INSERT INTO tickets(event_id,student,state,expires,token) SELECT (SELECT id FROM events WHERE title='校园开放日 · 名单验收'), CONCAT('demo',LPAD(CAST(x AS VARCHAR),2,'0')), CASE WHEN x<=24 THEN 'booked' WHEN x<=32 THEN 'in' WHEN x<=34 THEN 'waiting' ELSE 'offered' END, 4102444800,RANDOM_UUID() FROM SYSTEM_RANGE(1,35) AS seq(x);

