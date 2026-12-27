import asyncio
import logging
import signal

from app.services import library_generation_worker as worker
from app.services.ai_question_scheduler import (
    start_ai_question_scheduler,
    stop_ai_question_scheduler,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("elisha.ai_engine")


async def main():
    scheduler_task = start_ai_question_scheduler()
    logger.info("Independent ELISHA AI generation service started")

    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, setattr, worker, "_WORKER_STOP", True)
        except (NotImplementedError, RuntimeError):
            pass

    try:
        await worker._worker_loop()
    finally:
        await stop_ai_question_scheduler()
        logger.info("Independent AI generation service stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
