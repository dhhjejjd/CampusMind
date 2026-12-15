CREATE TABLE IF NOT EXISTS event_help (
 event_id INT NOT NULL, requester VARCHAR(120) NOT NULL, revision INT NOT NULL,
 request_key CHAR(36) NOT NULL, actor VARCHAR(120) NOT NULL, kind VARCHAR(20) NOT NULL,
 category VARCHAR(24) NOT NULL, stage VARCHAR(20) NOT NULL, note VARCHAR(1200) NOT NULL,
 created_at BIGINT NOT NULL, PRIMARY KEY(event_id,requester,revision),
 UNIQUE(event_id,request_key), FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);
