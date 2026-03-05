from fastapi import Request, HTTPException, Depends
from jose import JWTError, jwt
from config import settings
from database import users_collection
from bson import ObjectId

async def get_current_user(request: Request):
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    
    token = auth_header.split(" ")[1]
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token payload")
    except JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    
    user = await users_collection.find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    if not user.get("is_active"):
        raise HTTPException(status_code=403, detail="User account is inactive. Please wait for admin approval.")
    
    return user

def role_required(allowed_roles: list):
    async def role_checker(user: dict = Depends(get_current_user)):
        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return role_checker

super_admin_only = role_required(["super_admin"])
admin_only = super_admin_only
staff_or_admin = role_required(["super_admin", "staff"])
