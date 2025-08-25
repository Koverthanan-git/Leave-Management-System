from fastapi import FastAPI, Request, HTTPException, Depends, status, Cookie, Form, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, FileResponse
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
import os
from starlette.middleware.sessions import SessionMiddleware
from google.oauth2 import id_token
from google_auth_oauthlib.flow import Flow
from google.auth.transport import requests as google_requests
import json
import os
import logging
import secrets
import httpx
import urllib.parse
from pathlib import Path
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from pymongo import MongoClient
from pymongo.collection import Collection
from bson import ObjectId
from jose import JWTError, jwt
from passlib.context import CryptContext
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List, Union
import uuid
from dotenv import load_dotenv

# Initialize FastAPI app
app = FastAPI()

# Configure session middleware with a secret key
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "default-secret-key-for-development"),
    session_cookie="session_id",
    max_age=3600  # 1 hour
)

# Configure templates
templates = Jinja2Templates(directory="templates")

# Load environment variables from .env file
load_dotenv()

# Configure static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Serve favicon
@app.get('/favicon.ico', include_in_schema=False)
async def favicon():
    return FileResponse(os.path.join('static', 'images', 'favicon.ico'))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

# JWT Configuration
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# Google OAuth Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")

# Path to Google OAuth credentials file
google_client_secret_path = os.path.join(os.path.dirname(__file__), 'google_client_secret.json')

# Create or update google_client_secret.json if it doesn't exist or is empty
if not os.path.exists(google_client_secret_path) or os.path.getsize(google_client_secret_path) == 0:
    google_client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "redirect_uris": [GOOGLE_REDIRECT_URI],
            "javascript_origins": ["http://localhost:8000"]
        }
    }
    with open(google_client_secret_path, 'w') as f:
        json.dump(google_client_config, f, indent=2)
    logger.info(f"Created/updated {google_client_secret_path} with provided credentials")
else:
    logger.info(f"Using existing {google_client_secret_path}")

# Initialize FastAPI app
app = FastAPI(title="Leave Management System")

# Add SessionMiddleware with a secret key - must be added before CORS middleware
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "8f42a73054b1749b8ef90f21f2c2d4c9a8b7e6f5d4c3b2a1f0e9d8c7b6a5f4e3"),
    session_cookie="sessionid",
    same_site="lax",
    https_only=False  # Set to True in production with HTTPS
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# CORS middleware - must come after SessionMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

# MongoDB Configuration
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("MONGODB_DB_NAME", "leave_management")

# Initialize MongoDB client
def init_db():
    global client, db, users_collection, leaves_collection
    try:
        # Initialize MongoDB client
        client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
        # Force connection on startup - this will raise an exception if connection fails
        client.admin.command('ping')
        logger.info("Successfully connected to MongoDB")
        
        # Get database and collections
        db = client.get_database(DB_NAME)
        users_collection = db.get_collection("users")
        leaves_collection = db.get_collection("leaves")
        
        # Create indexes if they don't exist
        users_collection.create_index("email", unique=True)
        logger.info("MongoDB collections initialized successfully")
        return True
        
    except Exception as e:
        error_msg = f"Failed to connect to MongoDB: {str(e)}"
        logger.error(error_msg)
        # Initialize empty collections to prevent None reference errors
        db = {}
        users_collection = {}
        leaves_collection = {}
        return False

# Initialize the database
if not init_db():
    logger.error("Failed to initialize database. The application may not function correctly.")
    # Don't raise an exception here to allow the app to start for testing
    # But the login will fail with a proper error message

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT Configuration
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Google OAuth2 Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")

# Remove duplicate MongoDB initialization

# Templates
templates = Jinja2Templates(directory="templates")

# Test endpoint to verify MongoDB connection
@app.get("/test-mongodb")
async def test_mongodb():
    try:
        # Test MongoDB connection
        db = client[DB_NAME]
        collections = db.list_collection_names()
        users_count = db.users.count_documents({})
        return {
            "status": "success",
            "collections": collections,
            "users_count": users_count
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Models
class TokenData(BaseModel):
    email: Optional[str] = None

class User(BaseModel):
    email: str
    full_name: str
    employee_id: str
    department: str
    is_active: bool = True
    role: str = "employee"
    google_id: Optional[str] = None
    leave_balance: Optional[Dict[str, int]] = None

# Helper functions
def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# MongoDB Configuration
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
DB_NAME = os.getenv("MONGODB_DB_NAME", "leave_management")

# Initialize MongoDB connection
try:
    logger.info(f"Connecting to MongoDB at {MONGODB_URI}...")
    client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=5000,  # 5 second timeout
        connectTimeoutMS=30000,        # 30 second connection timeout
        socketTimeoutMS=30000          # 30 second socket timeout
    )
    
    # Test the connection
    client.server_info()  # Will raise an exception if connection fails
    logger.info("Successfully connected to MongoDB")
    
    # Initialize database and collections
    db = client[DB_NAME]
    users_collection = db["users"]
    tokens_collection = db["tokens"]
    leaves_collection = db["leaves"]
    
    # Create indexes if they don't exist
    users_collection.create_index("email", unique=True)
    tokens_collection.create_index("token", unique=True)
    leaves_collection.create_index("employee_id")
    
    logger.info("MongoDB collections and indexes verified")
    
except Exception as e:
    logger.error(f"Failed to connect to MongoDB: {str(e)}")
    logger.error("Please check your MongoDB connection and try again")
    raise

# Helper function to get current user
async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = users_collection.find_one({"email": email})
    if user is None:
        raise credentials_exception
    return user

# JWT Settings
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# Google OAuth2 Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")

# Routes
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    # Redirect to the sign-in page
    return RedirectResponse(url="/signin")

