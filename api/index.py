from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

# 初始数据
sailors_db = {
    "C001": {"name": "Captain Xi", "balance": 5000.0, "role": "Master"},
}

@app.get("/api/info")
def get_info():
    return {"vessel": "M/T FELI", "status": "Anchored", "currency": "FELI"}

@app.get("/api/user/{user_id}")
def get_balance(user_id: str):
    return sailors_db.get(user_id, {"error": "Not Found"})
