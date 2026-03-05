import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from passlib.context import CryptContext
from datetime import datetime
import os
from dotenv import load_dotenv

# Load from both possible locations
load_dotenv(".env")
load_dotenv("backend/.env")

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DATABASE_NAME = os.getenv("DATABASE_NAME", "tomato_cafe")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

async def create_admin():
    client = AsyncIOMotorClient(MONGODB_URI)
    db = client[DATABASE_NAME]
    users_collection = db.users
    
    email = "akshay.bhat@spatiumoffices.com"
    password = "Inchara123##"
    name = "Akshay Bhat"
    
    existing = await users_collection.find_one({"email": email})
    if existing:
        print(f"User {email} already exists!")
        return

    user_dict = {
        "name": name,
        "email": email,
        "password_hash": pwd_context.hash(password),
        "role": "super_admin",
        "is_active": True,
        "created_at": datetime.utcnow()
    }
    
    await users_collection.insert_one(user_dict)
    print(f"🚀 Admin account created successfully!")
    print(f"Email: {email}")
    print(f"Role: super_admin")

if __name__ == "__main__":
    asyncio.run(create_admin())