@app.get("/signin", response_class=HTMLResponse)
async def signin_page(request: Request, error: Optional[str] = None):
    return templates.TemplateResponse("signin.html", {
        "request": request,
        "error": error
    })

@app.get("/signup", response_class=HTMLResponse)
async def signup_page(
    request: Request,
    google_email: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    error: Optional[str] = None
):
    # Check for Google OAuth data in query params
    google_data = {}
    if google_email:
        google_data = {
            'email': google_email,
            'first_name': first_name or '',
            'last_name': last_name or ''
        }
    
    # Check for Google OAuth data in session
    session_google_data = request.session.get('google_auth', {})
    if session_google_data and not google_data:
        google_data = {
            'email': session_google_data.get('email', ''),
            'first_name': session_google_data.get('first_name', ''),
            'last_name': session_google_data.get('last_name', '')
        }
    
    return templates.TemplateResponse(
        "signup.html",
        {
            "request": request,
            "google_data": google_data,
            "error": error
        }
    )

@app.post("/signup", response_class=JSONResponse)
async def signup(
    request: Request,
    first_name: str = Form(None),
    last_name: str = Form(None),
    email: str = Form(None),
    password: str = Form(None),
    role: str = Form(None),
    employee_id: str = Form(None),
    department: str = Form("General")
):
    # Log the incoming request data
    form_data = await request.form()
    logger.info(f"Received signup request with data: {dict(form_data)}")
    
    # Check if this is a Google OAuth signup
    try:
        google_auth = request.session.get('google_auth', {})
        is_google_signup = google_auth and google_auth.get('email') and email and google_auth.get('email').lower() == email.lower()
        logger.info(f"Google auth check - Session: {google_auth}, Email: {email}, Is Google Signup: {is_google_signup}")
    except Exception as e:
        logger.error(f"Error checking Google auth: {str(e)}", exc_info=True)
        google_auth = {}
        is_google_signup = False
    
    try:
        logger.info(f"Starting signup for email: {email}")
        
        # Basic validation with detailed error messages
        missing_fields = []
        if not first_name:
            missing_fields.append("first_name")
        if not last_name:
            missing_fields.append("last_name")
        if not email:
            missing_fields.append("email")
        if not password and not is_google_signup:  # Skip password check for Google OAuth
            missing_fields.append("password")
        if not role:
            missing_fields.append("role")
            
        if missing_fields:
            error_msg = f"Missing required fields: {', '.join(missing_fields)}"
            logger.error(error_msg)
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": error_msg},
                headers={"Content-Type": "application/json"}
            )
            
        # Validate email format
        if "@" not in email or "." not in email.split("@")[1]:
            logger.error(f"Invalid email format: {email}")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Please enter a valid email address"},
                headers={"Content-Type": "application/json"}
            )
            
        # Check password length for non-Google signup
        if not is_google_signup and (not password or len(password) < 8):
            logger.error("Password too short or missing")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Password must be at least 8 characters long"},
                headers={"Content-Type": "application/json"}
            )
            
        # Check if user already exists
        query = {"$or": [{"email": email}]}
        if google_auth and google_auth.get('google_id'):
            query["$or"].append({"google_id": google_auth.get('google_id')})
            
        logger.info(f"Checking for existing user with query: {query}")
        existing_user = users_collection.find_one(query)
        
        if existing_user:
            logger.warning(f"User with email {email} already exists")
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "This email is already registered. Please use a different email or sign in."},
                headers={"Content-Type": "application/json"}
            )
        
        # Generate employee ID if not provided
        if not employee_id:
            employee_id = f"EMP{int(time.time() * 1000)}"
        
        # Create user data with validation
        try:
            # Set is_active based on role - HR/Admin are active by default, employees are inactive
            user_role = role.lower().strip() if role else None
            is_hr_or_admin = user_role in ['hr', 'admin']
            
            user_data = {
                "email": email.lower().strip() if email else None,
                "first_name": first_name.strip() if first_name else None,
                "last_name": last_name.strip() if last_name else None,
                "full_name": f"{first_name.strip()} {last_name.strip()}" if first_name and last_name else "",
                "employee_id": employee_id or f"EMP{int(time.time() * 1000)}",
                "department": department.strip() if department else "General",
                "is_active": is_hr_or_admin,  # Only HR/Admin are active by default
                "role": user_role,
                "created_at": datetime.utcnow(),
                "leave_balance": {
                    "casual": 12,
                    "sick": 10,
                    "earned": 15,
                    "maternity": 0,
                    "paternity": 0,
                    "unpaid": 0
                }
            }
            logger.info(f"Prepared user data: {user_data}")
        except Exception as e:
            logger.error(f"Error preparing user data: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid user data provided"
            )
        
        # Add password hash if not a Google signup
        if not is_google_signup:
            user_data["hashed_password"] = get_password_hash(password)
        else:
            # Add Google ID for Google signup
            user_data["google_id"] = google_auth.get('google_id')
        
        logger.info(f"Creating user with data: {user_data}")
        
        # Insert user into database
        try:
            logger.info(f"Attempting to insert user into database: {user_data}")
            
            # Ensure we have all required fields
            required_fields = ["email", "first_name", "last_name", "role"]
            missing_fields = [field for field in required_fields if not user_data.get(field)]
            
            if missing_fields:
                error_msg = f"Missing required fields: {', '.join(missing_fields)}"
                logger.error(error_msg)
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": error_msg},
                    headers={"Content-Type": "application/json"}
                )
            
            # Check if user already exists
            existing_user = users_collection.find_one({"email": user_data["email"]})
            if existing_user:
                logger.warning(f"User with email {user_data['email']} already exists")
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "This email is already registered. Please use a different email or sign in."},
                    headers={"Content-Type": "application/json"}
                )
            
            # Insert the new user
            result = users_collection.insert_one(user_data)
            if not result.inserted_id:
                raise Exception("Failed to insert user into database - no inserted ID returned")
                
            logger.info(f"User created successfully with ID: {result.inserted_id}")
            
            # Clear the Google auth session if it exists
            if is_google_signup:
                try:
                    request.session.pop('google_auth', None)
                    logger.info("Cleared Google auth session")
                except Exception as e:
                    logger.error(f"Error clearing Google auth session: {str(e)}")
            
            # Create JWT token for auto-login
            try:
                access_token = create_access_token(data={"sub": email})
                logger.info("JWT token created successfully")
                
                # Determine redirect URL based on role
                dashboard_url = "/employee-dashboard" if role.lower() == "employee" else "/hr"
                
                # Return success response
                response_data = {
                    "message": "Account created successfully!",
                    "redirect": dashboard_url
                }
                logger.info(f"Returning success response: {response_data}")
                
                return JSONResponse(
                    status_code=status.HTTP_201_CREATED,
                    content=response_data,
                    headers={
                        "Content-Type": "application/json",
                        "Set-Cookie": f"access_token=Bearer {access_token}; HttpOnly; Path=/; SameSite=lax; Max-Age=1800"
                    }
                )
                
            except Exception as token_error:
                logger.error(f"Error creating JWT token: {str(token_error)}", exc_info=True)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Error creating authentication token"
                )
                
        except Exception as db_error:
            logger.error(f"Database error during signup: {str(db_error)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Error creating user account. Please try again."
            )
            
        except Exception as db_error:
            logger.error(f"Database error during signup: {str(db_error)}", exc_info=True)
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "Database error. Please try again."}
            )
        
    except Exception as e:
        logger.error(f"Unexpected error during signup: {str(e)}", exc_info=True)
        # Ensure we return a proper JSON response
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": f"An unexpected error occurred: {str(e)}. Please try again."},
            headers={"Content-Type": "application/json"}
        )

