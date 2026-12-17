CREATE TABLE IF NOT EXISTS campus_wish (id CHAR(36) PRIMARY KEY, author VARCHAR(64) NOT NULL,title VARCHAR(160) NOT NULL,kind VARCHAR(80) NOT NULL,minimum_count INT NOT NULL,maximum_count INT NOT NULL,slot_a BIGINT NOT NULL,slot_b BIGINT NOT NULL,cutoff BIGINT NOT NULL,owner VARCHAR(64),event_id INT UNIQUE,closed INT NOT NULL DEFAULT 0,created_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS wish_vote (wish_id CHAR(36) NOT NULL,student VARCHAR(64) NOT NULL,slot_no INT NOT NULL,answer VARCHAR(12) NOT NULL,PRIMARY KEY(wish_id,student,slot_no),FOREIGN KEY(wish_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS wish_short (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL,
 topic VARCHAR(32) NOT NULL, starts BIGINT NOT NULL, since_at BIGINT NOT NULL,
 PRIMARY KEY(wish_id,student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS wish_wait (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, since_at BIGINT NOT NULL,
 PRIMARY KEY(wish_id, student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS wish_note (id BIGINT PRIMARY KEY AUTO_INCREMENT,wish_id CHAR(36) NOT NULL,actor VARCHAR(64) NOT NULL,kind VARCHAR(12) NOT NULL,body VARCHAR(500) NOT NULL,created_at BIGINT NOT NULL,FOREIGN KEY(wish_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS wish_follow(wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, PRIMARY KEY(wish_id,student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id));

CREATE TABLE IF NOT EXISTS personal_plan(student VARCHAR(64) PRIMARY KEY,revision INT NOT NULL,payload TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS wish_split (
 wish_id CHAR(36) PRIMARY KEY, second_event_id INT NOT NULL UNIQUE,
 snapshot_hash CHAR(64) NOT NULL, selected_place VARCHAR(120) NOT NULL,
 FOREIGN KEY(wish_id) REFERENCES campus_wish(id),
 FOREIGN KEY(second_event_id) REFERENCES events(id)
);

CREATE TABLE IF NOT EXISTS wish_online (
 wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, willing INT NOT NULL, revision BIGINT NOT NULL,
 PRIMARY KEY(wish_id, student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id)
);
