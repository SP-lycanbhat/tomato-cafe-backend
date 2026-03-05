from fastapi import APIRouter, Depends, HTTPException
from middleware.auth_middleware import super_admin_only
from database import users_collection
from routers.auth import get_password_hash
from models.user import UserResponse, UserUpdate, PasswordReset
from bson import ObjectId

router = APIRouter(prefix="/users", tags=["users"])

@router.get("", response_model=list[UserResponse])
async def list_users(current_user: dict = Depends(super_admin_only)):
    """List all users (super_admin only)."""
    users = []
    async for user in users_collection.find():
        user["id"] = str(user["_id"])
        users.append(user)
    return users

@router.patch("/{user_id}/activate")
async def toggle_activation(user_id: str, current_user: dict = Depends(super_admin_only)):
    """Toggle user active status and approve pending users."""
    user = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    new_status = not user.get("is_active", False)
    new_role = "staff" if user["role"] == "pending" else user["role"]
    
    await users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"is_active": new_status, "role": new_role}}
    )
    return {"id": user_id, "is_active": new_status, "role": new_role}

@router.patch("/{user_id}/role")
async def update_role(user_id: str, role: str, current_user: dict = Depends(super_admin_only)):
    """Change user role."""
    if role not in ["super_admin", "staff"]:
        raise HTTPException(status_code=400, detail="Invalid role")
        
    await users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"role": role}}
    )
    return {"id": user_id, "role": role}

@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(user_id: str, user_update: UserUpdate, current_user: dict = Depends(super_admin_only)):
    """Update user details."""
    update_data = {k: v for k, v in user_update.model_dump().items() if v is not None}
    
    if "email" in update_data:
        existing = await users_collection.find_one({"email": update_data["email"], "_id": {"$ne": ObjectId(user_id)}})
        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")

    await users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": update_data}
    )
    
    updated_user = await users_collection.find_one({"_id": ObjectId(user_id)})
    updated_user["id"] = str(updated_user["_id"])
    return updated_user

@router.delete("/{user_id}")
async def delete_user(user_id: str, current_user: dict = Depends(super_admin_only)):
    """Permanently delete user."""
    # Prevent deleting self if needed?
    if str(current_user["_id"]) == user_id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")

    result = await users_collection.delete_one({"_id": ObjectId(user_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {"status": "User deleted"}

@router.post("/{user_id}/reset-password")
async def reset_password(user_id: str, payload: PasswordReset, current_user: dict = Depends(super_admin_only)):
    """Reset user password."""
    password_hash = get_password_hash(payload.password)
    await users_collection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"password_hash": password_hash}}
    )
    return {"status": "Password updated"}

