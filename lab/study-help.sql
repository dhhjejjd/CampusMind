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
