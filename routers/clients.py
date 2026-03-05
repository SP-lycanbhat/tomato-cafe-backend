from fastapi import APIRouter, Depends, HTTPException
from models.client import ClientCreate, ClientUpdate, ClientResponse
from database import clients_collection
from middleware.auth_middleware import staff_or_admin, super_admin_only
from services.audit_service import log_audit
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/clients", tags=["clients"])

@router.get("", response_model=list[ClientResponse])
async def list_clients(current_user: dict = Depends(staff_or_admin)):
    """List clients (staff+)."""
    clients = []
    async for client in clients_collection.find({"is_deleted": False}):
        client["id"] = str(client["_id"])
        clients.append(client)
    return clients

@router.post("", response_model=ClientResponse)
async def create_client(client_in: ClientCreate, current_user: dict = Depends(staff_or_admin)):
    """Create client (staff+)."""
    client_dict = client_in.model_dump()
    client_dict["created_at"] = datetime.now(timezone.utc)
    client_dict["is_deleted"] = False
    
    result = await clients_collection.insert_one(client_dict)
    client_dict["id"] = str(result.inserted_id)
    
    await log_audit("client", client_dict["id"], "created", str(current_user["_id"]), None, client_dict)
    
    return client_dict

@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(client_id: str, current_user: dict = Depends(staff_or_admin)):
    """Get client details."""
    client = await clients_collection.find_one({"_id": ObjectId(client_id), "is_deleted": False})
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    client["id"] = str(client["_id"])
    return client

@router.put("/{client_id}", response_model=ClientResponse)
async def update_client(client_id: str, client_in: ClientUpdate, current_user: dict = Depends(staff_or_admin)):
    """Update client."""
    before = await clients_collection.find_one({"_id": ObjectId(client_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Client not found")
        
    update_data = {k: v for k, v in client_in.model_dump().items() if v is not None}
    await clients_collection.update_one({"_id": ObjectId(client_id)}, {"$set": update_data})
    
    after = await clients_collection.find_one({"_id": ObjectId(client_id)})
    after["id"] = str(after["_id"])
    
    await log_audit("client", client_id, "edited", str(current_user["_id"]), before, after)
    
    return after

@router.delete("/{client_id}")
async def delete_client(client_id: str, current_user: dict = Depends(super_admin_only)):
    """Soft delete client."""
    result = await clients_collection.update_one(
        {"_id": ObjectId(client_id)},
        {"$set": {"is_deleted": True}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Client not found")
        
    await log_audit("client", client_id, "deleted", str(current_user["_id"]))
    return {"message": "Client deleted"}
