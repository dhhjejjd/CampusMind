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
CREATE TABLE IF NOT EXISTS move_previews (
 id VARCHAR(36) PRIMARY KEY, event_id INT NOT NULL, actor VARCHAR(64) NOT NULL,
 event_version INT NOT NULL, venue_id VARCHAR(36) NOT NULL, venue_version INT NOT NULL,
 needs VARCHAR(250) NOT NULL, affected INT NOT NULL, held INT NOT NULL, expires BIGINT NOT NULL,
 batch VARCHAR(36) UNIQUE
);

CREATE TABLE IF NOT EXISTS identities(
 uid VARCHAR(32) PRIMARY KEY, pw VARCHAR(180) NOT NULL, recovery CHAR(64) NOT NULL,
 base_role VARCHAR(16) NOT NULL, display_name VARCHAR(80) NOT NULL, status VARCHAR(16) NOT NULL,
 personalized INT NOT NULL DEFAULT 1, eligible INT NOT NULL DEFAULT 1, dataset VARCHAR(36)
);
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

CREATE TABLE IF NOT EXISTS event_art(event_id INT PRIMARY KEY,version VARCHAR(40) NOT NULL,image_bytes BLOB NOT NULL);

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
