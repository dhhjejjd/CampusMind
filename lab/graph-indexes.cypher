CREATE INDEX campus_activity_id IF NOT EXISTS FOR (n:Activity) ON (n.id);
CREATE INDEX campus_student_id IF NOT EXISTS FOR (n:Student) ON (n.id);
CALL db.awaitIndexes(60);
