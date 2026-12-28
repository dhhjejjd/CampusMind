import concurrent.futures
import logging
import os
import time
from pathlib import Path

import pika
import knowledge
import store

QUEUE="campus.ai.document.v1"
log=logging.getLogger("campus.worker")

def serve():
    conn=pika.BlockingConnection(pika.ConnectionParameters(host=os.getenv("MQ_HOST","mq"),
        credentials=pika.PlainCredentials("campus",os.environ["CAMPUS_MQ_PASSWORD"]),
        heartbeat=60,blocked_connection_timeout=20))
    try:
        ch=conn.channel()
        ch.queue_declare(queue=QUEUE,durable=True,arguments={"x-single-active-consumer":True})
        ch.confirm_delivery()
        ch.basic_qos(prefetch_count=1)
        # Reconcile a broker restore or lost confirm; versioned writes tolerate redelivery.
        with store.db() as c:c.execute("UPDATE job SET sent=0 WHERE sent=1")
        def publish():
            with store.db() as c:
                # A terminal indexing failure may still have a durable exact-
                # version cleanup marker. Re-open only those jobs when their
                # backoff expires so external-index compensation is not lost.
                c.execute("UPDATE job SET sent=0,tries=0 WHERE cleanup_pending=1 AND sent=2 "
                          "AND next_attempt<=unixepoch()")
                pending=c.execute("SELECT id FROM job WHERE sent=0 AND next_attempt<=unixepoch() "
                                  "ORDER BY rowid LIMIT 16").fetchall()
            for row in pending:
                ch.basic_publish("",QUEUE,row["id"].encode("ascii"),mandatory=True,
                    properties=pika.BasicProperties(delivery_mode=2,content_type="text/plain",message_id=row["id"]))
                with store.db() as c:c.execute("UPDATE job SET sent=1 WHERE id=? AND sent=0 AND next_attempt<=unixepoch()",(row["id"],))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            for method,props,body in ch.consume(QUEUE,inactivity_timeout=1):
                Path('/tmp/worker-live').touch()
                if method is None:
                    publish()
                    continue
                import uuid
                try: job=str(uuid.UUID(body.decode("ascii")))
                except (ValueError,UnicodeError):
                    ch.basic_reject(method.delivery_tag,requeue=False)
                    continue
                if not store.due(job):
                    ch.basic_ack(method.delivery_tag)
                    continue
                task=pool.submit(knowledge.process,job)
                while not task.done():
                    Path('/tmp/worker-live').touch()
                    conn.process_data_events(time_limit=1)
                if task.exception() is None:
                    store.finish_job(job)
                else:
                    with store.db() as c:
                        c.execute("UPDATE job SET tries=tries+1,sent=0,next_attempt=unixepoch()+min(60,2*(1<<tries)) WHERE id=?",(job,))
                        failed=c.execute("SELECT * FROM job WHERE id=? AND tries>=4",(job,)).fetchone()
                        if failed:
                            c.execute("UPDATE doc SET state='failed' WHERE owner=? AND scope=? AND id=? AND version=?",
                                      (failed["owner"],failed["scope"],failed["doc"],failed["version"]))
                            c.execute("UPDATE job SET sent=2 WHERE id=?",(job,))
                    log.warning("index failure class=%s",type(task.exception()).__name__)
                ch.basic_ack(method.delivery_tag)
                publish()
    finally:
        if conn.is_open:conn.close()

if __name__=="__main__":
    store.init()
    while True:
        try:serve()
        except Exception as exc:
            log.warning("worker reconnect class=%s",type(exc).__name__)
            time.sleep(4)
