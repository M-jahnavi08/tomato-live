import os
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)

def make_token(user_id, role):
    data = {"sub": str(user_id), "role": role,
            "exp": datetime.now(timezone.utc) + timedelta(hours=24)}
    return jwt.encode(data, os.environ["JWT_SECRET"], algorithm="HS256")

def require(*roles):
    def check_user(card: HTTPAuthorizationCredentials = Depends(bearer)):
        if card is None:
            raise HTTPException(401, "Login required")
        try:
            user = jwt.decode(card.credentials, os.environ["JWT_SECRET"], algorithms=["HS256"])
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Invalid or expired token")
        if user["role"] not in roles:
            raise HTTPException(403, "Not allowed for your role")
        return user
    return check_user