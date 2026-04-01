from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "Welcome to M/T FELI Market! Please access via /public/index.html or root if rewrites work."}

# 初始数据
sailors_db = {
    "C001": {"name": "Captain Xi", "balance": 5000.0, "role": "Master"},
    "S001": {"name": "Zhang San", "balance": 5000.0, "role": "AB"},
}

# 补全商品货架数据
products_db = [
    {"id": 101, "name": "Coca-Cola 1.5L", "price": 4.0},
    {"id": 102, "name": "Indomie (5pkts)", "price": 5.5},
    {"id": 103, "name": "Milo Powder 1kg", "price": 19.0},
    {"id": 104, "name": "Red Bull", "price": 3.5},
]

@app.get("/api/info")
def get_info():
    return {"vessel": "M/T FELI", "status": "Anchored", "currency": "FELI"}

@app.get("/api/user/{user_id}")
def get_user(user_id: str):
    return sailors_db.get(user_id, {"error": "Not Found"})

# --- 补全这两个缺失的接口 ---
@app.get("/api/products")
def get_products():
    return products_db

@app.post("/api/pay")
def pay(user_id: str, amount: float):
    if user_id in sailors_db:
        user = sailors_db[user_id]
        if user["balance"] >= amount:
            user["balance"] -= amount
            return {"status": "success", "new_balance": user["balance"]}
        return {"status": "error", "message": "FELI 余额不足"}
    return {"status": "error", "message": "用户不存在"}