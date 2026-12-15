"""Demo restaurant orders. Store browser ownership separately from public order IDs."""
import os, sqlite3, secrets, time, hashlib, random, re
from contextlib import contextmanager
from fastapi import APIRouter, Request, Response, HTTPException, Depends, Header
from pydantic import BaseModel, Field
import care_db

router=APIRouter()
menu=[
 ("Saffron House","Hyderabadi biryani",249,35,"🍛"),
 ("Dough & Basil","Margherita pizza",289,30,"🍕"),
 ("Stack Kitchen","Paneer burger",149,25,"🍔"),
 ("Wok Station","Chilli garlic noodles",189,30,"🍜"),
 ("Coast Cafe","Masala dosa",129,20,"🥞"),
 ("Cocoa Club","Fudge brownie",99,15,"🍫")]
states=["Preparing","Out for delivery","Delivered","Cancelled"]
payments=["UPI","Card","Cash on Delivery","Wallet"]

@contextmanager
def transaction():
    db=care_db.connect() if care_db.url else sqlite3.connect(os.getenv("ORDER_FILE","demo.sqlite"),timeout=12)
    try:
        with db:
            if not care_db.url: db.execute("BEGIN IMMEDIATE")
            yield lambda sql,args=():db.execute(sql.replace("?","%s") if care_db.url else sql,args)
    finally:
        db.close()

def init():
    with transaction() as q:
        q("CREATE TABLE IF NOT EXISTS demo_counter (k integer PRIMARY KEY,n integer NOT NULL)")
        q("INSERT INTO demo_counter VALUES (1,4000) ON CONFLICT(k) DO NOTHING")
        q("""CREATE TABLE IF NOT EXISTS demo_orders (
        oid text PRIMARY KEY,owner text NOT NULL,alias text,city text,item integer,
        qty integer,total integer,payment text,eta integer,created bigint,state integer,
        actual integer,issue text,resolution text,rating integer)""")
        q("CREATE INDEX IF NOT EXISTS demo_owner ON demo_orders(owner,created)")

def owner(request:Request,response:Response):
    token=request.cookies.get("demo_owner")
    if not token:
        token=secrets.token_hex(32)
        response.set_cookie("demo_owner",token,httponly=True,samesite="strict",
            secure=request.url.hostname not in ("localhost","127.0.0.1"),max_age=604800)
    response.headers["Cache-Control"]="no-store"
    return hashlib.sha256(token.encode()).hexdigest()

def admin(x_admin_key:str=Header(default="")):
    key=os.getenv("ADMIN_KEY","")
    if len(key)<16: raise HTTPException(503,"Set ADMIN_KEY on Render (16+ characters).")
    if not secrets.compare_digest(key.encode(),x_admin_key.encode()):raise HTTPException(403,"Incorrect admin key.")

class Order(BaseModel):
    alias:str=Field(min_length=1,max_length=32,pattern=r"^[a-zA-Z][a-zA-Z .-]*$")
    city:str=Field(min_length=1,max_length=40,pattern=r"^[a-zA-Z][a-zA-Z .-]*$")
    item:int=Field(ge=0,lt=len(menu))
    qty:int=Field(ge=1,le=10)
    payment:str

def show(row):
    oid,_,alias,city,item,qty,total,payment,eta,created,state,actual,issue,resolution,rating=row
    late=max(0,actual-eta) if actual is not None else None
    credit=None if late is None else 100 if late>=60 else 50 if late>=30 else 0
    return dict(id=oid,alias=alias,city=city,restaurant=menu[item][0],food=menu[item][1],qty=qty,
        total=total,payment=payment,eta=eta,created=created,status=states[state],actual=actual,
        delay=late,credit=credit,issue=issue,resolution=resolution,rating=rating)

def get(q,oid,user=None):
    sql="SELECT * FROM demo_orders WHERE oid=?"
    row=q(sql+(" AND owner=?" if user else ""),(oid,user) if user else (oid,)).fetchone()
    if not row:raise HTTPException(404,"Order unavailable. Use the same browser that placed it.")
    return show(row)

@router.get("/store")
def store(user=Depends(owner)):
    with transaction() as q:
        return dict(menu=menu,payments=payments,storage="PostgreSQL" if care_db.url else "Temporary demo",
            orders=[show(r) for r in q("SELECT * FROM demo_orders WHERE owner=? ORDER BY oid DESC LIMIT 30",(user,)).fetchall()])

@router.get("/orders/{oid}")
def track(oid:str,user=Depends(owner)):
    with transaction() as q:return get(q,oid.upper(),user)

