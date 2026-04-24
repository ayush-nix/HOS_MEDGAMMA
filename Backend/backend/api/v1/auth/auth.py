from fastapi import APIRouter, Depends, HTTPException, status, Response, Request, Form, WebSocket, WebSocketDisconnect
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, cast, Date
from datetime import timedelta, datetime, date, timezone
from jose import jwt, JWTError

from db.session import get_db, engine, SessionLocal
from core.config import settings
from api.v1.auth.models import User, LoginEvent, UserSessionHistory
from api.v1.auth.schemas import UserCreate, UserRead, PasswordReset, PasswordReset_by_admin
from api.v1.auth.user import user_crud
from api.v1.auth.dependencies import admin_required,admin_or_subadmin_required,get_current_active_user

from api.v1.auth.security import create_access_token, verify_password_hash, create_refresh_token
from api.v1.auth.session_manager import SessionManager
from api.v1.auth.login_security import LoginSecurity
import structlog
import httpx
import hashlib
import base64
import uuid
import urllib.parse
import xml.etree.ElementTree as ET
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad, unpad
from Crypto.Random import get_random_bytes
import json
import asyncio

logger = structlog.get_logger()

# Inactivity timeout in minutes (30 minutes)
INACTIVITY_TIMEOUT_MINUTES = 30

router = APIRouter(prefix="/api/v1/auth")

# WebSocket connection manager: user_id -> list of active WebSockets (multiple tabs)
active_connections: dict[str, list[WebSocket]] = {}

# Presence WebSocket connections for analytics dashboard
presence_connections: list[WebSocket] = []
# Cached active user snapshot to avoid per-client DB polling in heartbeat loops
presence_active_users_snapshot: list[str] = []

# Lock for thread-safe operations on active_connections
active_connections_lock = asyncio.Lock()


async def check_inactive_users():
    """Background task to check and mark users inactive after 30 minutes of inactivity"""
    while True:
        try:
            await asyncio.sleep(60)  # Check every minute
            
            cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=INACTIVITY_TIMEOUT_MINUTES)
            
            async with SessionLocal() as db:
                from sqlalchemy import update as sql_update, and_, text
                
                # Find users who are marked active but haven't had activity for 30 minutes
                # and don't have active WebSocket connections
                stmt = text("""
                    SELECT id FROM users 
                    WHERE is_active = True 
                    AND (last_activity_at < :cutoff OR last_activity_at IS NULL)
                    AND current_session_id IS NOT NULL
                """)
                result = await db.execute(stmt, {"cutoff": cutoff_time})
                inactive_users = [row[0] for row in result.fetchall()]
                
                users_to_deactivate: list[str] = []
                for user_id in inactive_users:
                    # Skip if user has active WebSocket connection
                    if user_id in active_connections and active_connections[user_id]:
                        continue

                    users_to_deactivate.append(user_id)

                if users_to_deactivate:
                    now_utc = datetime.now(timezone.utc)
                    # Mark inactive users in bulk to reduce transaction overhead
                    stmt_hist = sql_update(UserSessionHistory).where(
                        and_(
                            UserSessionHistory.user_id.in_(users_to_deactivate),
                            UserSessionHistory.logout_time == None
                        )
                    ).values(logout_time=now_utc)
                    await db.execute(stmt_hist)

                    stmt_user = sql_update(User).where(User.id.in_(users_to_deactivate)).values(
                        is_active=False,
                        current_session_id=None,
                        last_logout_at=now_utc
                    )
                    await db.execute(stmt_user)
                    await db.commit()

                    logger.info(
                        "Users marked inactive due to 30-minute inactivity timeout",
                        count=len(users_to_deactivate),
                    )

                    await broadcast_presence_update()
                    
        except Exception as e:
            logger.error(f"Error in inactivity checker: {str(e)}")


