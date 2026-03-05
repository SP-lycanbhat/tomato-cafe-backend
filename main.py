from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from config import settings
from database import init_db
from routers import auth, users, company, clients, invoices, analytics, expenses, revenue, quotations, locations

app = FastAPI(title=settings.PROJECT_NAME)

# Ensure uploads directory exists
os.makedirs("uploads/revenue", exist_ok=True)

# Mount static files
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    await init_db()

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(company.router)
app.include_router(clients.router)
app.include_router(invoices.router)
app.include_router(analytics.router)
app.include_router(expenses.router)
app.include_router(revenue.router)
app.include_router(quotations.router)
app.include_router(locations.router)

@app.get("/")
async def root():
    return {"message": "Welcome to Tomato Cafe Billing API"}
