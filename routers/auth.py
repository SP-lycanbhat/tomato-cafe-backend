from fastapi import APIRouter, HTTPException, Depends, status
from models.user import UserCreate, UserInDB
from database import users_collection
from config import settings
from passlib.context import CryptContext
from datetime import datetime, timedelta, timezone
from jose import jwt
from bson import ObjectId

router = APIRouter(prefix="/auth", tags=["auth"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password):
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

@router.post("/signup")
@router.post("/register")
async def signup(user_in: UserCreate):
    """Register a new user. Default role is pending and is_active is false."""
    existing_user = await users_collection.find_one({"email": user_in.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Check if this is the first user ever - make them super_admin and active
    user_count = await users_collection.count_documents({})
    is_first = user_count == 0
    
    user_dict = user_in.model_dump()
    user_dict["password_hash"] = get_password_hash(user_dict.pop("password"))
    user_dict["is_active"] = True if is_first else False
    user_dict["role"] = "super_admin" if is_first else "pending"
    user_dict["created_at"] = datetime.now(timezone.utc)
    
    result = await users_collection.insert_one(user_dict)
    return {"id": str(result.inserted_id), "status": "awaiting_approval" if not is_first else "active"}

@router.post("/login")
async def login(user_in: UserCreate): # Reusing schema for email/pass
    """Login and return JWT."""
    user = await users_collection.find_one({"email": user_in.email})
    if not user or not verify_password(user_in.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    if not user["is_active"]:
        raise HTTPException(status_code=403, detail="Account pending approval")
    
    token = create_access_token({"sub": str(user["_id"]), "role": user["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(user["_id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }
