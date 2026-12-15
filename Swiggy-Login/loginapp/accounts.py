"""Email/password accounts for the student demo."""
import hashlib,secrets,time,threading
from collections import deque
from fastapi import Request,Response,HTTPException
from fastapi.responses import JSONResponse,FileResponse
from pydantic import BaseModel,EmailStr,SecretStr
from starlette.concurrency import run_in_threadpool
from orders import transaction

COOKIE="care_login"
TTL=86400
guard=threading.Lock()
attempts=deque()
slots=threading.BoundedSemaphore(2)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def setup():
    with transaction() as q:
        q("""CREATE TABLE IF NOT EXISTS care_accounts(
        account_id text PRIMARY KEY,email text UNIQUE NOT NULL,salt text NOT NULL,
        password_hash text NOT NULL,created bigint NOT NULL)""")
        q("""CREATE TABLE IF NOT EXISTS care_sessions(
        token_hash text PRIMARY KEY,account_id text REFERENCES care_accounts(account_id) NOT NULL,
        expires bigint NOT NULL)""")
        q("CREATE INDEX IF NOT EXISTS care_session_expiry ON care_sessions(expires)")

def lookup(token):
    if not token:return None
    with transaction() as q:
        row=q("SELECT account_id FROM care_sessions WHERE token_hash=? AND expires>?",(digest(token),int(time.time()))).fetchone()
        return row[0] if row else None

class Credentials(BaseModel):
    email:EmailStr
    password:SecretStr

def install(app):
    app.add_event_handler("startup",setup)

    @app.middleware("http")
    async def require_account(request:Request,call_next):
        path=request.url.path
        if request.method=='POST':
            size=request.headers.get("content-length","")
            if not size.isdigit() or int(size)>4096:return JSONResponse({"detail":"Request too large"},413)
            if request.headers.get('content-type','').split(';')[0]!='application/json':
                return JSONResponse({"detail":"JSON required"},415)
        if path not in ('/health','/auth/login','/auth/signup','/auth/logout'):
            uid=await run_in_threadpool(lookup,request.cookies.get(COOKIE))
            if not uid:
                if path=='/':return FileResponse('signin.html',headers={'Cache-Control':'no-store'})
                return JSONResponse({'detail':'Please sign in.'},401)
            request.state.account_id=uid
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Frame-Options']='DENY'
        return response

    def authenticate(body,request,response,signup):
        email=str(body.email).casefold()
        pw=body.password.get_secret_value()
        if not 12<=len(pw)<=128:raise HTTPException(400,'Use 12 to 128 characters.')
        now=int(time.time())
        with guard:
            while attempts and attempts[0][0]<=now-60: attempts.popleft()
            if len(attempts)>=80 or sum(e==email for _,e in attempts)>=8:
                raise HTTPException(429,"Please wait one minute before retrying.")
            attempts.append((now,email))
        with transaction() as q:
            existing=q("SELECT account_id,salt,password_hash FROM care_accounts WHERE email=?",(email,)).fetchone()
        salt=existing[1] if existing else secrets.token_hex(16)
        with slots:
            encoded=hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(salt),600000).hex()
        uid=secrets.token_hex(32)
        token=secrets.token_urlsafe(32)
        with transaction() as q:
            if signup:
                if not q("INSERT INTO care_accounts VALUES(?,?,?,?,?) ON CONFLICT(email) DO NOTHING",(uid,email,salt,encoded,now)).rowcount:
                    raise HTTPException(409,'Account could not be created. Try signing in.')
            else:
                if not existing or not secrets.compare_digest(encoded,existing[2]):
                    raise HTTPException(401,'Incorrect email or password.')
                uid=existing[0]
            q("DELETE FROM care_sessions WHERE expires<=? OR token_hash=?",(now,digest(request.cookies.get(COOKIE,''))))
            q("INSERT INTO care_sessions VALUES(?,?,?)",(digest(token),uid,now+TTL))
        response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite='strict',secure=request.url.hostname not in ('127.0.0.1','localhost'))
        return {"ok":True}

    @app.post('/auth/login')
    def login(body:Credentials,request:Request,response:Response):
        return authenticate(body,request,response,False)

    @app.post('/auth/signup')
    def signup(body:Credentials,request:Request,response:Response):
        return authenticate(body,request,response,True)

    @app.post('/auth/logout')
    def logout(request:Request,response:Response):
        with transaction() as q:
            q("DELETE FROM care_sessions WHERE token_hash=?",(digest(request.cookies.get(COOKIE,'')),))
        response.delete_cookie(COOKIE)
        return {"ok":True}