@router.websocket("/ws/logout")
async def websocket_logout_endpoint(websocket: WebSocket):
    """WebSocket endpoint for logout notifications"""
    await websocket.accept()
    user_id = None
    try:
        # Receive user_id from client
        data = await websocket.receive_text()
        user_data = json.loads(data)
        user_id = user_data.get("user_id")
        
        if user_id:
            if user_id not in active_connections:
                active_connections[user_id] = []
            
            active_connections[user_id].append(websocket)
            logger.info(f"WebSocket connection added for user {user_id}", total_connections=len(active_connections[user_id]))
            
            # Update user status in DB
            async with SessionLocal() as db_session:
                from sqlalchemy import update as sql_update
                stmt = sql_update(User).where(User.id == user_id).values(
                    is_active=True,
                    last_activity_at=datetime.now(timezone.utc)
                )
                await db_session.execute(stmt)
                await db_session.commit()
                logger.info("User marked as active via WebSocket connection", user_id=user_id)
            
            # Broadcast presence update to analytics dashboard
            await broadcast_presence_update()

            # Keep connection alive
            while True:
                await websocket.receive_text()
        

    except WebSocketDisconnect:
        if user_id and user_id in active_connections:
            async with active_connections_lock:
                if websocket in active_connections[user_id]:
                    active_connections[user_id].remove(websocket)
                
                # If no more active connections for this user, wait for a grace period
                if not active_connections[user_id]:
                    del active_connections[user_id]
                    logger.info(f"Last WebSocket disconnected for user {user_id}, waiting grace period")
                    
                    # Start a background task to mark inactive after 10 seconds
                    async def delayed_cleanup(uid):
                        await asyncio.sleep(10)  # 10s grace period for refresh/tab switch
                        # Re-check active_connections under lock to avoid race conditions
                        async with active_connections_lock:
                            if uid not in active_connections or not active_connections.get(uid):
                                async with SessionLocal() as db:
                                    from sqlalchemy import update as sql_update, and_
                                    # 1. Update UserSessionHistory first - only update sessions without logout_time
                                    stmt_hist = sql_update(UserSessionHistory).where(
                                        and_(
                                            UserSessionHistory.user_id == uid,
                                            UserSessionHistory.logout_time == None
                                        )
                                    ).values(
                                        logout_time=datetime.now(timezone.utc)
                                    )
                                    await db.execute(stmt_hist)

                                    # 2. Update User table - mark as inactive
                                    stmt = sql_update(User).where(User.id == uid).values(
                                        current_session_id=None,
                                        is_active=False,
                                        last_logout_at=datetime.now(timezone.utc)
                                    )
                                    await db.execute(stmt)
                                    await db.commit()
                                    logger.info("User session closed and marked as inactive after grace period", user_id=uid)
                                    
                                    # Broadcast presence update to analytics dashboard
                                    await broadcast_presence_update()
                            else:
                                logger.info("User reconnected during grace period, keeping active", user_id=uid)
                    
                    asyncio.create_task(delayed_cleanup(user_id))
                else:
                    logger.info(f"One WebSocket disconnected for user {user_id}, {len(active_connections[user_id])} remain")

    except Exception as e:
        logger.error(f"WebSocket error: {str(e)}")
        if user_id and user_id in active_connections:
            if websocket in active_connections[user_id]:
                active_connections[user_id].remove(websocket)
            if not active_connections[user_id]:
                # We don't do grace period on unexpected errors to be safe, or we could
                del active_connections[user_id]


