
from datetime import datetime, timezone
import logging

from fastapi import FastAPI, HTTPException

from src.ingestion.deduplicator import AlertDeduplicator
from src.ingestion.models import NormalizedAlert, RawAlert

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Alert Intelligence - Ingestion Layer",
    description="Receive and normalize alerts from Prometheus Alertmanager",
    version="0.1.0"
)

# In-memory alert store for V1
deduplicator = AlertDeduplicator(window=5)
alert_store: list[NormalizedAlert] = []

async def receive_alerts(raw_alerts: list[RawAlert]):
    """
    
    """
    received = 0
    duplicates = 0

    for raw in raw_alerts:
        try:
            normalized = NormalizedAlert.from_raw(raw)

            if deduplicator.is_duplicate(normalized):
                duplicates += 1
                logger.debug(f"Duplicate suppressed: {normalized.name} " f"from {normalized.source}")
                continue

            alert_store.append(normalized)
            received += 1
            logger.info(
                f"Alert stored: {normalized.name} | "
                f"instance={normalized.source} | "
                f"severity={normalized.severity}"
            )

        except Exception as e:
            logger.error(f"Failed to process alert: {e}")
            raise HTTPException(status_code=400, detail=str(e))

    deduplicator.cleanup_old_entries(datetime.now(tz=timezone.utc))

    return {
        "received": received,
        "duplicates_skipped": duplicates,
        "total_stored": len(alert_store)
    }

@app.get("/alerts", response_model=list[dict])
async def get_alerts(limit: int = 50):
    recent = alert_store[-limit:]
    return [alert.model_dump() for alert in recent]

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "total_alerts": len(alert_store),
        "deduplicator_cache_size": deduplicator.seen_count
    }