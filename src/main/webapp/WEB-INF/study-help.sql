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
