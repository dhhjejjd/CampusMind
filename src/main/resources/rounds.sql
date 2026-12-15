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
