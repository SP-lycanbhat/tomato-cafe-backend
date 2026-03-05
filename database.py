from motor.motor_asyncio import AsyncIOMotorClient
from config import settings

client = AsyncIOMotorClient(settings.MONGODB_URI)
db = client[settings.DATABASE_NAME]

users_collection = db.users
company_collection = db.company
clients_collection = db.clients
invoices_collection = db.invoices
audit_logs_collection = db.audit_logs
revenue_collection = db.revenue
quotations_collection = db.quotations
expenses_collection = db.expenses

async def init_db():
    # Indexes
    await invoices_collection.create_index([("status", 1)])
    await invoices_collection.create_index([("created_by", 1)])
    await clients_collection.create_index([("email", 1)], unique=False) # Not unique because of soft delete
    await users_collection.create_index([("email", 1)], unique=True)
    await quotations_collection.create_index([("status", 1)])
    await quotations_collection.create_index([("created_by", 1)])
    await expenses_collection.create_index([("date", 1)])