from config import verify_hr_credentials

@app.post("/token")
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    logger.info(f"Login attempt for user: {form_data.username}")
    
    # First, check if this is an HR user
    hr_user = verify_hr_credentials(form_data.username, form_data.password)
    if hr_user:
        logger.info(f"HR user authenticated: {form_data.username}")
        # Create a user document for HR if it doesn't exist in the database
        user = users_collection.find_one({"email": form_data.username})
        if not user:
            # Create HR user in the database if it doesn't exist
            user_data = {
                "email": form_data.username.lower().strip(),
                "full_name": hr_user["full_name"],
                "role": "hr",
                "is_active": True,
                "created_at": datetime.utcnow(),
                "leave_balance": {
                    "casual": 0,
                    "sick": 0,
                    "earned": 0,
                    "maternity": 0,
                    "paternity": 0,
                    "unpaid": 0
                }
            }
            users_collection.insert_one(user_data)
            user = users_collection.find_one({"email": form_data.username})
        return {
            "access_token": create_access_token(data={"sub": form_data.username}),
            "token_type": "bearer",
            "role": "hr"
        }
    
    # Regular user authentication
    user = users_collection.find_one({"email": form_data.username})
    
    if not user:
        logger.warning(f"User not found: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check if user is active
    if not user.get("is_active", False):
        logger.warning(f"Inactive user attempt: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account not yet approved. Please contact HR.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.get("hashed_password"):
        logger.warning(f"No password set for user: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not properly set up. Please contact support.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not verify_password(form_data.password, user["hashed_password"]):
        logger.warning(f"Invalid password for user: {form_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    logger.info(f"Successful login for user: {form_data.username}")
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["email"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

# Login endpoint
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: Optional[str] = None):
    try:
        # Initialize session if it doesn't exist
        if not request.session.get("id"):
            session_id = str(uuid.uuid4())
            request.session["id"] = session_id
            logger.info(f"New session created with ID: {session_id}")
        
        # Generate a new CSRF token for each page load
        csrf_token = secrets.token_hex(32)
        request.session["csrf_token"] = csrf_token
        
        logger.info(f"Login page requested - Session ID: {request.session.get('id')}")
        logger.info(f"Generated new CSRF token: {csrf_token}")
        
        response = templates.TemplateResponse("signin.html", {
            "request": request,
            "error": error,
            "csrf_token": csrf_token
        })
        
        # Set session cookie
        response.set_cookie(
            key="session_id",
            value=request.session["id"],
            httponly=True,
            max_age=3600 * 24 * 7,  # 1 week
            samesite="lax",
            secure=False  # Set to True in production with HTTPS
        )
        
        return response
        
    except Exception as e:
        logger.error(f"Error in login_page: {str(e)}")
        return PlainTextResponse("An error occurred while loading the login page. Please try again.", status_code=500)

import logging
from datetime import datetime
import os

# Create logs directory if it doesn't exist
os.makedirs("logs", exist_ok=True)

# Configure file handler
log_file = f"logs/app_{datetime.now().strftime('%Y%m%d')}.log"
file_handler = logging.FileHandler(log_file)
file_handler.setLevel(logging.DEBUG)
file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(file_formatter)

# Configure console handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_formatter = logging.Formatter('%(levelname)s: %(message)s')
console_handler.setFormatter(console_formatter)

# Get logger and add handlers
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
logger.addHandler(file_handler)
logger.addHandler(console_handler)

@app.post("/login")
async def login_user(request: Request):
    logger.info("\n" + "="*80)
    logger.info(f"NEW LOGIN ATTEMPT - {datetime.now().isoformat()}")
    
    try:
        # Parse form data
        form_data = await request.form()
        email = form_data.get("email", "").lower().strip()
        password = form_data.get("password", "")
        
        logger.info(f"Login attempt for email: {email}")
        
        # Verify database connection and collections
        if not all([client is not None, db is not None, users_collection is not None]) or not isinstance(users_collection, Collection):
            error_msg = "Database connection not properly initialized."
            logger.error(error_msg)
            # Try to reinitialize the database connection
            if init_db():
                logger.info("Successfully reinitialized database connection")
            else:
                return templates.TemplateResponse("signin.html", {
                    "request": request,
                    "error": "System error. Please try again later."
                }, status_code=500)
        
        # Check if user exists - using synchronous MongoDB operation
        user = users_collection.find_one({"email": email})
        if not user:
            logger.warning(f"User not found: {email}")
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": "Invalid email or password",
                "email": email
            }, status_code=400)
        
        # Get the hashed password from either 'password' or 'hashed_password' field
        stored_password = user.get("password") or user.get("hashed_password")
        if not stored_password or not verify_password(password, stored_password):
            logger.warning(f"Invalid password for user: {email}")
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": "Invalid email or password",
                "email": email
            }, status_code=400)
        
        # Create JWT token
        try:
            logger.info(f"Creating JWT token for user: {user['_id']}")
            access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
            access_token = create_access_token(
                data={"sub": str(user["_id"])},
                expires_delta=access_token_expires
            )
            logger.info("JWT token created successfully")
        except Exception as e:
            logger.error(f"Error creating JWT token: {str(e)}", exc_info=True)
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": "Authentication error. Please try again.",
                "email": email
            }, status_code=500)
        
        # Update user's last login - using synchronous MongoDB operation
        users_collection.update_one(
            {"_id": user["_id"]},
            {"$set": {"last_login": datetime.utcnow()}}
        )
        
        # Set session data
        try:
            logger.info("Setting up user session...")
            request.session["user_id"] = str(user["_id"])
            request.session["email"] = user["email"]
            logger.info(f"Session data set for user: {user['email']}")
        except Exception as e:
            logger.error(f"Error setting up session: {str(e)}", exc_info=True)
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": "Session error. Please try again.",
                "email": email
            }, status_code=500)
        request.session["role"] = user.get("role", "user")
        
        # Create response with redirect
        try:
            logger.info("Creating response with JWT token...")
            # Determine redirect URL based on user role
            if user.get("role") == "hr":
                redirect_url = "/hr"
            elif user.get("role") == "admin":
                redirect_url = "/admin"
            else:
                redirect_url = "/employee-dashboard"
                
            logger.info(f"Redirecting user with role '{user.get('role')}' to: {redirect_url}")
            response = RedirectResponse(url=redirect_url, status_code=303)
            
            # Set JWT token in HTTP-only cookie
            response.set_cookie(
                key="access_token",
                value=f"Bearer {access_token}",
                httponly=True,
                max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # Convert minutes to seconds
                secure=False,  # Set to True in production with HTTPS
                samesite="lax"
            )
            # Set user role in cookie for frontend use
            response.set_cookie(
                key="user_role",
                value=user.get("role", "user"),
                max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                secure=False,  # Set to True in production with HTTPS
                samesite="lax"
            )
            
            logger.info("Response with JWT token and user role cookie created successfully")
            return response
            
        except Exception as e:
            logger.error(f"Error creating response: {str(e)}", exc_info=True)
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": "Error creating authentication response. Please try again.",
                "email": email
            }, status_code=500)
        logger.info(f"Login successful for user: {user['email']}, redirecting to: {response.headers['Location']}")
        return response
        
    except Exception as e:
        logger.error(f"Login error: {str(e)}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": "An error occurred during login"}
        )
        
        try:
            logger.info(f"Starting authentication for: {email}")
            
            # Check if this is an HR user from config
            logger.info("1. Checking HR credentials...")
            hr_user = verify_hr_credentials(email, password)
            
            if hr_user:
                logger.info("2. HR user authenticated via config")
                logger.info(f"   HR User Details: {hr_user}")
                
                # Create a user object that matches our database schema
                user_data = {
                    "email": email,
                    "full_name": hr_user["full_name"],
                    "role": "hr",
                    "is_active": True,
                    "hashed_password": get_password_hash(password)  # Store hashed password for consistency
                }
                logger.info(f"3. Created user data: {user_data}")
                
                # Check if HR user exists in database, if not create it
                logger.info("4. Checking if HR user exists in database...")
                existing_user = users_collection.find_one({"email": email})
                logger.info(f"   Existing user from DB: {existing_user}")
                
                if not existing_user:
                    logger.info("5. HR user not in database, creating new user...")
                    try:
                        result = users_collection.insert_one(user_data)
                        logger.info(f"   Inserted new HR user with ID: {result.inserted_id}")
                        user = user_data
                    except Exception as e:
                        logger.error(f"   Error inserting HR user: {str(e)}", exc_info=True)
                        raise
                else:
                    logger.info("5. HR user exists in database, updating role if needed...")
                    try:
                        # Update existing user to ensure it has HR role
                        update_result = users_collection.update_one(
                            {"email": email},
                            {"$set": {"role": "hr", "is_active": True}}
                        )
                        logger.info(f"   Updated HR user: {update_result.modified_count} documents modified")
                        user = users_collection.find_one({"email": email})
                        logger.info(f"   Updated user data: {user}")
                    except Exception as e:
                        logger.error(f"   Error updating HR user: {str(e)}", exc_info=True)
                        raise
            else:
                logger.info("2. Not an HR user, checking regular users...")
                try:
                    # Get regular user from database
                    user = users_collection.find_one({"email": email})
                    if user:
                        logger.info(f"   Found regular user: {user['email']}")
                        # Verify password for regular users
                        if not verify_password(password, user.get("hashed_password", "")):
                            logger.warning("   Password verification failed for regular user")
                            user = None
                            error_msg = "Invalid email or password"
                            if is_json_request:
                                return JSONResponse(
                                    status_code=400,
                                    content={"detail": error_msg}
                                )
                            return templates.TemplateResponse("signin.html", {
                                "request": request,
                                "error": error_msg,
                                "email": email
                            }, status_code=400)
                    else:
                        logger.info("   No user found with that email")
                except Exception as e:
                    logger.error(f"   Error checking regular user: {str(e)}", exc_info=True)
                    raise
                
        except Exception as e:
            logger.error(f"Database error during login: {str(e)}", exc_info=True)
            error_msg = "An error occurred during login. Please try again."
            if is_json_request:
                return JSONResponse(
                    status_code=500,
                    content={"detail": error_msg}
                )
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": error_msg,
                "email": email
            }, status_code=500)
        
        if not user:
            logger.warning(f"User not found: {email}")
            error_msg = "Invalid email or password"
            if is_json_request:
                return JSONResponse(
                    status_code=400,
                    content={"detail": error_msg}
                )
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": error_msg,
                "email": email
            }, status_code=400)
        
        if not user.get("hashed_password"):
            logger.warning(f"No password set for user: {email}")
            error_msg = "Account not properly set up. Please contact support."
            if is_json_request:
                return JSONResponse(
                    status_code=400,
                    content={"detail": error_msg}
                )
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": error_msg,
                "email": email
            }, status_code=400)
        
        # Debug: Log the stored hash and input password
        logger.info(f"Verifying password for user: {email}")
        logger.info(f"Stored hash: {user['hashed_password']}")
        logger.info(f"Input password length: {len(password) if password else 0}")
        
        # Verify the password
        password_verified = verify_password(password, user["hashed_password"])
        logger.info(f"Password verification result: {password_verified}")
        
        if not password_verified:
            logger.warning(f"Invalid password for user: {email}")
            error_msg = "Invalid email or password"
            if is_json_request:
                return JSONResponse(
                    status_code=400,
                    content={"detail": error_msg}
                )
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": error_msg,
                "email": email
            }, status_code=400)
        
        # Check if user is active
        if not user.get("is_active", True):
            logger.warning(f"Login attempt for inactive user: {email}")
            error_msg = "This account has been deactivated. Please contact support."
            if is_json_request:
                return JSONResponse(
                    status_code=403,
                    content={"detail": error_msg}
                )
            return templates.TemplateResponse("signin.html", {
                "request": request,
                "error": error_msg,
                "email": email
            }, status_code=403)
        
        # Create JWT token with user role
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={
                "sub": user["email"],
                "role": user.get("role", "employee")
            }, 
            expires_delta=access_token_expires
        )
        
        # Determine redirect URL based on user role
        dashboard_url = "/hr" if user.get("role") == "hr" else "/employee-dashboard"
        logger.info(f"Login successful for {email}, redirecting to {dashboard_url}")
        
        if is_json_request:
            return JSONResponse(
                status_code=200,
                content={
                    "access_token": access_token,
                    "token_type": "bearer",
                    "redirect_url": dashboard_url
                }
            )
        
        # For form submissions, set cookie and redirect
        response = RedirectResponse(url=dashboard_url, status_code=status.HTTP_303_SEE_OTHER)
        
        # Set the access token cookie with proper attributes
        response.set_cookie(
            key="access_token",
            value=f"Bearer {access_token}",
            httponly=True,
            max_age=1800,  # 30 minutes
            samesite="lax",
            secure=False,  # Set to True in production with HTTPS
            path="/"  # Make cookie available on all paths
        )
        
        # Set a separate cookie for the user role for easier client-side checks
        response.set_cookie(
            key="user_role",
            value=user.get("role", "employee"),
            max_age=1800,  # 30 minutes
            path="/"
        )
        
        # Prepare session data
        session_data = {
            "user_email": user["email"],
            "user_role": user.get("role", "employee"),
            "full_name": user.get("full_name", ""),
            "authenticated": True
        }
        
        # Update session
        for key, value in session_data.items():
            request.session[key] = value
            
        # Ensure session is saved
        request.session.update(session_data)
        
        logger.info(f"Session data set: {session_data}")
        logger.info(f"Setting access_token cookie for {user['email']} with role {user.get('role')}")
        logger.info(f"Redirecting to: {dashboard_url}")
        
        return response
        logger.info(f"Redirecting to: {dashboard_url}")
        
        return response
        
    except HTTPException as he:
        logger.error(f"HTTP Exception during login: {he.detail}", exc_info=True)
        # Convert HTTPException to a response with the same status code and detail
        error_msg = str(he.detail)
        if is_json_request:
            return JSONResponse(
                status_code=he.status_code,
                content={"detail": error_msg}
            )
        return templates.TemplateResponse("signin.html", {
            "request": request,
            "error": error_msg,
            "email": email if 'email' in locals() else ''
        }, status_code=he.status_code)
        
    except Exception as e:
        # Log the full error with traceback
        import traceback
        error_trace = traceback.format_exc()
        logger.error(f"Unexpected error during login: {str(e)}\n{error_trace}")
        
        # More detailed error message for debugging
        error_msg = f"An unexpected error occurred: {str(e)}"
        if "password" in str(e).lower():
            error_msg = "Invalid email or password"
        elif "connection" in str(e).lower():
            error_msg = "Database connection error. Please try again later."
            
        # Return appropriate response based on request type
        if is_json_request:
            return JSONResponse(
                status_code=500,
                content={
                    "detail": error_msg,
                    "error_type": str(type(e).__name__),
                    "traceback": error_trace if app.debug else None
                }
            )
            
        # For form submissions, return the error page
        return templates.TemplateResponse("signin.html", {
            "request": request,
            "error": error_msg,
            "email": email if 'email' in locals() else ''
        }, status_code=500)

