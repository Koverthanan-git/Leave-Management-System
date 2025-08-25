from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from enum import Enum

class UserRole(str, Enum):
    EMPLOYEE = "employee"
    HR = "hr"
    ADMIN = "admin"

class LeaveStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

class User(BaseModel):
    user_id: str
    email: str
    name: str
    role: UserRole = UserRole.EMPLOYEE
    leave_balance: int = 20  # Default leave balance
    is_active: bool = False  # New users are inactive by default
    disabled: bool = False

class LeaveRequest(BaseModel):
    id: str = Field(default_factory=lambda: str(ObjectId()))
    user_id: str
    start_date: datetime
    end_date: datetime
    reason: str
    status: LeaveStatus = LeaveStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class TokenData(BaseModel):
    email: Optional[str] = None
