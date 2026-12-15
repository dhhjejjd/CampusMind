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