@app.get("/employee-dashboard", response_class=HTMLResponse)
async def employee_dashboard(request: Request, token: str = Cookie(None)):
    logger.info("Attempting to access employee dashboard")
    
    if not token:
        logger.warning("No token found in cookies, redirecting to login")
        return RedirectResponse(url="/login", status_code=303)
    
    try:
        # Extract token without 'Bearer ' prefix if present
        token_value = token.replace("Bearer ", "").strip()
        if not token_value:
            raise JWTError("Empty token")
            
        logger.debug(f"Token found (first 10 chars): {token_value[:10]}...")
        
        # Verify token and get user
        try:
            payload = jwt.decode(token_value, SECRET_KEY, algorithms=[ALGORITHM])
            user_email = payload.get("sub")
            user_role = payload.get("role", "employee")  # Default to employee if role not in token
            logger.info(f"Token decoded for user: {user_email} (role: {user_role})")
        except JWTError as e:
            logger.error(f"JWT decode error: {str(e)}")
            return RedirectResponse(url="/login?error=invalid_token", status_code=303)
        
        # Get user from database
        user = users_collection.find_one({"email": user_email})
        if not user:
            logger.warning(f"User not found in database: {user_email}")
            return RedirectResponse(url="/login?error=user_not_found", status_code=303)
        
        # If user is HR, redirect to HR dashboard
        if user.get("role") == "hr":
            logger.info(f"HR user {user_email} accessed employee dashboard, redirecting to HR dashboard")
            return RedirectResponse(url="/hr-dashboard", status_code=303)
            
        # Check if user is active
        if not user.get("is_active", True):
            logger.warning(f"Inactive user {user_email} attempted to access dashboard")
            return RedirectResponse(
                url="/login?error=account_inactive", 
                status_code=303
            )
            
        logger.info(f"Rendering employee dashboard for {user_email}")
        return templates.TemplateResponse(
            "employee_dashboard.html",
            {
                "request": request,
                "user": user,
                "leave_balance": user.get("leave_balance", {})
            }
        )
        
    except JWTError as e:
        logger.error(f"JWT Error in employee_dashboard: {str(e)}")
        return RedirectResponse(
            url=f"/login?error=session_expired",
            status_code=303
        )
    except Exception as e:
        logger.error(f"Unexpected error in employee_dashboard: {str(e)}", exc_info=True)
        return RedirectResponse(
            url="/login?error=server_error",
            status_code=303
        )

