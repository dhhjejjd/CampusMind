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
