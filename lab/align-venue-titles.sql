SET NAMES utf8mb4;
START TRANSACTION;
UPDATE events e JOIN dataset_events d ON d.event_id=e.id SET e.title=REPLACE(e.title,'观测开放日','羽毛球体验课'),e.revision=e.revision+1 WHERE e.place='体育馆' AND e.title REGEXP '^体育馆 · 观测开放日 [0-9]+$';
UPDATE events e JOIN dataset_events d ON d.event_id=e.id SET e.title=REPLACE(e.title,'影像工作坊','校园接力跑'),e.revision=e.revision+1 WHERE e.place='田径场' AND e.title REGEXP '^田径场 · 影像工作坊 [0-9]+$';
UPDATE events e JOIN dataset_events d ON d.event_id=e.id SET e.title=REPLACE(e.title,'工程实践交流','馆藏检索工作坊'),e.revision=e.revision+1 WHERE e.place='图书馆总馆' AND e.title REGEXP '^图书馆总馆 · 工程实践交流 [0-9]+$';
UPDATE events e JOIN dataset_events d ON d.event_id=e.id SET e.title=REPLACE(e.title,'摄影展','青年学术讲座'),e.revision=e.revision+1 WHERE e.place='讲堂群' AND e.title REGEXP '^讲堂群 · 摄影展 [0-9]+$';
COMMIT;