@app.get("/hr", response_class=HTMLResponse)
async def hr_dashboard(request: Request, token: str = Cookie(None)):
    logger.info("Attempting to access HR dashboard")
    
    # Default response for unauthorized access
    def unauthorized_response():
        response = RedirectResponse(url="/login?error=unauthorized", status_code=303)
        response.delete_cookie("access_token")
        response.delete_cookie("user_role")
        return response
    
    # Try to get user from session or token
    user = None
    if "email" in request.session:
        user_email = request.session["email"]
        user = users_collection.find_one({"email": user_email})
    elif token:
        try:
            # Extract and verify token
            token_value = token.replace("Bearer ", "").strip()
            payload = jwt.decode(
                token_value,
                SECRET_KEY,
                algorithms=[ALGORITHM],
                options={"verify_signature": True}
            )
            user_email = payload.get("sub")
            if user_email:
                user = users_collection.find_one({"email": user_email})
        except JWTError as e:
            logger.error(f"JWT Error in hr_dashboard: {str(e)}")
            return unauthorized_response()
    
    # Check if user exists and is active
    if not user:
        logger.warning("No valid user found, redirecting to login")
        return unauthorized_response()
    
    if not user.get("is_active", True):
        logger.warning(f"Inactive user {user.get('email')} attempted to access dashboard")
        return RedirectResponse(url="/login?error=account_inactive", status_code=303)
    
    # Verify HR role
    if user.get("role") != "hr":
        logger.warning(f"Non-HR user {user.get('email')} attempted to access HR dashboard")
        return RedirectResponse(url="/employee-dashboard?error=unauthorized", status_code=303)
    
    # Get data for HR dashboard
    try:
        # Get all employees
        employees = list(users_collection.find({"role": "employee"}))
        for emp in employees:
            emp['_id'] = str(emp['_id'])
        
        # Get pending leave requests
        pending_leaves = list(leaves_collection.find({"status": "pending"}))
        for leave in pending_leaves:
            leave['_id'] = str(leave['_id'])
            if 'user_id' in leave:
                leave['user_id'] = str(leave['user_id'])
        
        # Prepare user data for template
        user_data = {
            "email": user.get("email"),
            "full_name": user.get("full_name", "HR User"),
            "role": user.get("role", "hr"),
            "_id": str(user.get("_id", ""))
        }
        
        logger.info(f"Rendering HR dashboard for {user_data['email']}")
        return templates.TemplateResponse(
            "hr_dashboard.html",
            {
                "request": request,
                "user": user_data,
                "employees": employees,
                "pending_leaves": pending_leaves
            }
        )
        
    except Exception as e:
        logger.error(f"Error in HR dashboard: {str(e)}", exc_info=True)
        return RedirectResponse(url="/login?error=server_error", status_code=303)

