from datetime import datetime, timezone
from database import audit_logs_collection

async def log_audit(entity: str, entity_id: str, action: str, performed_by: str, before: dict = None, after: dict = None):
    audit_record = {
        "entity": entity, # invoice | client | company | user
        "entity_id": entity_id,
        "action": action, # created | edited | locked | deleted | status_changed
        "performed_by": performed_by,
        "performed_at": datetime.now(timezone.utc),
        "diff": {
            "before": before,
            "after": after
        }
    }
    await audit_logs_collection.insert_one(audit_record)