def create(o,user,delay=None):
    total=menu[o.item][2]*o.qty
    if o.payment not in payments or (o.payment=="Cash on Delivery" and total>2000):
        raise HTTPException(422,"Choose online payment for totals above ₹2,000.")
    eta=menu[o.item][3]
    actual=None if delay is None else eta+delay
    with transaction() as q:
        n=q("UPDATE demo_counter SET n=n+1 WHERE k=1 RETURNING n").fetchone()[0]
        if n>999999:raise HTTPException(409,"Demo order limit reached")
        oid=f"ORD{n:06d}"
        q("INSERT INTO demo_orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)",
          (oid,user,o.alias,o.city,o.item,o.qty,total,o.payment,eta,int(time.time())-(actual or 0)*60,0 if actual is None else 2,actual))
        return get(q,oid,user)

@router.post("/orders")
def place(o:Order,user=Depends(owner)):return create(o,user)

@router.post("/sample-order")
def sample(user=Depends(owner)):
    return create(Order(alias="Demo",city=random.choice(["Pune","Bhubaneswar","Delhi"]),item=random.randrange(len(menu)),
        qty=random.randint(1,3),payment=random.choice(payments)),user,random.choice([0,29,30,59,60,104]))

class Action(BaseModel):
    action:str
    note:str=Field(default="",max_length=240)
    minutes:int|None=Field(default=None,ge=1,le=1440)
    stars:int|None=Field(default=None,ge=1,le=5)

@router.post("/orders/{oid}")
def customer(oid:str,a:Action,user=Depends(owner)):
    with transaction() as q:
        get(q,oid,user)
        if a.action=="cancel":
            result=q("UPDATE demo_orders SET state=3 WHERE oid=? AND state=0",(oid,))
        elif a.action=="issue" and a.note.strip():
            result=q("UPDATE demo_orders SET issue=?,resolution=NULL WHERE oid=? AND (issue IS NULL OR resolution IS NOT NULL)",(a.note.strip(),oid))
        elif a.action=="rate" and a.stars:
            result=q("UPDATE demo_orders SET rating=? WHERE oid=? AND state=2",(a.stars,oid))
        else:raise HTTPException(422,"Check your input.")
        if not result.rowcount:raise HTTPException(409,"Action unavailable. Refresh the order.")
        return get(q,oid,user)

@router.get("/manage",dependencies=[Depends(admin)])
def dashboard(response:Response):
    response.headers["Cache-Control"]="no-store"
    with transaction() as q:
        stats=q("SELECT COUNT(*),SUM(CASE WHEN state=2 THEN total ELSE 0 END),AVG(rating) FROM demo_orders").fetchone()
        rows=q("SELECT * FROM demo_orders ORDER BY CASE WHEN issue IS NOT NULL AND resolution IS NULL THEN 0 WHEN state<2 THEN 1 ELSE 2 END,oid DESC LIMIT 100").fetchall()
        return dict(count=stats[0],sales=stats[1] or 0,rating=round(float(stats[2]),1) if stats[2] else None,orders=[show(r) for r in rows])

@router.post("/manage/{oid}",dependencies=[Depends(admin)])
def update(oid:str,a:Action):
    with transaction() as q:
        o=get(q,oid)
        if a.action=="dispatch":
            r=q("UPDATE demo_orders SET state=1 WHERE oid=? AND state=0",(oid,))
        elif a.action=="deliver":
            elapsed=max(1,(int(time.time())-o['created'])//60)
            r=q("UPDATE demo_orders SET state=2,actual=? WHERE oid=? AND state=1",(a.minutes or elapsed,oid))
        elif a.action=="resolve" and a.note.strip():
            r=q("UPDATE demo_orders SET resolution=? WHERE oid=? AND issue IS NOT NULL AND resolution IS NULL",(a.note.strip(),oid))
        else:raise HTTPException(422,"Check the action or reply.")
        if not r.rowcount:raise HTTPException(409,"Status changed. Refresh first.")
        return get(q,oid)

def support(message,history,user,session,agent):
    match=re.search(r'\bORD(\d{6})\b',message,re.I)
    if not match and re.search(r'\b(status|track|late|compensation|delay|delivery time|where is it)\b',message,re.I):
        for question,_ in reversed(history):
            match=re.search(r'\bORD(\d{6})\b',question,re.I)
            if match:break
    if not match or int(match[1])<=4000:return agent(message,session)
    oid=match[0].upper()
    try:
        with transaction() as q:o=get(q,oid,user)
    except HTTPException as e:
        if e.status_code!=404:raise
        return dict(answer=e.detail,trace=[])
    reply=f"{oid} · {o['food']} × {o['qty']} · ₹{o['total']} · {o['status']}. "
    if o['actual'] is not None:
        reply+=f"Promised {o['eta']} min, delivered in {o['actual']} min. Delay {o['delay']} min. Demo credit ₹{o['credit']}. [P01]"
    elif o['status']!="Cancelled":reply+=f"Promised time {o['eta']} min. Credit is calculated after delivery."
    if o['issue']:reply+=" Ticket: "+(o['resolution'] or "Open")
    session.add_user_turn(message)
    session.add_ai_turn(reply)
    return dict(answer=reply,trace=[dict(action="track_order",action_input={"id":oid},observation=o["status"],thought="Check this browser's order.")])