# Google OAuth endpoints
@app.get("/auth/google")
async def google_auth():
    try:
        logger.info("Initiating Google OAuth flow...")
        logger.info(f"Using client ID: {GOOGLE_CLIENT_ID}")
        logger.info(f"Using redirect URI: {GOOGLE_REDIRECT_URI}")
        
        # Ensure the client secret file exists
        if not os.path.exists(google_client_secret_path):
            error_msg = f"Google OAuth config file not found at {google_client_secret_path}"
            logger.error(error_msg)
            return RedirectResponse(url=f"/signin?error={error_msg}")
        
        # Configure the OAuth flow
        flow = Flow.from_client_secrets_file(
            google_client_secret_path,
            scopes=[
                'openid',
                'https://www.googleapis.com/auth/userinfo.email',
                'https://www.googleapis.com/auth/userinfo.profile'
            ],
            redirect_uri=GOOGLE_REDIRECT_URI
        )
        
        # Generate the authorization URL
        logger.info("Generating authorization URL...")
        try:
            authorization_url, state = flow.authorization_url(
                access_type='offline',
                include_granted_scopes='true',
                prompt='consent',
                state=secrets.token_urlsafe(16)  # Add CSRF protection
            )
            logger.info(f"Generated authorization URL: {authorization_url}")
            return RedirectResponse(authorization_url)
            
        except Exception as auth_url_error:
            error_msg = f"Error generating authorization URL: {str(auth_url_error)}"
            logger.error(error_msg, exc_info=True)
            return RedirectResponse(url=f"/signin?error={error_msg}")
        
    except Exception as e:
        error_msg = f"Unexpected error in google_auth: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return RedirectResponse(url=f"/signin?error={error_msg}")