@router.websocket("/ws/presence")
async def websocket_presence_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time active user presence updates"""
    await websocket.accept()
    logger.info("Presence WebSocket handshake successful")
    try:
        # Add to presence connections
        presence_connections.append(websocket)
        logger.info(f"Presence WebSocket connected. Total connections: {len(presence_connections)}")
        
        # Immediate initial sync
        async with SessionLocal() as db_session:
            from sqlalchemy import text
            query = text("""
                SELECT id FROM users 
                WHERE current_session_id IS NOT NULL AND is_active = True
            """)
            result = await db_session.execute(query)
            active_users = [row[0] for row in result.fetchall()]
            global presence_active_users_snapshot
            presence_active_users_snapshot = active_users
            
            await websocket.send_text(json.dumps({
                "active_users": active_users
            }))
            logger.debug("Initial presence state sent to new client", count=len(active_users))
        
        # Keep connection alive and handle periodic updates
        while True:
            try:
                # Wait for any client message (or just keep connection open)
                # Clients typically don't send anything here, so we use timeout for heartbeats
                await asyncio.wait_for(websocket.receive_text(), timeout=45.0)
                
            except asyncio.TimeoutError:
                # Periodic heartbeat uses cached snapshot to avoid one DB query per client
                await websocket.send_text(json.dumps({
                    "active_users": presence_active_users_snapshot
                }))
                    
            except WebSocketDisconnect:
                logger.info("Presence WebSocket client disconnected normally")
                break
            except Exception as loop_error:
                logger.error(f"Error in presence update loop: {str(loop_error)}")
                break
                    
    except Exception as e:
        logger.error(f"Presence WebSocket fatal error: {str(e)}")
    finally:
        # Remove from presence connections
        if websocket in presence_connections:
            presence_connections.remove(websocket)
        logger.info(f"Presence client removed. Remaining listeners: {len(presence_connections)}")


async def broadcast_presence_update():
    """Broadcast active users update to all connected presence WebSocket clients"""
    if not presence_connections:
        return
        
    try:
        from sqlalchemy import text
        async with SessionLocal() as db_session:
            query = text("""
                SELECT id FROM users 
                WHERE current_session_id IS NOT NULL AND is_active = True
            """)
            result = await db_session.execute(query)
            active_users = [row[0] for row in result.fetchall()]
            global presence_active_users_snapshot
            presence_active_users_snapshot = active_users
            
            message = json.dumps({"active_users": active_users})
            
            # Send to all connected presence clients
            disconnected = []
            for ws in presence_connections:
                try:
                    await ws.send_text(message)
                except Exception:
                    disconnected.append(ws)
            
            # Remove disconnected clients
            for ws in disconnected:
                if ws in presence_connections:
                    presence_connections.remove(ws)
                    
    except Exception as e:
        logger.error(f"Failed to broadcast presence update: {str(e)}")



@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register_admin(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    """Register with SHA256 password hash from frontend"""
    logger.info("Registering user", user_id=user_data.id, role=user_data.role)
    try:
        user = await user_crud.create_user(db, user_data)
        logger.info("User registered successfully", user_id=user.id)
        return UserRead.model_validate(user)
    except ValueError as e:
        logger.warning("User registration failed", user_id=user_data.id, error=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/daily_active_users")
async def get_daily_active_users(
    db: AsyncSession = Depends(get_db)
):
    """Get count of distinct users who logged in today"""
    today = date.today()
    # Query to count distinct users who logged in today
    result = await db.execute(
        select(func.count(func.distinct(User.id)))
        .where(cast(User.last_login_at, Date) == today)
    )
    count = result.scalar() or 0
    logger.info("Fetched daily active users count", count=count, date=today)
    return {"count": count, "date": str(today)}
    

@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
    # _: User = Depends(admin_required),
):
    logger.info("Creating user", user_id=user_data.id, role=user_data.role)
    try:
        user = await user_crud.create_user(db, user_data)
        logger.info("User created successfully", user_id=user.id)
        return UserRead.model_validate(user)
    except ValueError as e:
        logger.warning("User creation failed", user_id=user_data.id, error=str(e))
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/users/{user_id}/reset-password")
async def reset_password_admin(
    user_id: str,
    data: PasswordReset_by_admin,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_required),
):
    """Admin resets password - expects SHA256 hash from frontend"""
    logger.info("Resetting password by admin", user_id=user_id)
    user = await user_crud.update_password(db, user_id, data.new_password)
    if not user:
        logger.warning("User not found for password reset", user_id=user_id)
        raise HTTPException(status_code=404, detail="User not found.")
    logger.info("Password reset successfully by admin", user_id=user_id)
    return {"message": "Password reset successfully."}

from pathlib import Path

@router.post("/iam/login")
async def iam_login(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """IAM login endpoint that handles SAML decryption and authentication"""
   
    try:
        form_data = await request.form()
        saml_response = form_data.get('SAMLResponse')
        if not saml_response:
            logger.warning("IAM login: No SAMLResponse provided")
            return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
        
        # Decrypt SAML response
        # Split by 'YWxwaGE=' (base64 encoded 'alpha')
        string1, string2 = saml_response.split('YWxwaGE=')
        signature = base64.b64decode(string2)
        # Load private key for decryption
        KEY_FILE = 'ssl/ekam.army.mil.key'  # Update path as needed
        with open(KEY_FILE, "rb") as f:
            private_key = RSA.import_key(f.read())
        
        # Decrypt signature to get AES key
        cipher_rsa = PKCS1_v1_5.new(private_key)
        decrypted_signature = cipher_rsa.decrypt(signature, None)
        key = decrypted_signature[:32]  # First 32 bytes are the AES key
        # Decrypt the SAML response
        cipher = AES.new(key, AES.MODE_ECB)
        decrypted_string1 = cipher.decrypt(base64.b64decode(string1))
        # Remove padding
        try:
            decrypted_string1 = unpad(decrypted_string1, AES.block_size)
        except:
            pass  # If unpadding fails, try without
        final_result = base64.b64decode(decrypted_string1.decode('utf-8'))
        
        # Parse XML
        root = ET.fromstring(final_result)
        
        # Extract user_name and Application_Role
        user_name_element = root.find('.//{urn:oasis:names:tc:SAML:2.0:assertion}Attribute[@Name="user_name"]/{urn:oasis:names:tc:SAML:2.0:assertion}AttributeValue')
        role_name_element = root.find('.//{urn:oasis:names:tc:SAML:2.0:assertion}Attribute[@Name="Application_Role"]/{urn:oasis:names:tc:SAML:2.0:assertion}AttributeValue')
        
        user_name = user_name_element.text if user_name_element is not None else None
        role_name = role_name_element.text if role_name_element is not None else None
        
        if not user_name or not role_name:
            logger.warning("IAM login: Missing user_name or Application_Role in SAML response")
            return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
        
        # Validate role
        roles = ["admin", "user"]
        role = role_name.lower()
        if role not in roles:
            logger.warning(f"IAM login: Invalid role {role_name}")
            return HTMLResponse(
                content="<div style='text-align : center;'><h1>400</h1> <h4>Something Wrong...</h4> <p>close tab</p> </div>",
                status_code=400
            )
        
        user_id = user_name
        domain_name = user_name
        app_name = "EKAM AI"
        app_role_name = role_name
        url_target= 'https://ekam.army.mil'
        
        # Hash password (using a default password for IAM users)
        password = "Dgis@123"  # Default password for IAM users
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        # Check if user exists
        user = await user_crud.get_by_id(db, user_id)
          # Save/Update SAMLResponse for the user
        from sqlalchemy import update as sql_update
        if user:
            stmt = sql_update(User).where(User.id == user_id).values(saml_response=saml_response)
            await db.execute(stmt)
            await db.commit()
            logger.info("SAMLResponse updated for user", user_id=user_id)

        CA_BUNDLE=(Path("/app/ssl/ekam.army.mil.pem"))
        # async with httpx.AsyncClient(verify=str(CA_BUNDLE)) as client:
        async with httpx.AsyncClient() as client:
            # If user doesn't exist, register them first
            if not user:
                logger.info("IAM login: User not found, registering user", user_id=user_id, role=role)
                try:
                    register_response = await client.post(
                        "http://backend:8000/api/v1/auth/register",
                        json={
                            "id": user_id,
                            "password": password_hash,
                            "role": role,
                        },
                        headers={
                            "Content-Type": "application/json",
                        }
                    )
                    
                    if register_response.status_code not in [200, 201]:
                        logger.warning(f"IAM registration failed with status {register_response.status_code}")
                        return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
                    logger.info("IAM: User registered successfully", user_id=user_id)
                    
                    # Save SAMLResponse for newly registered user
                    from sqlalchemy import update as sql_update
                    stmt = sql_update(User).where(User.id == user_id).values(saml_response=saml_response)
                    await db.execute(stmt)
                    await db.commit()
                    logger.info("SAMLResponse saved for new user", user_id=user_id)
                except Exception as e:
                    logger.error(f"IAM registration exception: {str(e)}")
                    return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
            
            # In any case, call login endpoint
            logger.info("IAM login: Calling login endpoint", user_id=user_id)
            try:
                login_response = await client.post(
                    "http://backend:8000/api/v1/auth/login",
                    data={
                        "username": user_id,
                        "password": password_hash,
                        "role": role,
                    }
                )
                if login_response.status_code != 200:
                    logger.warning(f"IAM login failed with status {login_response.status_code}")
                    return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
                
                # # Confirm login with IAM
                # try:
                #     confirm_url = f"https://iam2.army.mil/IAM/singleAppConfirmLoginResponse.htm?domainName={domain_name}&appName={app_name}&appRoleName={app_role_name}"
                #     # confirm_url="https://iam2.army.mil/IAM/singleAppConfirmLoginResponse.htm?domainName=iam_test&appName=EKAM%20AI&appRoleName=User&targetURL=https%3A%2F%2Fekam.army.mil"
                #     async with httpx.AsyncClient(verify=False, follow_redirects=True, timeout=5) as client:
                #         response = await client.get(confirm_url)

                # except httpx.RequestError as e:
                #     logger.warning(f"IAM confirm login exception: {str(e)}")
                
                # Create redirect response
                redirect = RedirectResponse(url="https://ekam.army.mil/dashboard", status_code=302)
                # Extract cookies from the internal login response and forward them to the client
                if hasattr(login_response, 'cookies') and login_response.cookies:
                    for cookie_name, cookie_value in login_response.cookies.items():
                        redirect.set_cookie(
                            cookie_name,
                            cookie_value,
                            httponly=True,
                            samesite="Lax",
                            path="/",
                            max_age=3000 * 60,  # 3000 minutes
                        )
                        logger.info(f"IAM: Forwarded cookie: {cookie_name}")
                
                
                # except Exception as e:
                #     logger.warning(f"IAM confirm login exception: {str(e)}")
                return redirect
                
            except Exception as e:
                logger.error(f"IAM login exception: {str(e)}")
                return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)
    
    except Exception as e:
        logger.error(f"IAM login error: {str(e)}")
        return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)


@router.get("/iam/login")
async def iam_login_get():
    """Redirect to IAM if accessed via GET"""
    return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)

@router.get("/iam/saml-response/{user_id}")
async def get_saml_response(
    user_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get the SAMLResponse for a specific user by user_id"""
    user = await user_crud.get_by_id(db, user_id)
    
    if not user:
        logger.warning("User not found", user_id=user_id)
        raise HTTPException(status_code=404, detail="User not found")
    
    if not user.saml_response:
        logger.warning("No SAMLResponse found for user", user_id=user_id)
        raise HTTPException(status_code=404, detail="SAMLResponse not found for this user")
    
    logger.info("SAMLResponse retrieved for user", user_id=user_id)
    return {"user_id": user_id, "saml_response": user.saml_response}

