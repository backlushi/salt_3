import uvicorn
from fastapi import FastAPI
from contextlib import asynccontextmanager
import logging

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Step 1: Starting lifespan")

    logger.info("Step 2: Testing notification service start")
    from core.services.notification_service import NotificationService
    notification_service = NotificationService()

    logger.info("Step 3: Calling notification_service.start()")
    await notification_service.start()
    logger.info("Step 4: Notification service started successfully!")

    yield

    logger.info("Step 5: Shutting down notification service")
    await notification_service.shutdown()
    logger.info("Step 6: Shutdown complete")

app = FastAPI(lifespan=lifespan)

@app.get("/")
def read_root():
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(
        "test_server:app",
        host="0.0.0.0",
        port=8001,
        log_level="debug"
    )