-- Run after seed_campus.py. The calendar lock serializes concurrent imports.
SET NAMES utf8mb4;
START TRANSACTION;
SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE;
SET @dataset='venue-showcase-v1';
SET @fresh=NOT EXISTS(SELECT 1 FROM dataset_events WHERE dataset=@dataset);
SET @start=GREATEST(UNIX_TIMESTAMP()+86400,COALESCE((SELECT MAX(ends)+3600 FROM events WHERE place='图书馆东馆' AND phase='live'),0));
INSERT INTO events(title,place,capacity,phase,owner,gate_user,starts,ends,deadline,offer_seconds)
SELECT '东馆阅读会 · 候补递补体验',name,2,'live','club','gate',@start,@start+3600,@start,900
FROM campus_venues WHERE id='tdw-east' AND name='图书馆东馆' AND @fresh;
SET @fresh=(@fresh AND ROW_COUNT()=1);
SET @event=LAST_INSERT_ID();
INSERT INTO dataset_events SELECT @dataset,@event WHERE @fresh;
INSERT INTO tickets(event_id,student,state,token,expires)
SELECT @event,'s001','offered',UUID(),@start WHERE @fresh UNION ALL
SELECT @event,'s002','booked',UUID(),0 WHERE @fresh UNION ALL
SELECT @event,'s003','waiting',UUID(),0 WHERE @fresh;
COMMIT;
