"""Auth API with user roles. Reuses the project's MongoDB (dark_web_db).

Install:  python -m pip install -r requirements.txt
Run:      python auth_api.py
.env:     JWT_SECRET=...   MONGO_URI=...   ADMIN_EMAILS=you@example.com,friend@example.com
"""
import datetime as dt
import os
from typing import Literal

import bcrypt
import jwt
from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from pymongo import MongoClient

load_dotenv()

JWT_SECRET = os.environ.get("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("Set JWT_SECRET in the .env file before starting the API.")

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
# Emails listed here become admins when they register or sign in.
ADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}

users = MongoClient(MONGO_URI)["dark_web_db"]["users"]
users.create_index("email", unique=True)

Role = Literal["admin", "investigator", "analyst", "researcher"]
SelfRole = Literal["investigator", "analyst", "researcher"]  # admin can't be self-selected
OrgType = Literal["law_enforcement", "cybersecurity", "academic", "other"]

app = FastAPI(title="Dark Web Investigator Auth")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
bearer = HTTPBearer()


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: SelfRole = "researcher"
    org_type: OrgType = "other"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RoleIn(BaseModel):
    role: Role


def public(u):
    return {
        "id": str(u["_id"]),
        "name": u["name"],
        "email": u["email"],
        "role": u.get("role", "researcher"),
        "org_type": u.get("org_type", "other"),
    }


def make_token(u):
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)
    return jwt.encode({"sub": str(u["_id"]), "exp": exp}, JWT_SECRET, algorithm="HS256")


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterIn):
    email = body.email.lower()
    if users.find_one({"email": email}):
        raise HTTPException(409, "An account with this email already exists.")
    hashed = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt())
    doc = {
        "name": body.name.strip(),
        "email": email,
        "password": hashed,
        "role": "admin" if email in ADMIN_EMAILS else body.role,
        "org_type": body.org_type,
        "created_at": dt.datetime.now(dt.timezone.utc),
    }
    doc["_id"] = users.insert_one(doc).inserted_id
    return {"token": make_token(doc), "user": public(doc)}


@app.post("/api/auth/login")
def login(body: LoginIn):
    email = body.email.lower()
    u = users.find_one({"email": email})
    if not u or not bcrypt.checkpw(body.password.encode(), u["password"]):
        raise HTTPException(401, "Email or password is incorrect.")
    if email in ADMIN_EMAILS and u.get("role") != "admin":
        users.update_one({"_id": u["_id"]}, {"$set": {"role": "admin"}})
        u["role"] = "admin"
    return {"token": make_token(u), "user": public(u)}


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        uid = jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has expired. Sign in again.")
    u = users.find_one({"_id": ObjectId(uid)})
    if not u:
        raise HTTPException(401, "Account not found.")
    return u


def require_admin(u=Depends(current_user)):
    if u.get("role") != "admin":
        raise HTTPException(403, "Only admins can do this.")
    return u


@app.get("/api/auth/me")
def me(u=Depends(current_user)):
    return public(u)


@app.get("/api/admin/users")
def list_users(_=Depends(require_admin)):
    return [public(u) for u in users.find().sort("created_at", -1)]


@app.patch("/api/admin/users/{user_id}/role")
def set_role(user_id: str, body: RoleIn, admin=Depends(require_admin)):
    if str(admin["_id"]) == user_id:
        raise HTTPException(400, "You can’t change your own role.")
    try:
        result = users.update_one({"_id": ObjectId(user_id)}, {"$set": {"role": body.role}})
    except InvalidId:
        raise HTTPException(404, "User not found.")
    if not result.matched_count:
        raise HTTPException(404, "User not found.")
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("auth_api:app", host="127.0.0.1", port=8000, reload=True)