@app.get("/auth/google/callback")
async def google_auth_callback(request: Request, code: str = None, error: str = None, state: str = None):
    try:
        logger.info("\n=== Google OAuth Callback Started ===")
        logger.info(f"Request URL: {request.url}")
        logger.info(f"Query params: {request.query_params}")
        
        if error:
            error_msg = f"Google OAuth error: {error}"
            logger.error(error_msg)
            return RedirectResponse(url=f"/signin?error={error_msg}")
            
        if not code:
            error_msg = "No authorization code received from Google"
            logger.error(error_msg)
            error_msg += f"\nQuery params: {request.query_params}"
            return RedirectResponse(url=f"/signin?error={error_msg}")
        
        logger.info(f"Authorization code received: {code[:10]}...")
        
        try:
            # Configure the OAuth flow
            flow = Flow.from_client_secrets_file(
                google_client_secret_path,
                scopes=[
                    'openid',
                    'https://www.googleapis.com/auth/userinfo.email',
                    'https://www.googleapis.com/auth/userinfo.profile'
                ],
                redirect_uri=GOOGLE_REDIRECT_URI
            )
            
            # Exchange the authorization code for tokens
            logger.info("Exchanging authorization code for tokens...")
            try:
                flow.fetch_token(code=code)
                credentials = flow.credentials
                logger.info("Successfully obtained credentials from Google")
            except Exception as token_error:
                error_msg = f"Error exchanging code for tokens: {str(token_error)}"
                logger.error(error_msg, exc_info=True)
                return RedirectResponse(url=f"/signin?error={error_msg}")
            
            # Get user info
            logger.info("Fetching user info from Google...")
            try:
                async with httpx.AsyncClient() as client:
                    # Get user info directly from the ID token
                    try:
                        idinfo = id_token.verify_oauth2_token(
                            credentials.id_token,
                            google_requests.Request(),
                            GOOGLE_CLIENT_ID
                        )
                        logger.info(f"ID Token verified: {idinfo}")
                        
                        # Get user info from Google
                        user_info_response = await client.get(
                            "https://www.googleapis.com/oauth2/v1/userinfo",
                            headers={"Authorization": f"Bearer {credentials.token}"}
                        )
                        user_info_response.raise_for_status()
                        
                        user_info = user_info_response.json()
                        logger.info(f"User info received: {json.dumps(user_info, indent=2)}")
                        
                    except Exception as e:
                        error_msg = f"Error getting user info from Google: {str(e)}"
                        logger.error(error_msg)
                        return RedirectResponse(url=f"/signin?error={error_msg}")
                    
                    # Get email and bypass verification for development
                    email = user_info.get('email')
                    if not email:
                        error_msg = "No email found in Google user info"
                        logger.error(error_msg)
                        return RedirectResponse(url=f"/signin?error={error_msg}")
                        
                    logger.info(f"Email found (verification bypassed): {email}")
                    # Bypass email verification in development
                    user_info['email_verified'] = True
                    
                    # For all users (new or existing), redirect to signup with pre-filled data
                    logger.info(f"Redirecting to signup with Google data: {user_info['email']}")
                    email = user_info['email']
                    name_parts = user_info.get('name', '').split(' ', 1)
                    first_name = name_parts[0] if name_parts else ''
                    last_name = name_parts[1] if len(name_parts) > 1 else ''
                    
                    # Store Google ID in session for later verification
                    try:
                        # Initialize session if it doesn't exist
                        if not hasattr(request, 'session') or not request.session:
                            request.session = {}
                        
                        request.session['google_auth'] = {
                            'email': email,
                            'google_id': user_info.get('id'),
                            'first_name': first_name,
                            'last_name': last_name
                        }
                    except Exception as e:
                        logger.error(f"Error setting session data: {str(e)}")
                        # Continue without session data if there's an error
                    
                    # Redirect to signup with pre-filled data
                    return RedirectResponse(
                        url=f"/signup?google_email={email}&first_name={first_name}&last_name={last_name}"
                    )
                
            except Exception as user_info_error:
                error_msg = f"Error fetching user info: {str(user_info_error)}"
                logger.error(error_msg, exc_info=True)
                return RedirectResponse(url=f"/signin?error={error_msg}")
                
        except Exception as flow_error:
            error_msg = f"Error in OAuth flow: {str(flow_error)}"
            logger.error(error_msg, exc_info=True)
            return RedirectResponse(url=f"/signin?error={error_msg}")
            
    except Exception as e:
        error_msg = f"Unexpected error in google_auth_callback: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return RedirectResponse(url=f"/signin?error={error_msg}")
    finally:
        logger.info("=== Google OAuth Callback Completed ===\n")

