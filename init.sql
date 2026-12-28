SET NAMES utf8mb4;
CREATE DATABASE campus CHARACTER SET utf8mb4;
USE campus;
CREATE TABLE events(id INT PRIMARY KEY AUTO_INCREMENT,title VARCHAR(160) NOT NULL,place VARCHAR(120) NOT NULL,capacity INT NOT NULL,phase VARCHAR(16) NOT NULL DEFAULT 'draft',owner VARCHAR(32) NOT NULL DEFAULT 'club', gate_user VARCHAR(32) NOT NULL DEFAULT 'gate', starts BIGINT NOT NULL DEFAULT 2082758400, ends BIGINT NOT NULL DEFAULT 2082765600, deadline BIGINT NOT NULL DEFAULT 2082758400, offer_seconds INT NOT NULL DEFAULT 0, revision INT NOT NULL DEFAULT 1);
CREATE TABLE tickets(id BIGINT PRIMARY KEY AUTO_INCREMENT,event_id INT NOT NULL,student VARCHAR(64) NOT NULL,state VARCHAR(16) NOT NULL,expires BIGINT NOT NULL DEFAULT 0, checked_at BIGINT NOT NULL DEFAULT 0, token CHAR(36) NOT NULL UNIQUE,UNIQUE(event_id,student),FOREIGN KEY(event_id) REFERENCES events(id));
CREATE TABLE outbox(id BIGINT PRIMARY KEY AUTO_INCREMENT,event_id INT NOT NULL,action VARCHAR(32) NOT NULL,sent BOOLEAN NOT NULL DEFAULT 0,INDEX(sent,id));
INSERT INTO events(title,place,capacity,phase) VALUES('天文科普讲座','南教楼',2,'live'),('校园影像工作坊','图书馆东馆',30,'draft');
CREATE TABLE calendar_lock(id INT PRIMARY KEY);
INSERT INTO calendar_lock VALUES(1);
CREATE TABLE notices(id BIGINT AUTO_INCREMENT PRIMARY KEY,event_id INT NOT NULL,student VARCHAR(64) NOT NULL,body VARCHAR(500) NOT NULL,seen INT DEFAULT 0,is_read INT DEFAULT 0,ack INT DEFAULT 0);
CREATE TABLE audit_log(id BIGINT AUTO_INCREMENT PRIMARY KEY,event_id INT NOT NULL,actor VARCHAR(64) NOT NULL,action VARCHAR(32) NOT NULL,at_time BIGINT NOT NULL);
INSERT INTO events(title,place,capacity,phase,owner,gate_user) VALUES('湿地声景分享会','讲堂群',12,'live','club2','gate2'),('春季摄影展','图书馆总馆',20,'live','club','gate');
INSERT INTO tickets(event_id,student,state,token) VALUES(3,'s001','booked',(HEX(RANDOM_BYTES(16)))),(3,'s002','booked',(HEX(RANDOM_BYTES(16)))),(4,'s002','booked',(HEX(RANDOM_BYTES(16))));
UPDATE events SET starts=UNIX_TIMESTAMP()+86400+id*3600,ends=UNIX_TIMESTAMP()+93600+id*3600,deadline=UNIX_TIMESTAMP()+82800+id*3600 WHERE id IN (1,2,3,4);

CREATE TABLE IF NOT EXISTS venue_changes (
 id VARCHAR(36) PRIMARY KEY, event_id INT NOT NULL, revision INT NOT NULL,
 old_place VARCHAR(120) NOT NULL, new_place VARCHAR(120) NOT NULL,
 status VARCHAR(16) NOT NULL, requested_by VARCHAR(64) NOT NULL,
 requested_at BIGINT NOT NULL, UNIQUE(event_id,revision,new_place)
);
CREATE TABLE IF NOT EXISTS change_receipts (
 batch VARCHAR(36) NOT NULL, notice_id BIGINT NOT NULL UNIQUE, student VARCHAR(64) NOT NULL,
 reminder_id BIGINT UNIQUE, PRIMARY KEY(batch,student)
);

