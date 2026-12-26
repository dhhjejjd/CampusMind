INSERT INTO campus_venues SELECT 'tdw-artsci','文理楼',24,'研讨','open','演示名额，实际使用需另行确认。路线止于文理楼附近校区道路，教室和入口请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='文理楼' OR id='tdw-artsci');
INSERT INTO campus_venues SELECT 'tdw-yifu','逸夫实验楼',24,'报告','open','演示名额，实际使用需另行确认。路线止于逸夫楼附近步道，报告厅和楼门请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='逸夫实验楼' OR id='tdw-yifu');
INSERT INTO campus_venues SELECT 'tdw-pool','游泳馆',12,'游泳','open','演示名额，实际使用需另行确认。路线止于馆外步道。报名活动不能代替场馆预约或游泳资格核验。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='游泳馆' OR id='tdw-pool');
INSERT INTO campus_venues SELECT 'tdw-futsal','五人制足球场',10,'五人制足球','open','演示名额，实际使用需另行确认。路线止于足球场区外侧步道。具体场地和集合点请看活动通知。',1 WHERE NOT EXISTS(SELECT 1 FROM campus_venues WHERE name='五人制足球场' OR id='tdw-futsal');
