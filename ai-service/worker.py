import concurrent.futures
import logging
import os
import time
import uuid
from pathlib import Path

import knowledge
import store

QUEUE="campus.ai.document.v1"
log=logging.getLogger("campus.worker")

def publish(send):
    """Do not hold a SQLite write transaction while awaiting broker confirms."""
    for job in store.pending_jobs():
        send(job)
        with store.db() as c:
            c.execute("UPDATE job SET sent=1 WHERE id=? AND sent=0 AND next_attempt<=unixepoch()", (job,))


def serve():
    import pika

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
        def send(job):
            ch.basic_publish("", QUEUE, job.encode("ascii"), mandatory=True,
                             properties=pika.BasicProperties(delivery_mode=2, content_type="text/plain",
                                                             message_id=job))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            for method,props,body in ch.consume(QUEUE,inactivity_timeout=1):
                Path('/tmp/worker-live').touch()
                if method is None:
                    publish(send)
                    continue
                try: job=str(uuid.UUID(body.decode("ascii")))
                except (ValueError,UnicodeError):
                    ch.basic_reject(method.delivery_tag,requeue=False)
                    continue
                if not store.due(job, dispatched_only=True):
                    ch.basic_ack(method.delivery_tag)
                    continue
                task=pool.submit(knowledge.process,job)
                while not task.done():
                    Path('/tmp/worker-live').touch()
                    conn.process_data_events(time_limit=1)
                if task.exception() is None:
                    store.finish_job(job)
                else:
                    store.fail_job(job)
                    log.warning("index failure class=%s",type(task.exception()).__name__)
                ch.basic_ack(method.delivery_tag)
                publish(send)
    finally:
        if conn.is_open:conn.close()

if __name__=="__main__":
    store.init()
    while True:
        try:serve()
        except Exception as exc:
            log.warning("worker reconnect class=%s",type(exc).__name__)
            time.sleep(4)
