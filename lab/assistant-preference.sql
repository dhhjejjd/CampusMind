CREATE TABLE IF NOT EXISTS assistant_preference(owner_uid VARCHAR(64) PRIMARY KEY,interest VARCHAR(16) NOT NULL,gap_min INT NOT NULL,paused INT NOT NULL,quiet INT NOT NULL,revision INT NOT NULL);
