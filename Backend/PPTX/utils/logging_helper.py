import time
import httpx
import logging
from fastapi import BackgroundTasks
from contextlib import asynccontextmanager
import os

logger = logging.getLogger(__name__)

# Use the environment variable or fallback to the same logger service URL
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/api/v1/log")

async def send_to_logger(user_id: str, service_name: str, request_data: any, response_data: any, execution_time: float):
    """Asynchronously sends log data to the logger service."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            payload = {
                "user_id": user_id,
                "service_name": service_name,
                "request": request_data,
                "response": response_data,
                "execution_time": execution_time
            }
            await client.post(LOGGER_URL, json=payload)
    except Exception as e:
        logger.error(f"Failed to send log to logger service: {e}")

class ServiceResult:
    """Container for service response data to be filled inside the context manager."""
    def __init__(self):
        self.response = None

    def set_response(self, response: any):
        self.response = response

@asynccontextmanager
async def track_service_utilization(
    service_name: str, 
    user_id: str, 
    request_data: any, 
    background_tasks: BackgroundTasks
):
    """
    Context manager to track the execution time of a service call.
    Automatically logs to the logger service on exit.
    """
    start_time = time.perf_counter()
    result_container = ServiceResult()
    
    try:
        yield result_container
    finally:
        end_time = time.perf_counter()
        duration = end_time - start_time
        
        # Log the result
        background_tasks.add_task(
            send_to_logger,
            user_id=user_id,
            service_name=service_name,
            request_data=request_data,
            response_data=result_container.response,
            execution_time=duration
        )