# API Endpoints
@app.get("/api/me")
async def get_current_user_endpoint(current_user: dict = Depends(get_current_user)):
    return {
        "email": current_user["email"],
        "full_name": current_user["full_name"],
        "employee_id": current_user["employee_id"],
        "department": current_user["department"],
        "role": current_user["role"],
        "leave_balance": current_user.get("leave_balance", {})
    }

@app.post("/api/leave/apply")
async def apply_for_leave(leave_data: dict, current_user: dict = Depends(get_current_user)):
    # This would integrate with the MCP leave manager
    pass

@app.get("/api/leave/balance")
async def get_leave_balance(current_user: dict = Depends(get_current_user)):
    return {"leave_balance": current_user.get("leave_balance", {})}

@app.get("/api/leave/history")
async def get_leave_history(current_user: dict = Depends(get_current_user)):
    leaves = list(leaves_collection.find({"employee_id": current_user["employee_id"]}))
    for leave in leaves:
        leave["_id"] = str(leave["_id"])
    return {"leaves": leaves}

# Admin endpoints
@app.get("/api/admin/leaves")
async def get_all_leaves(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "hr":
        raise HTTPException(status_code=403, detail="Not authorized")
    
    leaves = list(leaves_collection.find({}))
    for leave in leaves:
        leave["_id"] = str(leave["_id"])
    return {"leaves": leaves}

@app.get("/create-test-user")
async def create_test_user():
    """Create a test user for development purposes"""
    test_email = "test@example.com"
    test_password = "test123"
    
    # Check if test user already exists
    if users_collection.find_one({"email": test_email}):
        return {"message": "Test user already exists", "email": test_email, "password": test_password}
    
    # Create test user
    hashed_password = get_password_hash(test_password)
    user_data = {
        "email": test_email,
        "full_name": "Test User",
        "employee_id": "TEST001",
        "department": "Testing",
        "hashed_password": hashed_password,
        "role": "employee",
        "leave_balance": {
            "casual": 12,
            "sick": 10,
            "earned": 15,
            "maternity": 0,
            "paternity": 0,
            "unpaid": 0
        }
    }
    
    users_collection.insert_one(user_data)
    return {"message": "Test user created", "email": test_email, "password": test_password}

# Test endpoint for debugging
@app.get("/test-auth")
async def test_auth():
    return {
        "message": "Test endpoint is working!",
        "google_client_id": GOOGLE_CLIENT_ID,
        "google_auth_url": "/auth/google"
    }

@app.get("/test-db")
async def test_db_connection():
    """Test endpoint to verify MongoDB connection"""
    try:
        # Test the connection by pinging the database
        client.admin.command('ping')
        
        # Try basic operations
        users_count = users_collection.count_documents({})
        return {
            "status": "success",
            "database": DB_NAME,
            "users_count": users_count,
            "message": "Successfully connected to MongoDB"
        }
    except Exception as e:
        logger.error(f"Database connection test failed: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Database connection failed: {str(e)}"
        )

@app.get("/api/pending-employees")
async def get_pending_employees(current_user: dict = Depends(get_current_user)):
    # Check if current user is HR
    if current_user.get("role") != "hr":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR can view pending employees"
        )
    
    # Find all inactive employees
    pending_employees = list(users_collection.find(
        {"is_active": False},
        {"_id": 0, "email": 1, "full_name": 1, "employee_id": 1, "department": 1, "created_at": 1}
    ))
    
    return JSONResponse(content=pending_employees)


@app.post("/api/approve-employee/{employee_email}")
async def approve_employee(
    employee_email: str,
    current_user: dict = Depends(get_current_user)
):
    # Check if current user is HR
    if current_user.get("role") != "hr":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR can approve employees"
        )
    
    # Update the employee's status to active
    result = users_collection.update_one(
        {"email": employee_email, "is_active": False},  # Only update if currently inactive
        {"$set": {"is_active": True, "updated_at": datetime.utcnow()}}
    )
    
    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found or already approved"
        )
    
    logger.info(f"Employee {employee_email} approved by HR {current_user.get('email')}")
    return {"status": "success", "message": "Employee approved successfully"}


@app.get("/test-db")
async def test_db_connection():
    """Test endpoint to verify MongoDB connection and collections"""
    try:
        # Test connection
        client.server_info()
        
        # Test collections
        collections = {
            'users': users_collection.name if users_collection else None,
            'tokens': tokens_collection.name if tokens_collection else None,
            'leaves': leaves_collection.name if leaves_collection else None
        }
        
        # Test a sample query
        user_count = users_collection.count_documents({})
        
        return {
            "status": "success",
            "database": db.name,
            "collections": collections,
            "user_count": user_count,
            "connection": "OK"
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "connection": "FAILED"
        }

@app.get("/create-test-user")
async def create_test_user_endpoint():
    """Endpoint to create a test user for development"""
    try:
        # Check if test user already exists
        test_user = await users_collection.find_one({"email": "test@example.com"})
        if test_user:
            return {"status": "success", "message": "Test user already exists", "email": "test@example.com", "password": "testpassword"}
        
        # Create test user
        hashed_password = get_password_hash("testpassword")
        user_data = {
            "email": "test@example.com",
            "hashed_password": hashed_password,
            "full_name": "Test User",
            "employee_id": "EMP001",
            "department": "IT",
            "role": "employee",
            "is_active": True,
            "leave_balance": {"sick": 10, "casual": 12, "earned": 15}
        }
        
        # Insert test user
        result = await users_collection.insert_one(user_data)
        if not result.inserted_id:
            return {"status": "error", "message": "Failed to create test user"}
            
        return {
            "status": "success",
            "message": "Test user created successfully",
            "email": "test@example.com",
            "password": "testpassword"
        }
        
    except Exception as e:
        return {"status": "error", "message": f"Error creating test user: {str(e)}"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