CREATE TABLE IF NOT EXISTS move_answers (
 notice_id BIGINT PRIMARY KEY, ticket_id BIGINT NOT NULL, event_version BIGINT NOT NULL,
 choice VARCHAR(16), answered_at BIGINT,
 FOREIGN KEY(notice_id) REFERENCES change_receipts(notice_id) ON DELETE CASCADE,
 CHECK ((choice IS NULL AND answered_at IS NULL) OR
        (choice IS NOT NULL AND choice IN ('ack','decline','help') AND answered_at IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS campus_venues (
 id VARCHAR(36) PRIMARY KEY, name VARCHAR(120) NOT NULL UNIQUE, seats INT NOT NULL,
 equipment VARCHAR(250) NOT NULL, availability VARCHAR(16) NOT NULL, directions VARCHAR(250) NOT NULL, version INT NOT NULL
);
INSERT INTO campus_venues SELECT 'tdw-gym','体育馆',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='体育馆');
INSERT INTO campus_venues SELECT 'tdw-field','田径场',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='田径场');
INSERT INTO campus_venues SELECT 'tdw-library','图书馆总馆',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='图书馆总馆');
INSERT INTO campus_venues SELECT 'tdw-east','图书馆东馆',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='图书馆东馆');
INSERT INTO campus_venues SELECT 'tdw-halls','讲堂群',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='讲堂群');
INSERT INTO campus_venues SELECT 'tdw-south','南教楼',180,'投影','open','以现场指引为准',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='南教楼');
INSERT INTO campus_venues SELECT 'tdw-artsci','文理楼',24,'研讨','open','演示名额，实际使用需另行确认。路线止于文理楼附近校区道路，教室和入口请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='文理楼' OR id='tdw-artsci');
INSERT INTO campus_venues SELECT 'tdw-yifu','逸夫实验楼',24,'报告','open','演示名额，实际使用需另行确认。路线止于逸夫楼附近步道，报告厅和楼门请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='逸夫实验楼' OR id='tdw-yifu');
INSERT INTO campus_venues SELECT 'tdw-pool','游泳馆',12,'游泳','open','演示名额，实际使用需另行确认。路线止于馆外步道。报名活动不能代替场馆预约或游泳资格核验。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='游泳馆' OR id='tdw-pool');
INSERT INTO campus_venues SELECT 'tdw-futsal','五人制足球场',10,'五人制足球','open','演示名额，实际使用需另行确认。路线止于足球场区外侧步道。具体场地和集合点请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='五人制足球场' OR id='tdw-futsal');
CREATE TABLE IF NOT EXISTS move_previews (
 id VARCHAR(36) PRIMARY KEY, event_id INT NOT NULL, actor VARCHAR(64) NOT NULL,
 event_version INT NOT NULL, venue_id VARCHAR(36) NOT NULL, venue_version INT NOT NULL,
 needs VARCHAR(250) NOT NULL, affected INT NOT NULL, held INT NOT NULL, expires BIGINT NOT NULL,
 batch VARCHAR(36) UNIQUE
);
CREATE INDEX ix_audit_action_time ON audit_log(action,at_time);