@router.post("/login")
async def login(
    response: Response,
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Login with SHA256 password hash from frontend. form_data.username should be the user ID (string).
    Role is required. If user doesn't exist, register the user automatically."""
    user_id = form_data.username  # User ID is now a string
    
    # Get role from form data (required)
    form_dict = await request.form()
    role = form_dict.get("role")
    
    if not role:
        logger.warning("Login attempt without role", user_id=user_id)
        raise HTTPException(status_code=400, detail="Role is required for login.")
    
    # Validate role
    if role not in ["admin", "user"]:
        logger.warning("Invalid role provided", user_id=user_id, role=role)
        raise HTTPException(status_code=400, detail="Role must be either 'admin' or 'user'.")
    
    logger.info("User attempting login", user_id=user_id, role=role)
    
    # Get user first to check if they exist
    user = await user_crud.get_by_id(db, user_id)
    
    # If user doesn't exist, register them with the provided role
    if not user:
        logger.info("User not found, attempting auto-registration", user_id=user_id, role=role)
        try:
            from api.v1.auth.schemas import UserCreate
            user_data = UserCreate(id=user_id, role=role, password=form_data.password)
            user = await user_crud.create_user(db, user_data)
            logger.info("User auto-registered during login", user_id=user.id, role=user.role)
        except ValueError as e:
            logger.warning("Auto-registration failed", user_id=user_id, error=str(e))
            raise HTTPException(status_code=400, detail=str(e))
    
    # Check lockout before authentication
    if user:
        is_locked, lock_message = await LoginSecurity.check_account_lockout(db, user)
        if is_locked:
            logger.warning("Login blocked - account locked", user_id=user_id)
            raise HTTPException(status_code=403, detail=lock_message)
    
    # Authenticate with SHA256 hash (form_data.password contains the hash)
    user = await user_crud.authenticate(db, user_id, form_data.password)
    if not user:
        logger.warning("Invalid login attempt", user_id=user_id)
        raise HTTPException(status_code=401, detail="Invalid user ID or password.")

    # Update role if SAML provided a different role (same user can login as user or admin)
    if user.role != role:
        logger.info("Updating user role from SAML", user_id=user_id, old_role=user.role, new_role=role)
        user = await user_crud.update_role(db, user_id, role)
        if not user:
            logger.warning("Failed to update user role", user_id=user_id)
            raise HTTPException(status_code=500, detail="Failed to update user role.")
    
    # Create session
    session_id = await SessionManager.create_user_session(db, user)
    
    # Create tokens with session_id (30 minutes expiry) - user.id is already a string
    access_token = create_access_token(
        {"sub": user.id, "role": user.role, "session_id": session_id},
        timedelta(minutes=3000),
    )
    refresh_token = create_refresh_token(
        {"sub": user.id, "role": user.role, "session_id": session_id},
        timedelta(minutes=3000)
    )

    response.set_cookie(
        "access_token",
        access_token,
        httponly=True,
        max_age=3000 * 60,  # 30 minutes in seconds
        samesite="Lax",
    )
    response.set_cookie(
        "refresh_token",
        refresh_token,
        httponly=True,
        max_age=3000 * 60,  # 30 minutes in seconds
        samesite="Lax",
    )

    logger.info("Login successful", user_id=user.id)
    return {
        "message": "Login successful",
        "id": user.id,
        "role": user.role,
    }


@router.get("/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_active_user),
):
    """Get current user information from cookies"""
    logger.info("Fetching current user info", user_id=current_user.id)
    return {
        "message": "User info retrieved",
        "id": current_user.id,
        "role": current_user.role,
    }

@router.get("/iam/logout")
@router.post("/iam/logout")
async def iamlogout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """IAM logout endpoint that handles SAML encryption and redirects to IAM"""
    try:
        # Get user from current_user (from cookies)
        user_id = current_user.id if current_user else None
        
        # Get SAMLRequest from query params (for GET) or form (for POST)
        saml_request = None
        
            
        
        # Create logout response XML
        current_date = datetime.utcnow()
        format_date = current_date.strftime("%Y-%m-%dT%H:%M:%SZ")
        
        logout_response = f'''<samlp:LogoutResponse xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol"
        xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion"
        ID="EkamEntityId" Version="2.0" IssueInstant="{format_date}"
        Destination="https://iam2.army.mil/IAM/logout"
        InResponseTo="emIDAMEntityId01">
        <saml:Issuer>EkamEntityId</saml:Issuer>
        <samlp:Status>
            <samlp:StatusCode Value="urn:oasis:names:tc:SAML:2.0:status:Success" />
        </samlp:Status>
        </samlp:LogoutResponse>'''
        
        # Encrypt the logout response
        log_request = base64.b64encode(logout_response.encode('utf-8'))
        padded_xml = pad(log_request, AES.block_size)
        random_key = get_random_bytes(32)
        cipher = AES.new(random_key, AES.MODE_ECB)
        encrypted_string = cipher.encrypt(padded_xml)
        
        # Load certificate for RSA encryption
        CERT_FILE = 'iam/class3.cer'  # Update path as needed
        with open(CERT_FILE, "rb") as f:
            private_key = RSA.import_key(f.read())
        
        # Encrypt the random key with RSA
        cipher_rsa = PKCS1_v1_5.new(private_key)
        encrypted_random = cipher_rsa.encrypt(random_key)
        random_base = base64.b64encode(encrypted_random)
        
        # Combine encrypted data with 'alpha' separator
        alpha_c = base64.b64encode('alpha'.encode('utf-8'))
        base64_encrypt = base64.b64encode(encrypted_string)
        final_logout = base64_encrypt + alpha_c + random_base
        
        # URL encode the final string
        final_out = urllib.parse.quote(final_logout)
        if "SAMLRequest" in request.query_params:
            # Logout from our system
            if current_user:
                logger.info("IAM logout: Invalidating session", user_id=current_user.id)
                await SessionManager.invalidate_user_session(db, current_user)

                response.delete_cookie("access_token")
                response.delete_cookie("refresh_token")
                
                # Send WebSocket message to frontend if connection exists
                if user_id in active_connections:
                    try:
                        
                        await active_connections[user_id].send_json({
                            "type": "logout",
                            "saml_response": final_out
                        })
                        del(active_connections[user_id])
                        logger.info(f"Sent logout message to frontend for user {user_id}")
                    except Exception as ws_error:
                        logger.error(f"Failed to send WebSocket message: {str(ws_error)}")
            
        
        
        logger.info(f"IAM logout successful: {user_id}")
        # return {"message": "Logout initiated"}

        # # Invalidate session
        # if current_user:
        #     logger.info("User logging out", user_id=current_user.id)
        #     await SessionManager.invalidate_user_session(db, current_user)
        
        # response.delete_cookie("access_token")
        # response.delete_cookie("refresh_token")
    
        
        logger.info(f"IAM logout successful: {user_id}")
        # if (request.headers.referrer)
        # if (request.headers.get('referer')!='https://ekam.army.mil/'):
        #     return RedirectResponse(url=f"https://ekam.army.mil/iam-logout?final_out={final_out}", status_code=302)
        
        
        # Redirect to IAM with encrypted SAML response
        return RedirectResponse(
            # url=f"https://ekam.army.mil/logout",
            url="https://iam2.army.mil/IAM/User",
            status_code=302
        )
    
    except Exception as e:
        logger.error(f"IAM logout error: {str(e)}")
        # Even on error, try to redirect to IAM
        return RedirectResponse(url="https://iam2.army.mil/IAM/User", status_code=302)

@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """Logout and invalidate session. If accessed via IAM, creates SAML logout request."""

    user_id = current_user.id if current_user else None
    
    # Invalidate session
    if current_user:
        logger.info("User logging out", user_id=current_user.id)
        await SessionManager.invalidate_user_session(db, current_user)
    
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    
    # Check if this is an IAM logout request (has user_id from session/cookies)
    # If so, create SAML logout request and redirect to IAM
    if user_id:
        try:
            current_date = datetime.utcnow()
            format_date = current_date.strftime("%Y-%m-%dT%H:%M:%SZ")
            
            logout_request = f'''<samlp:LogoutRequest
    xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol"
    xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion"
    ID="EkamEntityId" Version="2.0" IssueInstant="{format_date}"
    Destination="https://iam2.army.mil/IAM/logout">
    <saml:Issuer>EkamEntityId</saml:Issuer>
    <saml:NameID Format="urn:oasis:names:tc:SAML:2.0:nameid-format:persistent">{user_id}</saml:NameID>
    </samlp:LogoutRequest>'''
            
            # Encrypt the logout request
            log_request = base64.b64encode(logout_request.encode('utf-8'))
            padded_xml = pad(log_request, AES.block_size)
            random_key = get_random_bytes(32)
            cipher = AES.new(random_key, AES.MODE_ECB)
            encrypted_string = cipher.encrypt(padded_xml)
            
            # Load certificate for RSA encryption
            CERT_FILE = 'iam/class3.cer'  # Update path as needed
            with open(CERT_FILE, "rb") as f:
                private_key = RSA.import_key(f.read())
            
            # Encrypt the random key with RSA
            cipher_rsa = PKCS1_v1_5.new(private_key)
            encrypted_random = cipher_rsa.encrypt(random_key)
            random_base = base64.b64encode(encrypted_random)
            
            # Combine encrypted data with 'alpha' separator
            alpha_a = base64.b64encode('alpha'.encode('utf-8'))
            base64_encrypt = base64.b64encode(encrypted_string)
            final_logout = base64_encrypt + alpha_a + random_base
            
            # URL encode the final string
            final_out = urllib.parse.quote(final_logout)
            # print(final_out)
            logger.info(f"Logout successful with SAML: {user_id}")
            
            # Redirect to IAM with encrypted SAML request
            # return RedirectResponse(
            #     url=f"https://iam2.army.mil/IAM/singleAppLogout?SAMLRequest={final_out}",
            #     status_code=302
            # )
        except Exception as e:
            logger.error(f"Logout SAML encryption error: {str(e)}")
            # Fall through to regular logout response
    
    # Regular logout response (non-IAM)
    return {"message": "Logged out successfully"}


@router.post("/reset-password")
async def reset_password(
    data: PasswordReset,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Reset password - expects SHA256 hashes from frontend"""
    logger.info("User requested password reset", user_id=current_user.id)
    
    # Verify current password (both are SHA256 hashes)
    if not verify_password_hash(data.current_password, current_user.password):
        logger.warning("Incorrect current password", user_id=current_user.id)
        raise HTTPException(status_code=400, detail="Incorrect current password.")
    
    await user_crud.update_password(db, current_user.id, data.new_password)
    logger.info("Password updated successfully", user_id=current_user.id)
    return {"message": "Password updated successfully."}


@router.get("/all_users", response_model=list[UserRead])
async def get_all_users(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(admin_or_subadmin_required),
):
    users = await user_crud.get_all_users(db)
    if not users:
        logger.warning("No users found")
        raise HTTPException(status_code=404, detail="No users found.")
    logger.info("Fetched all users", count=len(users))
    return [UserRead.model_validate(user) for user in users]


@router.delete("/users/{user_id}", status_code=200)
async def delete_user(
    user_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(admin_required)
):
    logger.info("Attempting to delete user", user_id=user_id)
    result = await user_crud.delete_user(db, user_id)

    if result == "User not found":
        logger.warning("User not found for deletion", user_id=user_id)
        raise HTTPException(status_code=404, detail=result)
    elif result == "Cannot delete an admin user":
        logger.warning("Attempted to delete admin user", user_id=user_id)
        raise HTTPException(status_code=403, detail=result)

    logger.info("User deleted successfully", user_id=user_id)
    return {"message": result}


@router.post("/refresh")
async def refresh(
    request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    """Refresh access token and validate session"""
    token = request.cookies.get("refresh_token")
    if not token:
        logger.warning("Refresh token missing")
        raise HTTPException(status_code=401, detail="Refresh token missing")

    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id = payload.get("sub")  # User ID is now a string
        session_id = payload.get("session_id")
        
        if not user_id or not session_id:
            logger.warning("Invalid token: missing claims")
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        logger.warning("JWT decode failed for refresh token")
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    user = await user_crud.get_by_id(db, user_id)
    if not user or not user.is_active:
        logger.warning("User not found or inactive during refresh", user_id=user_id)
        raise HTTPException(status_code=403, detail="User not found or inactive")

    # Validate session
    if not await SessionManager.validate_user_session(db, user, session_id):
        logger.warning("Invalid session during token refresh", user_id=user.id)
        raise HTTPException(status_code=401, detail="Session invalid. Please login again.")

    new_token = create_access_token(
        {"sub": user.id, "role": user.role, "session_id": session_id},
        timedelta(minutes=3000),
    )

    response.set_cookie(
        "access_token",
        new_token,
        httponly=True,
        max_age=3000 * 60,  # 30 minutes in seconds
        samesite="Lax",
    )

    logger.info("Access token refreshed", user_id=user.id)
    return {"message": "Token refreshed"}

@router.get("/login_hits_summary")
async def get_login_hits_summary(
    db: AsyncSession = Depends(get_db)
):
    """Get total and today's successful login hits based on LoginEvent entries"""
    today = date.today()

    # Total hits (all time)
    total_result = await db.execute(
        select(func.count(LoginEvent.id))
    )
    total_hits = total_result.scalar() or 0

    # Today's hits
    today_result = await db.execute(
        select(func.count(LoginEvent.id)).where(
            cast(LoginEvent.created_at, Date) == today
        )
    )
    today_hits = today_result.scalar() or 0

    logger.info(
        "Fetched login hits summary",
        total_hits=total_hits,
        today_hits=today_hits,
        date=today,
    )
    return {
        "total_hits": total_hits,
        "today_hits": today_hits,
        "date": str(today),
    }

@router.get("/daily_active_users")
async def get_daily_active_users(
    db: AsyncSession = Depends(get_db)
):
    """Get count of distinct users who logged in today"""
    today = date.today()
    
    result = await db.execute(
        select(func.count(func.distinct(User.id)))
        .where(cast(User.last_login_at, Date) == today)
    )
    count = result.scalar() or 0
    logger.info("Fetched daily active users count", count=count, date=today)
    return {"count": count, "date": str(today)}


@router.get("/total_active_users")
async def get_daily_active_users(
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(func.count(func.distinct(User.id))))
    
    count = result.scalar() or 0
    return {"count": count}