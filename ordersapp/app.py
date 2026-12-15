from typing import Literal
"""Part F: FastAPI application serving refund-risk prediction, ticket triage, and care copilot agent."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from src.predict import predict_one, RISK_THRESHOLD, load_model
from src.text import classify_ticket
from src.memory import Memory
from src.agent import run_agent

app = FastAPI(title="Swiggy Care Copilot API", version="1.0.0")
SESSIONS: dict[str, Memory] = {}


class OrderRiskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(..., min_length=1)
    customer_id: str = Field(..., min_length=1)
    order_date: str = Field(..., min_length=1)
    order_hour: int = Field(..., ge=0, le=23)
    city: str = Field(..., min_length=1)
    city_tier: str = Field(..., min_length=1)
    cuisine_category: str = Field(..., min_length=1)
    membership_level: Literal["Basic", "Silver", "Gold"]
    payment_mode: str = Field(..., min_length=1)
    weather: str = Field(..., min_length=1)
    items_count: int = Field(..., ge=1)
    order_value_inr: float = Field(..., gt=0)
    delivery_distance_km: float = Field(..., gt=0)
    promised_eta_min: int = Field(..., gt=0)
    actual_delivery_min: int = Field(..., gt=0)
    restaurant_rating: float = Field(..., ge=1.0, le=5.0)
    customer_age: float = Field(..., ge=18.0, le=100.0)
    customer_tenure_days: int = Field(..., ge=0)
    orders_last_90d: int = Field(..., ge=0)
    avg_order_value_inr: float = Field(..., gt=0)
    is_high_value_order: bool = False


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket_text: str = Field(..., min_length=1)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(..., min_length=1)
    session_id: str = Field(..., min_length=1, pattern=r"\S")


@app.get("/health")
def health():
    load_model("v2")
    return {"status": "ok", "model_version": "v2"}


@app.post("/predict-risk")
def predict_risk_endpoint(payload: OrderRiskRequest):
    try:
        prob = predict_one(payload.model_dump(), version="v2")
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "order_id": payload.order_id,
        "risk_probability": round(prob, 6),
        "risk_threshold": RISK_THRESHOLD,
        "flag": bool(prob >= RISK_THRESHOLD),
        "is_high_risk": bool(prob >= RISK_THRESHOLD),
    }


@app.post("/triage")
def triage_endpoint(payload: TriageRequest):
    if not payload.ticket_text.strip():
        raise HTTPException(status_code=422, detail="ticket_text must not be empty.")
    category, confidence = classify_ticket(payload.ticket_text)
    return {"category": category, "confidence": round(confidence, 6)}


import care_db, orders
from fastapi import Depends
app.include_router(orders.router)
app.add_event_handler("startup",orders.init)
from fastapi import Request, Response
import secrets

app.add_event_handler("startup",care_db.initialize)

@app.get("/db-status")
def db_status():
    if not care_db.url:
        return {"database":"disabled"}
    with care_db.connect() as db:
        return {"database":"connected","orders":db.execute("SELECT count(*) FROM care_orders").fetchone()[0]}

def identity(request,response,session_id):
    cookie=request.cookies.get("care_browser")
    if not cookie:
        cookie=secrets.token_hex(32)
        response.set_cookie("care_browser",cookie,secure=request.url.hostname not in ("localhost","127.0.0.1"),httponly=True,samesite="strict")
    return cookie+"|"+session_id

class ChatKey(BaseModel):
    session_id: str = Field(min_length=1,max_length=128)

@app.post("/chat-history")
def history(payload: ChatKey,request: Request,response: Response):
    if not care_db.url: return []
    with care_db.conversation(identity(request,response,payload.session_id)) as rows:
        return list(rows)

@app.post("/clear-chat")
def clear(payload: ChatKey,request: Request,response: Response):
    key=identity(request,response,payload.session_id)
    if care_db.url:
        with care_db.conversation(key) as rows: rows.clear()
    SESSIONS.pop(key,None)
    return {"cleared":True}

@app.post("/ask")
def ask_endpoint(payload: AskRequest,request: Request,response: Response,user=Depends(orders.owner)):
    key=identity(request,response,payload.session_id)
    if not payload.message.strip() or len(payload.message)>500 or len(payload.session_id)>128:
        raise HTTPException(422,"Invalid demo message or session")
    if care_db.url:
        with care_db.conversation(key) as rows:
            session=Memory()
            for question,answer in rows:
                session.add_user_turn(question)
                session.add_ai_turn(answer)
            out=orders.support(payload.message,rows,user,session,run_agent)
            rows.append([payload.message,out["answer"]])
    else:
        session=SESSIONS.setdefault(key,Memory())
        past=[(t["text"],"") for t in session.buffer if t["role"]=="user"]
        out=orders.support(payload.message,past,user,session,run_agent)
    return {"session_id":payload.session_id,"answer":out["answer"],"trace":out["trace"]}