CREATE TABLE IF NOT EXISTS identities(
 uid VARCHAR(32) PRIMARY KEY, pw VARCHAR(180) NOT NULL, recovery CHAR(64) NOT NULL,
 base_role VARCHAR(16) NOT NULL, display_name VARCHAR(80) NOT NULL, status VARCHAR(16) NOT NULL,
 personalized INT NOT NULL DEFAULT 1, eligible INT NOT NULL DEFAULT 1, dataset VARCHAR(36)
);
CREATE TABLE IF NOT EXISTS account_picture(uid VARCHAR(32) PRIMARY KEY, photo TEXT NOT NULL, revision INT NOT NULL);
CREATE TABLE IF NOT EXISTS login_sessions(
 digest CHAR(64) PRIMARY KEY, uid VARCHAR(32) NOT NULL, expires BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS role_grants(
 gid VARCHAR(36) PRIMARY KEY, uid VARCHAR(32) NOT NULL, role_name VARCHAR(16) NOT NULL,
 scope_id VARCHAR(64) NOT NULL, expires BIGINT NOT NULL, UNIQUE(uid,role_name,scope_id)
);
CREATE TABLE IF NOT EXISTS auth_audit(
 seq BIGINT PRIMARY KEY AUTO_INCREMENT, at_time BIGINT NOT NULL, actor VARCHAR(64) NOT NULL,
 role_name VARCHAR(16) NOT NULL, action VARCHAR(64) NOT NULL, resource_id VARCHAR(80) NOT NULL,
 result VARCHAR(16) NOT NULL, request_id VARCHAR(64) NOT NULL, node VARCHAR(80) NOT NULL, summary VARCHAR(250) NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_throttle(bucket CHAR(64) PRIMARY KEY, attempts INT NOT NULL, since_time BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS entry_history(ticket_id BIGINT PRIMARY KEY,event_id INT NOT NULL,venue_name VARCHAR(120) NOT NULL,venue_id VARCHAR(36),at_time BIGINT NOT NULL);


CREATE TABLE IF NOT EXISTS club_gates(club_id VARCHAR(32) PRIMARY KEY,gate_id VARCHAR(32) NOT NULL);

CREATE TABLE IF NOT EXISTS graph_forget(uid VARCHAR(32) PRIMARY KEY);

CREATE TABLE IF NOT EXISTS event_art(event_id INT PRIMARY KEY,version VARCHAR(40) NOT NULL,image_bytes MEDIUMBLOB NOT NULL);

CREATE TABLE IF NOT EXISTS event_preparation (
 event_id INT NOT NULL, revision INT NOT NULL, command_key VARCHAR(36) NOT NULL,
 payload TEXT NOT NULL, edited_at BIGINT NOT NULL, PRIMARY KEY(event_id,revision),
 UNIQUE(event_id,command_key), FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS event_help (
 event_id INT NOT NULL, requester VARCHAR(120) NOT NULL, revision INT NOT NULL,
 request_key CHAR(36) NOT NULL, actor VARCHAR(120) NOT NULL, kind VARCHAR(20) NOT NULL,
 category VARCHAR(24) NOT NULL, stage VARCHAR(20) NOT NULL, note VARCHAR(1200) NOT NULL,
 created_at BIGINT NOT NULL, PRIMARY KEY(event_id,requester,revision),
 UNIQUE(event_id,request_key), FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ai_plan_runs (
 run_id CHAR(36) PRIMARY KEY, actor VARCHAR(120) NOT NULL, event_id INT NOT NULL,
 model_name VARCHAR(100) NOT NULL, state VARCHAR(20) NOT NULL, started BIGINT NOT NULL,
 elapsed_ms BIGINT NOT NULL DEFAULT 0, output_tokens INT NOT NULL DEFAULT 0,
 FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS campus_wish (id CHAR(36) PRIMARY KEY, author VARCHAR(64) NOT NULL,title VARCHAR(160) NOT NULL,kind VARCHAR(80) NOT NULL,minimum_count INT NOT NULL,maximum_count INT NOT NULL,slot_a BIGINT NOT NULL,slot_b BIGINT NOT NULL,cutoff BIGINT NOT NULL,owner VARCHAR(64),event_id INT UNIQUE,closed INT NOT NULL DEFAULT 0,created_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS wish_vote (wish_id CHAR(36) NOT NULL,student VARCHAR(64) NOT NULL,slot_no INT NOT NULL,answer VARCHAR(12) NOT NULL,PRIMARY KEY(wish_id,student,slot_no),FOREIGN KEY(wish_id) REFERENCES campus_wish(id));
CREATE TABLE IF NOT EXISTS wish_note (id BIGINT PRIMARY KEY AUTO_INCREMENT,wish_id CHAR(36) NOT NULL,actor VARCHAR(64) NOT NULL,kind VARCHAR(12) NOT NULL,body VARCHAR(500) NOT NULL,created_at BIGINT NOT NULL,FOREIGN KEY(wish_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS wish_follow(wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, PRIMARY KEY(wish_id,student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS personal_plan(student VARCHAR(64) PRIMARY KEY,revision INT NOT NULL,payload TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS room_questions (id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,author VARCHAR(64) NOT NULL,question VARCHAR(350) NOT NULL,stage VARCHAR(12) NOT NULL,response_text VARCHAR(500) NOT NULL,created_at BIGINT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id));
CREATE TABLE IF NOT EXISTS room_votes (question_id CHAR(36) NOT NULL,student VARCHAR(64) NOT NULL,PRIMARY KEY(question_id,student),FOREIGN KEY(question_id) REFERENCES room_questions(id));
CREATE TABLE IF NOT EXISTS room_polls (event_id INT PRIMARY KEY,prompt VARCHAR(250) NOT NULL,choice_a VARCHAR(100) NOT NULL,choice_b VARCHAR(100) NOT NULL,stage VARCHAR(12) NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id));
CREATE TABLE IF NOT EXISTS room_ballots (event_id INT NOT NULL,student VARCHAR(64) NOT NULL,choice_no INT NOT NULL,PRIMARY KEY(event_id,student),FOREIGN KEY(event_id) REFERENCES room_polls(event_id));

CREATE TABLE IF NOT EXISTS buddy_profile (student VARCHAR(64) PRIMARY KEY,alias_name VARCHAR(40) NOT NULL,topic VARCHAR(60) NOT NULL,offer_skill VARCHAR(80) NOT NULL,seek_skill VARCHAR(80) NOT NULL,starts BIGINT NOT NULL,ends BIGINT NOT NULL,active INT NOT NULL,public_id CHAR(36) NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS buddy_invite (id CHAR(36) PRIMARY KEY,sender VARCHAR(64) NOT NULL,recipient VARCHAR(64) NOT NULL,stage VARCHAR(16) NOT NULL,created_at BIGINT NOT NULL, UNIQUE(sender,recipient));
CREATE TABLE IF NOT EXISTS buddy_block (student VARCHAR(64) NOT NULL,other VARCHAR(64) NOT NULL,PRIMARY KEY(student,other));
CREATE TABLE IF NOT EXISTS buddy_task (id CHAR(36) PRIMARY KEY,team CHAR(36) NOT NULL,body VARCHAR(160) NOT NULL,assignee VARCHAR(64) NOT NULL,done INT NOT NULL,FOREIGN KEY(team) REFERENCES buddy_invite(id));
CREATE TABLE IF NOT EXISTS buddy_report (id CHAR(36) PRIMARY KEY,actor VARCHAR(64) NOT NULL,subject VARCHAR(64) NOT NULL,body VARCHAR(350) NOT NULL,created_at BIGINT NOT NULL);

CREATE TABLE IF NOT EXISTS room_minutes(event_id INT PRIMARY KEY,revision INT NOT NULL,editor VARCHAR(64) NOT NULL,body VARCHAR(2400) NOT NULL,published_at BIGINT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id));

CREATE TABLE IF NOT EXISTS wish_links (source_id CHAR(36) PRIMARY KEY,target_id CHAR(36) NOT NULL,reason VARCHAR(350) NOT NULL,reviewer VARCHAR(64) NOT NULL,created_at BIGINT NOT NULL,FOREIGN KEY(source_id) REFERENCES campus_wish(id),FOREIGN KEY(target_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS event_improvement(event_id INT NOT NULL,revision INT NOT NULL,owner VARCHAR(64) NOT NULL,proposal VARCHAR(450) NOT NULL,outcome VARCHAR(450) NOT NULL,created_at BIGINT NOT NULL,PRIMARY KEY(event_id,revision),FOREIGN KEY(event_id) REFERENCES events(id));

CREATE TABLE IF NOT EXISTS canvas_object(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,category VARCHAR(16) NOT NULL,title VARCHAR(160) NOT NULL,`lead` VARCHAR(64) NOT NULL,due_day VARCHAR(10) NOT NULL,stage VARCHAR(16) NOT NULL,dependency CHAR(36),revision INT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id));
CREATE TABLE IF NOT EXISTS canvas_history(id BIGINT PRIMARY KEY AUTO_INCREMENT,object_id CHAR(36) NOT NULL,revision INT NOT NULL,actor VARCHAR(64) NOT NULL,kind VARCHAR(12) NOT NULL,body VARCHAR(600) NOT NULL,created_at BIGINT NOT NULL,FOREIGN KEY(object_id) REFERENCES canvas_object(id));

CREATE TABLE IF NOT EXISTS forum_call(event_id INT PRIMARY KEY,topic VARCHAR(160) NOT NULL,deadline BIGINT NOT NULL,requirements VARCHAR(350) NOT NULL,version_no INT NOT NULL DEFAULT 0,FOREIGN KEY(event_id) REFERENCES events(id));
CREATE TABLE IF NOT EXISTS forum_paper(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,author VARCHAR(64) NOT NULL,title VARCHAR(160) NOT NULL,abstract_text VARCHAR(1500) NOT NULL,stage VARCHAR(20) NOT NULL,revision INT NOT NULL,reviewer VARCHAR(64),internal_note VARCHAR(500),feedback VARCHAR(500),place VARCHAR(120),starts BIGINT,ends BIGINT,buffer_min INT NOT NULL DEFAULT 0,FOREIGN KEY(event_id) REFERENCES forum_call(event_id));
CREATE TABLE IF NOT EXISTS forum_snapshot(event_id INT NOT NULL,version_no INT NOT NULL,payload TEXT NOT NULL,published_at BIGINT NOT NULL,PRIMARY KEY(event_id,version_no),FOREIGN KEY(event_id) REFERENCES forum_call(event_id));
CREATE TABLE IF NOT EXISTS forum_revision(paper_id CHAR(36) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,abstract_text VARCHAR(1500) NOT NULL,stage VARCHAR(20) NOT NULL,PRIMARY KEY(paper_id,revision),FOREIGN KEY(paper_id) REFERENCES forum_paper(id));

CREATE TABLE IF NOT EXISTS event_shift(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,student VARCHAR(64) NOT NULL,duty VARCHAR(80) NOT NULL,starts BIGINT NOT NULL,ends BIGINT NOT NULL,stage VARCHAR(16) NOT NULL,revision INT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id));

CREATE TABLE IF NOT EXISTS attendance_rule(event_id INT PRIMARY KEY, mode_name VARCHAR(16) NOT NULL, entrance VARCHAR(64) NOT NULL, register_at BIGINT NOT NULL, show_at BIGINT NOT NULL, start_at BIGINT NOT NULL, stop_at BIGINT NOT NULL, version_no BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS attendance_challenge(digest CHAR(64) PRIMARY KEY,event_id INT NOT NULL,mode_name VARCHAR(16) NOT NULL,entrance VARCHAR(64) NOT NULL,ticket_id BIGINT NOT NULL,issuer VARCHAR(64) NOT NULL,grant_id VARCHAR(64) NOT NULL,valid_from BIGINT NOT NULL,valid_until BIGINT NOT NULL,rule_revision BIGINT NOT NULL,event_revision BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS attendance_receipt(event_id INT NOT NULL,student VARCHAR(64) NOT NULL,ticket_id BIGINT NOT NULL,entrance VARCHAR(64) NOT NULL,operator_id VARCHAR(64) NOT NULL,method_name VARCHAR(16) NOT NULL,occurred BIGINT NOT NULL,processed BIGINT NOT NULL,reason VARCHAR(240) NOT NULL,PRIMARY KEY(event_id,student));
CREATE TABLE IF NOT EXISTS attendance_correction(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,student VARCHAR(64) NOT NULL,ticket_id BIGINT NOT NULL,entrance VARCHAR(64) NOT NULL,original_operator VARCHAR(64) NOT NULL,original_method VARCHAR(16) NOT NULL,occurred BIGINT NOT NULL,processed BIGINT NOT NULL,original_reason VARCHAR(240) NOT NULL,corrected_by VARCHAR(64) NOT NULL,corrected_at BIGINT NOT NULL,reason VARCHAR(240) NOT NULL);
CREATE TABLE IF NOT EXISTS campus_time_action(digest CHAR(64) PRIMARY KEY,kind VARCHAR(24) NOT NULL,subject_id VARCHAR(64) NOT NULL,event_id INT NOT NULL,revision BIGINT NOT NULL,ticket_id BIGINT NOT NULL,expires BIGINT NOT NULL);

CREATE TABLE IF NOT EXISTS campus_consumed(subscriber VARCHAR(180) NOT NULL,message_id VARCHAR(64) NOT NULL,PRIMARY KEY(subscriber,message_id));
CREATE TABLE IF NOT EXISTS project_team(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,name VARCHAR(80) NOT NULL,leader VARCHAR(64) NOT NULL,capacity INT NOT NULL,stage VARCHAR(12) NOT NULL,revision INT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS project_member(event_id INT NOT NULL,student VARCHAR(64) NOT NULL,team CHAR(36) NOT NULL,PRIMARY KEY(event_id,student),FOREIGN KEY(team) REFERENCES project_team(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS event_resource(event_id INT NOT NULL,kind VARCHAR(12) NOT NULL,resource_key VARCHAR(120) NOT NULL,starts BIGINT NOT NULL,ends BIGINT NOT NULL,PRIMARY KEY(event_id,kind,resource_key),FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS interaction(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,prompt VARCHAR(350) NOT NULL,kind VARCHAR(12) NOT NULL,choices VARCHAR(2000) NOT NULL,pinned INT NOT NULL,merged_into CHAR(36),FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS interaction_answer(poll CHAR(36) NOT NULL,student VARCHAR(64) NOT NULL,answer_text VARCHAR(2000) NOT NULL,PRIMARY KEY(poll,student),FOREIGN KEY(poll) REFERENCES interaction(id) ON DELETE CASCADE);

CREATE TABLE IF NOT EXISTS event_room(event_id INT PRIMARY KEY,venue VARCHAR(120) NOT NULL,floor_no INT NOT NULL,room_name VARCHAR(64) NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE);

CREATE TABLE IF NOT EXISTS campus_keys(uid VARCHAR(64) PRIMARY KEY,kid CHAR(64) UNIQUE,handle VARCHAR(64),reg TEXT,serial_no BIGINT,epoch CHAR(64));
CREATE TABLE IF NOT EXISTS campus_challenges(id CHAR(64) PRIMARY KEY,owner_id VARCHAR(64),site VARCHAR(255),expires BIGINT);

CREATE TABLE IF NOT EXISTS assistant_alert(owner_uid VARCHAR(64) PRIMARY KEY,lead_min INT NOT NULL,topic VARCHAR(16) NOT NULL,week_day INT NOT NULL,at_hour INT NOT NULL,quiet INT NOT NULL,paused INT NOT NULL,revision INT NOT NULL);
CREATE TABLE IF NOT EXISTS assistant_delivery(owner_uid VARCHAR(64) NOT NULL,delivery_key VARCHAR(100) NOT NULL,event_id INT NOT NULL,sent_at BIGINT NOT NULL,PRIMARY KEY(owner_uid,delivery_key));

CREATE TABLE IF NOT EXISTS round_plan (
 seq_no BIGINT PRIMARY KEY AUTO_INCREMENT, plan_id CHAR(36) NOT NULL UNIQUE,
 event_id INT NOT NULL, host_uid VARCHAR(64) NOT NULL, request_id CHAR(36) NOT NULL,
 request_hash CHAR(64) NOT NULL, version_no BIGINT NOT NULL, event_rev BIGINT NOT NULL,
 snapshot_hash CHAR(64) NOT NULL, binding_hash CHAR(64) NOT NULL, stage VARCHAR(16) NOT NULL,
 starts BIGINT NOT NULL, split_at BIGINT NOT NULL, ends BIGINT NOT NULL, reply_until BIGINT NOT NULL,
 created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL, device_keys VARCHAR(4096) NOT NULL,
 desks INT NOT NULL, extra INT NOT NULL, UNIQUE(event_id, request_id),
 FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS round_member (
 plan_id CHAR(36) NOT NULL, ticket_id BIGINT NOT NULL, uid VARCHAR(64) NOT NULL,
 group_no INT NOT NULL, round_no INT NOT NULL, reply VARCHAR(16) NOT NULL, replied_at BIGINT,
 PRIMARY KEY(plan_id,uid), UNIQUE(plan_id,ticket_id),
 FOREIGN KEY(plan_id) REFERENCES round_plan(plan_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS round_confirmation (
 plan_id CHAR(36) PRIMARY KEY, roster_hash CHAR(64) NOT NULL,
 confirmed_at BIGINT NOT NULL, receipt_count INT NOT NULL,
 FOREIGN KEY(plan_id) REFERENCES round_plan(plan_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS round_receipt (
 plan_id CHAR(36) NOT NULL, ticket_id BIGINT NOT NULL,
 receipt_id CHAR(36) NOT NULL UNIQUE, device_key VARCHAR(64) NOT NULL,
 PRIMARY KEY(plan_id,ticket_id),
 FOREIGN KEY(plan_id,ticket_id) REFERENCES round_member(plan_id,ticket_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS wish_split (
 wish_id CHAR(36) PRIMARY KEY, second_event_id INT NOT NULL UNIQUE,
 snapshot_hash CHAR(64) NOT NULL, selected_place VARCHAR(120) NOT NULL,
 FOREIGN KEY(wish_id) REFERENCES campus_wish(id),
 FOREIGN KEY(second_event_id) REFERENCES events(id)
);

CREATE TABLE IF NOT EXISTS study_memory_version (
 student VARCHAR(64) PRIMARY KEY, revision CHAR(36) NOT NULL
);
CREATE TABLE IF NOT EXISTS study_memory (
 student VARCHAR(64) NOT NULL, concept VARCHAR(16) NOT NULL,
 reviewed BIGINT NOT NULL, due_at BIGINT NOT NULL, stage INT NOT NULL,
 PRIMARY KEY(student,concept)
);
CREATE TABLE IF NOT EXISTS study_request (
 id CHAR(36) PRIMARY KEY, student VARCHAR(64) NOT NULL, topic VARCHAR(32) NOT NULL,
 channel VARCHAR(12) NOT NULL, created BIGINT NOT NULL, expires BIGINT NOT NULL,
 active_key CHAR(64) UNIQUE, withdrawn BIGINT,
 INDEX ix_study_person(student,expires), INDEX ix_study_topic(topic,channel,expires)
);
CREATE TABLE IF NOT EXISTS study_replay (
 request_key CHAR(64) PRIMARY KEY, request_id CHAR(36) NOT NULL,
 FOREIGN KEY(request_id) REFERENCES study_request(id)
);
CREATE TABLE IF NOT EXISTS peer_skill (
 id CHAR(36) PRIMARY KEY, mentor VARCHAR(64) NOT NULL, topic VARCHAR(32) NOT NULL,
 state VARCHAR(16) NOT NULL, created BIGINT NOT NULL, live_key CHAR(64) UNIQUE,
 INDEX ix_skill(mentor,state)
);
CREATE TABLE IF NOT EXISTS peer_slot (
 id CHAR(36) PRIMARY KEY, skill CHAR(36) NOT NULL, starts BIGINT NOT NULL, capacity INT NOT NULL,
 closed INT NOT NULL DEFAULT 0, FOREIGN KEY(skill) REFERENCES peer_skill(id),
 INDEX ix_slot(starts,closed)
);
CREATE TABLE IF NOT EXISTS peer_booking (
 id CHAR(36) PRIMARY KEY, slot CHAR(36) NOT NULL, learner VARCHAR(64) NOT NULL, demand CHAR(36) NOT NULL,
 state VARCHAR(16) NOT NULL, expires BIGINT NOT NULL, created BIGINT NOT NULL,
 FOREIGN KEY(slot) REFERENCES peer_slot(id), INDEX ix_booking(slot,state,expires), INDEX ix_learner(learner,state)
);
CREATE TABLE IF NOT EXISTS study_card (
 booking CHAR(36) NOT NULL, seq_no INT NOT NULL, request_id CHAR(36) NOT NULL,
 skill_id CHAR(36) NOT NULL, concept_key VARCHAR(20) NOT NULL, source_hash CHAR(64) NOT NULL,
 shared_at BIGINT NOT NULL, viewed_at BIGINT, decision VARCHAR(8), decided_at BIGINT,
 withdrawn_at BIGINT, stale_at BIGINT,
 PRIMARY KEY(booking,seq_no), FOREIGN KEY(booking) REFERENCES peer_booking(id) ON DELETE CASCADE,
 FOREIGN KEY(request_id) REFERENCES study_request(id) ON DELETE CASCADE,
 FOREIGN KEY(skill_id) REFERENCES peer_skill(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS study_probe (
 id CHAR(36) PRIMARY KEY, student VARCHAR(64) NOT NULL, context_id VARCHAR(48) NOT NULL,
 topic VARCHAR(32) NOT NULL, edition INT NOT NULL, created BIGINT NOT NULL,
 initial_seed CHAR(36) NOT NULL, follow_seed CHAR(36) NOT NULL,
 first_at BIGINT, first_a INT, first_b INT, next_at BIGINT, next_a INT, next_b INT,
 UNIQUE(student,context_id)
);
CREATE TABLE IF NOT EXISTS peer_line (
 id CHAR(36) PRIMARY KEY, booking CHAR(36) NOT NULL, speaker VARCHAR(12) NOT NULL,
 choice_no INT NOT NULL, at_time BIGINT NOT NULL, ordinal_no INT NOT NULL,
 UNIQUE(booking,ordinal_no)
);
CREATE TABLE IF NOT EXISTS demand_consent (
 request_id CHAR(36) PRIMARY KEY, consent_at BIGINT NOT NULL,
 FOREIGN KEY(request_id) REFERENCES study_request(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS demand_class (
 event_id INT PRIMARY KEY, topic VARCHAR(32) NOT NULL, reviewed CHAR(64) NOT NULL,
 created BIGINT NOT NULL, FOREIGN KEY(event_id) REFERENCES events(id), INDEX ix_demand_class(topic)
);
CREATE TABLE IF NOT EXISTS study_receipt (
 booking CHAR(36) PRIMARY KEY, student VARCHAR(64) NOT NULL, checked_at BIGINT,
 heard INT, assessment VARCHAR(12), replied_at BIGINT, INDEX ix_receipt_student(student)
);
CREATE TABLE IF NOT EXISTS study_appeal (
 id CHAR(36) PRIMARY KEY, probe_id CHAR(36) NOT NULL, round_no INT NOT NULL, item_no INT NOT NULL,
 reason VARCHAR(16) NOT NULL, state VARCHAR(16) NOT NULL, created BIGINT NOT NULL, resolved BIGINT,
 UNIQUE(probe_id,round_no,item_no), FOREIGN KEY(probe_id) REFERENCES study_probe(id) ON DELETE CASCADE,
 INDEX ix_appeal_queue(state,created)
);
CREATE TABLE IF NOT EXISTS study_hint (
 id CHAR(36) PRIMARY KEY, review_id CHAR(36) NOT NULL UNIQUE, student VARCHAR(64) NOT NULL,
 topic VARCHAR(32) NOT NULL, choice_no INT NOT NULL,
 state VARCHAR(16) NOT NULL, authorized BIGINT NOT NULL, reviewed BIGINT, withdrawn BIGINT,
 active_key CHAR(64) UNIQUE, INDEX ix_hint_queue(state,authorized), INDEX ix_hint_author(student,topic)
);

CREATE TABLE IF NOT EXISTS wish_online (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, willing INT NOT NULL, revision BIGINT NOT NULL,
 PRIMARY KEY(wish_id, student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id)
);

CREATE TABLE IF NOT EXISTS wish_short (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL,
 topic VARCHAR(32) NOT NULL, starts BIGINT NOT NULL, since_at BIGINT NOT NULL,
 PRIMARY KEY(wish_id,student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS wish_wait (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, since_at BIGINT NOT NULL,
 PRIMARY KEY(wish_id, student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id) ON DELETE CASCADE
);

-- Account devices and assistant state. Keep synchronized with upgrade scripts.
CREATE TABLE IF NOT EXISTS assistant_preference(owner_uid VARCHAR(64) PRIMARY KEY,interest VARCHAR(16) NOT NULL,gap_min INT NOT NULL,paused INT NOT NULL,quiet INT NOT NULL,revision INT NOT NULL);
CREATE TABLE IF NOT EXISTS assistant_todo(owner_uid VARCHAR(64) NOT NULL,task_id VARCHAR(36) NOT NULL,title VARCHAR(160) NOT NULL,due_at BIGINT NOT NULL,stage VARCHAR(16) NOT NULL,revision INT NOT NULL,PRIMARY KEY(owner_uid,task_id));
CREATE TABLE IF NOT EXISTS agent_workflow(id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,kind VARCHAR(16) NOT NULL,state VARCHAR(16) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,payload TEXT NOT NULL,venue VARCHAR(120),resource_key VARCHAR(120),starts_at BIGINT NOT NULL DEFAULT 0,ends_at BIGINT NOT NULL DEFAULT 0,expires BIGINT NOT NULL,task_id VARCHAR(36),batch_id VARCHAR(36),batch_index INT NOT NULL DEFAULT 0,created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL,INDEX ix_agent_workflow_owner(owner_uid,state,updated_at),INDEX ix_agent_workflow_space(kind,state,venue,starts_at,ends_at),INDEX ix_agent_workflow_batch(batch_id,batch_index));
CREATE TABLE IF NOT EXISTS agent_workflow_batch(batch_id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,state VARCHAR(32) NOT NULL,revision INT NOT NULL,expires BIGINT NOT NULL,created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS campus_devices(uid VARCHAR(64) NOT NULL,kid CHAR(64) PRIMARY KEY,handle VARCHAR(64),reg TEXT,serial_no BIGINT,epoch CHAR(64),label VARCHAR(64),created_at BIGINT,last_used BIGINT);
CREATE TABLE IF NOT EXISTS student_chat_thread (
  id CHAR(36) PRIMARY KEY, owner_uid VARCHAR(64) NOT NULL,
  title VARCHAR(160) NOT NULL, revision INT NOT NULL, updated_at BIGINT NOT NULL,
  INDEX student_chat_owner(owner_uid,updated_at)
);
CREATE TABLE IF NOT EXISTS student_chat_turn (
  thread_id CHAR(36) NOT NULL, seq INT NOT NULL, request_id CHAR(36) NOT NULL,
  question VARCHAR(600) NOT NULL, reply VARCHAR(3000) NOT NULL,
  facts VARCHAR(10000) NOT NULL, model_name VARCHAR(120) NOT NULL,
  PRIMARY KEY(thread_id,seq), UNIQUE(thread_id,request_id),
  FOREIGN KEY(thread_id) REFERENCES student_chat_thread(id)
);

CREATE TABLE IF NOT EXISTS student_chat_filter (
  thread_id CHAR(36) NOT NULL, seq INT NOT NULL, criteria VARCHAR(1200) NOT NULL,
  PRIMARY KEY(thread_id,seq), FOREIGN KEY(thread_id,seq) REFERENCES student_chat_turn(thread_id,seq)
);

CREATE TABLE IF NOT EXISTS student_chat_booking (
  thread_id CHAR(36) NOT NULL, seq INT NOT NULL, owner_uid VARCHAR(64) NOT NULL,
  event_id INT NOT NULL, event_revision BIGINT NOT NULL, expires BIGINT NOT NULL,
  status VARCHAR(20) NOT NULL, ticket_ref BIGINT NOT NULL DEFAULT 0,
  PRIMARY KEY(thread_id,seq), FOREIGN KEY(thread_id,seq) REFERENCES student_chat_turn(thread_id,seq)
);
