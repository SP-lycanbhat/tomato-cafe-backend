from fastapi import APIRouter, Depends, HTTPException
from models.location import LocationCreate, LocationUpdate, LocationResponse
from database import db
from middleware.auth_middleware import admin_only, staff_or_admin
from services.audit_service import log_audit
from bson import ObjectId
from datetime import datetime, timezone

router = APIRouter(prefix="/locations", tags=["locations"])
locations_collection = db["locations"]

@router.get("", response_model=list[LocationResponse])
async def list_locations(current_user: dict = Depends(staff_or_admin)):
    """List all locations."""
    locations = []
    async for loc in locations_collection.find():
        loc["id"] = str(loc["_id"])
        locations.append(loc)
    return locations

@router.post("", response_model=LocationResponse)
async def create_location(location_in: LocationCreate, current_user: dict = Depends(admin_only)):
    """Create a new location (Admin only)."""
    loc_dict = location_in.model_dump()
    loc_dict["created_at"] = datetime.now(timezone.utc)
    
    result = await locations_collection.insert_one(loc_dict)
    loc_dict["id"] = str(result.inserted_id)
    
    await log_audit("location", loc_dict["id"], "created", str(current_user["_id"]), None, loc_dict)
    return loc_dict

@router.put("/{location_id}", response_model=LocationResponse)
async def update_location(location_id: str, location_in: LocationUpdate, current_user: dict = Depends(admin_only)):
    """Update location details."""
    before = await locations_collection.find_one({"_id": ObjectId(location_id)})
    if not before:
        raise HTTPException(status_code=404, detail="Location not found")
        
    update_data = {k: v for k, v in location_in.model_dump().items() if v is not None}
    await locations_collection.update_one({"_id": ObjectId(location_id)}, {"$set": update_data})
    
    after = await locations_collection.find_one({"_id": ObjectId(location_id)})
    after["id"] = str(after["_id"])
    
    await log_audit("location", location_id, "updated", str(current_user["_id"]), before, after)
    return after

@router.delete("/{location_id}")
async def delete_location(location_id: str, current_user: dict = Depends(admin_only)):
    """Delete a location."""
    result = await locations_collection.delete_one({"_id": ObjectId(location_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Location not found")
        
    await log_audit("location", location_id, "deleted", str(current_user["_id"]))
    return {"message": "Location deleted successfully"}
