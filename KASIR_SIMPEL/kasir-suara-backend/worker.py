import logging
from rq import Worker
from app.core.logging_config import setup_logging
from app.core.queue import redis_conn, voice_queue

setup_logging(service_name="kasir-suara-worker")
logger = logging.getLogger("kasir-suara-worker")

if __name__ == "__main__":
    logger.info("Menyalakan Worker Voice Processing Soravenza, menunggu job dari antrean 'voice_processing'...")
    worker = Worker([voice_queue], connection=redis_conn)
    worker.work()
