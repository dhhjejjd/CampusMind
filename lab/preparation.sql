CREATE TABLE IF NOT EXISTS event_preparation (
 event_id INT NOT NULL, revision INT NOT NULL, command_key VARCHAR(36) NOT NULL,
 payload TEXT NOT NULL, edited_at BIGINT NOT NULL, PRIMARY KEY(event_id,revision),
 UNIQUE(event_id,command_key), FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
);
