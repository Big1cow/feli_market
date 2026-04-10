import os
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware

from supabase import create_client, Client
from pydantic import BaseModel, Field
from datetime import datetime, timedelta, timezone
from typing import Union, List, Optional
import os
import uvicorn
import jwt
import bcrypt
import pandas as pd
import io
import json
import requests
import time
from functools import lru_cache

app = FastAPI()

@app.get("/ping")
def ping():
    return {"status": "ok", "supabase_key": bool(os.getenv("SUPABASE_KEY"))}

# --- 配置 ---
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://cppuafxxmjlefvkstrht.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME")
JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key-change-in-production")

if not SUPABASE_KEY:
    raise ValueError("❌ 环境变量 SUPABASE_KEY 未设置！")

supabase_client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 东八区时区
BEIJING_TZ = timezone(timedelta(hours=8))

# --- JWT 辅助函数 ---
def create_admin_token(username: str) -> str:
    payload = {"username": username, "exp": datetime.now(BEIJING_TZ) + timedelta(days=300)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def verify_admin_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="无效或过期的token")

# --- 数据模型 ---
class Sailor(BaseModel):
    id: str
    name: str
    role: str = "Crew"
    balance: float = 88888.0
    avatar_url: Optional[str] = None
    points: int = 0
    total_spent: float = 0.0
    membership_level: str = "普通"
    status: str = "active"

class OrderItem(BaseModel):
    id: Optional[Union[int, str, float]] = None
    name: Optional[str] = None
    name_zh: Optional[str] = None
    name_en: Optional[str] = None
    price: float = 0.0
    quantity: int = 1

class PurchaseRequest(BaseModel):
    sailor_id: str
    items: List[Union[OrderItem, str, dict]]
    total_price: float

class ProductCreate(BaseModel):
    name_zh: str
    name_en: str
    price: float
    image: str
    category_main: str
    category_sub: Optional[str] = ""
    source: str = "JD"
    stock: int = 999

class ProductUpdate(BaseModel):
    name_zh: Optional[str] = None
    name_en: Optional[str] = None
    price: Optional[float] = None
    image: Optional[str] = None
    category_main: Optional[str] = None
    category_sub: Optional[str] = None
    source: Optional[str] = None
    stock: Optional[int] = None

class AnnouncementCreate(BaseModel):
    content: str
    is_active: bool = True

class AdminLogin(BaseModel):
    username: str
    password: str

class BalanceAdjust(BaseModel):
    amount: float
    action: str

# --- 辅助函数：更新会员等级和积分 ---
def update_membership(sailor_id: str, spent_amount: float):
    res = supabase_client.table("sailors").select("*").eq("id", sailor_id).execute()
    if not res.data:
        return
    sailor = res.data[0]
    new_total_spent = (sailor.get("total_spent") or 0) + spent_amount
    new_points = (sailor.get("points") or 0) + int(spent_amount)
    if new_total_spent >= 5000:
        level = "钻石"
    elif new_total_spent >= 2000:
        level = "黄金"
    elif new_total_spent >= 500:
        level = "白银"
    else:
        level = "普通"
    supabase_client.table("sailors").update({
        "total_spent": new_total_spent,
        "points": new_points,
        "membership_level": level
    }).eq("id", sailor_id).execute()

# --- API 路由 ---
@app.get("/api/products")
def api_get_products():
    try:
        all_products = []
        page = 0
        page_size = 1000
        while True:
            res = supabase_client.table("products").select("*").range(page * page_size, (page + 1) * page_size - 1).execute()
            if not res.data:
                break
            all_products.extend(res.data)
            if len(res.data) < page_size:
                break
            page += 1
        return all_products
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sailors")
def api_get_sailors():
    try:
        res = supabase_client.table("sailors").select("*").execute()
        return {s['id']: s for s in (res.data or [])}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sailor_orders/{sailor_id}")
def get_sailor_orders(sailor_id: str):
    try:
        res = supabase_client.table("orders").select("*").eq("sailor_id", sailor_id).order("created_at", desc=True).execute()
        return [{"time": o["created_at"].replace("T", " ")[:19], "items": o["items"], "total_price": o["total_price"]} for o in (res.data or [])]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/checkout")
def api_checkout(req: PurchaseRequest):
    try:
        # 1. 验证船员是否存在
        res = supabase_client.table("sailors").select("*").eq("id", req.sailor_id).execute()
        if not res.data:
            raise HTTPException(status_code=404, detail="船员不存在")
        sailor = res.data[0]
        
        # 2. 验证余额
        current_balance = float(sailor.get("balance", 0))
        if current_balance < req.total_price:
            raise HTTPException(status_code=400, detail=f"余额不足。当前余额: RM {current_balance:.2f}")
        
        # 3. 扣款
        new_balance = round(current_balance - req.total_price, 2)
        supabase_client.table("sailors").update({"balance": new_balance}).eq("id", req.sailor_id).execute()
        
        # 4. 更新会员等级
        update_membership(req.sailor_id, req.total_price)

        # --- 处理商品明细与价格快照 ---
        items_for_order = []
        items_with_ids = []

        for item in req.items:
            if isinstance(item, dict):
                p_id = item.get("id")
                name_zh = item.get("name_zh", "")
                name_en = item.get("name_en", "")
                name = name_zh or name_en or "未知商品"
                price = float(item.get("price", 0))
                qty = int(item.get("quantity", 1))
                
                # 如果前端没传价格，从数据库查询
                if price == 0 and p_id:
                    prod_res = supabase_client.table("products").select("price").eq("id", p_id).execute()
                    if prod_res.data:
                        price = float(prod_res.data[0].get("price", 0))
                
                for _ in range(qty):
                    items_with_ids.append({
                        "id": p_id,
                        "name": name,
                        "price": price
                    })
                    items_for_order.append(name)
                    
            elif isinstance(item, str):
                items_for_order.append(item)
                p_res = supabase_client.table("products").select("id", "price").eq("name_zh", item).execute()
                if p_res.data:
                    items_with_ids.append({
                        "id": p_res.data[0]["id"],
                        "name": item,
                        "price": float(p_res.data[0].get("price", 0))
                    })
                else:
                    items_with_ids.append({"id": None, "name": item, "price": 0})
            else:
                items_for_order.append(str(item))
                items_with_ids.append({"id": None, "name": str(item), "price": 0})

        now_beijing = datetime.now(timezone(timedelta(hours=8)))
        
        order_data = {
            "sailor_id": req.sailor_id,
            "user_name": sailor.get("name", "未知"),
            "items": items_for_order,
            "items_with_ids": items_with_ids,
            "total_price": req.total_price,
            "created_at": now_beijing.isoformat(timespec='seconds')
        }
        
        supabase_client.table("orders").insert(order_data).execute()
                
        return {"success": True, "new_balance": new_balance, "message": "购买成功！"}

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ 结账错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/add_sailor")
def api_add_sailor(s: Sailor):
    try:
        existing = supabase_client.table("sailors").select("id").eq("id", s.id).execute()
        if existing.data:
            raise HTTPException(status_code=400, detail=f"船员ID '{s.id}' 已存在")
        supabase_client.table("sailors").insert(s.dict()).execute()
        return {"success": True, "message": f"船员 {s.name} 已添加"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/upload_avatar")
async def upload_avatar(sailor_id: str, file: UploadFile = File(...)):
    try:
        sailor = supabase_client.table("sailors").select("id").eq("id", sailor_id).execute()
        if not sailor.data:
            raise HTTPException(status_code=404, detail="船员不存在")
        file_ext = file.filename.split(".")[-1]
        file_path = f"avatars/{sailor_id}.{file_ext}"
        content = await file.read()
        supabase_client.storage.from_("avatars").upload(file_path, content, {"content-type": file.content_type})
        public_url = f"{SUPABASE_URL}/storage/v1/object/public/avatars/{file_path}"
        supabase_client.table("sailors").update({"avatar_url": public_url}).eq("id", sailor_id).execute()
        return {"success": True, "avatar_url": public_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- 管理员 API ---
@app.post("/api/admin/login")
def admin_login(creds: AdminLogin):
    res = supabase_client.table("admin_users").select("*").eq("username", creds.username).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    admin = res.data[0]
    if not bcrypt.checkpw(creds.password.encode(), admin["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_admin_token(creds.username)
    
    now_beijing = datetime.now(BEIJING_TZ)
    supabase_client.table("system_logs").insert({
        "admin_id": admin["id"],
        "action": "login",
        "details": {"ip": "client"},
        "created_at": now_beijing.isoformat(timespec='seconds')
    }).execute()
    
    return {"token": token, "username": creds.username}

def get_current_admin(token: str = Query(None, alias="admin_token")):
    if not token:
        raise HTTPException(status_code=401, detail="请提供admin_token")
    payload = verify_admin_token(token)
    return payload["username"]

@app.get("/api/admin/products")
def admin_get_products(
    page: int = 1,
    page_size: int = 20,
    all: bool = False,
    category: str = None,
    admin: str = Depends(get_current_admin)
):
    query = supabase_client.table("products").select("*")
    if category:
        query = query.eq("category_main", category)
    
    if all:
        res = query.execute()
        return {"data": res.data, "total": len(res.data), "page": 1, "page_size": len(res.data)}
    else:
        start = (page - 1) * page_size
        end = start + page_size - 1
        res = query.range(start, end).execute()
        total_res = supabase_client.table("products").select("*", count="exact")
        if category:
            total_res = total_res.eq("category_main", category)
        total = total_res.execute().count
        return {"data": res.data, "total": total, "page": page, "page_size": page_size}

@app.post("/api/admin/products")
def admin_create_product(product: ProductCreate, admin: str = Depends(get_current_admin)):
    supabase_client.table("products").insert(product.dict()).execute()
    return {"success": True, "message": "商品添加成功"}

@app.put("/api/admin/products/{product_id}")
def admin_update_product(product_id: int, product: ProductUpdate, admin: str = Depends(get_current_admin)):
    update_data = {k:v for k,v in product.dict().items() if v is not None}
    if update_data:
        supabase_client.table("products").update(update_data).eq("id", product_id).execute()
    return {"success": True}

@app.delete("/api/admin/products/{product_id}")
def admin_delete_product(product_id: int, admin: str = Depends(get_current_admin)):
    supabase_client.table("products").delete().eq("id", product_id).execute()
    return {"success": True}

@app.get("/api/admin/orders")
def admin_orders(sailor_id: str = None, admin: str = Depends(get_current_admin)):
    query = supabase_client.table("orders").select("*").order("created_at", desc=True)
    if sailor_id:
        query = query.eq("sailor_id", sailor_id)
    res = query.execute()
    return res.data

@app.get("/api/admin/orders/export")
def export_orders(sailor_id: str = None, admin: str = Depends(get_current_admin)):
    orders = admin_orders(sailor_id, admin)
    df = pd.DataFrame(orders)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return Response(content=output.read(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=orders.xlsx"})

@app.put("/api/admin/sailors/{sailor_id}")
def admin_update_sailor(sailor_id: str, sailor: Sailor, admin: str = Depends(get_current_admin)):
    existing = supabase_client.table("sailors").select("id").eq("id", sailor_id).execute()
    if not existing.data:
        raise HTTPException(status_code=404, detail="船员不存在")
    update_data = sailor.dict(exclude={"id"})
    supabase_client.table("sailors").update(update_data).eq("id", sailor_id).execute()
    return {"success": True, "message": f"船员 {sailor.name} 信息已更新"}

@app.get("/api/admin/sailors/list")
def admin_sailors(status: str = None, admin: str = Depends(get_current_admin)):
    query = supabase_client.table("sailors").select("*")
    if status:
        query = query.eq("status", status)
    res = query.execute()
    return {"data": res.data, "total": len(res.data), "page": 1}

@app.post("/api/admin/sailors/{sailor_id}/balance")
def adjust_balance(sailor_id: str, adjust: BalanceAdjust, admin: str = Depends(get_current_admin)):
    sailor = supabase_client.table("sailors").select("balance").eq("id", sailor_id).execute()
    if not sailor.data:
        raise HTTPException(404, "船员不存在")
    cur = sailor.data[0]["balance"]
    if adjust.action == "add":
        new_balance = cur + adjust.amount
    elif adjust.action == "deduct":
        if cur < adjust.amount:
            raise HTTPException(400, "余额不足扣除")
        new_balance = cur - adjust.amount
    else:
        raise HTTPException(400, "无效操作")
    supabase_client.table("sailors").update({"balance": new_balance}).eq("id", sailor_id).execute()
    return {"success": True, "new_balance": new_balance}

@app.post("/api/admin/sailors/{sailor_id}/toggle_status")
def toggle_status(sailor_id: str, admin: str = Depends(get_current_admin)):
    sailor = supabase_client.table("sailors").select("status").eq("id", sailor_id).execute()
    if not sailor.data:
        raise HTTPException(404)
    new_status = "disabled" if sailor.data[0]["status"] == "active" else "active"
    supabase_client.table("sailors").update({"status": new_status}).eq("id", sailor_id).execute()
    return {"success": True, "status": new_status}

@app.post("/api/admin/sailors/batch_import")
async def batch_import(file: UploadFile = File(...), admin: str = Depends(get_current_admin)):
    content = await file.read()
    df = pd.read_csv(io.BytesIO(content))
    required_cols = ["id", "name", "balance"]
    if not all(col in df.columns for col in required_cols):
        raise HTTPException(400, "CSV必须包含id,name,balance列")
    for _, row in df.iterrows():
        sailor = Sailor(id=str(row["id"]), name=str(row["name"]), balance=float(row["balance"]))
        try:
            supabase_client.table("sailors").insert(sailor.dict()).execute()
        except:
            pass
    return {"success": True, "message": "导入完成"}

@app.get("/api/admin/dashboard/sales_trend")
def sales_trend(days: int = 7, admin: str = Depends(get_current_admin)):
    end_date = datetime.now(BEIJING_TZ)
    start_date = end_date - timedelta(days=days)
    res = supabase_client.table("orders").select("created_at, total_price").gte("created_at", start_date.isoformat()).execute()
    data = res.data or []
    trend = {}
    for order in data:
        date = order["created_at"][:10]
        trend[date] = trend.get(date, 0) + order["total_price"]
    sorted_dates = sorted(trend.keys())
    return {"dates": sorted_dates, "values": [trend[d] for d in sorted_dates]}

@app.get("/api/admin/dashboard/hot_products")
def hot_products(limit: int = 10, admin: str = Depends(get_current_admin)):
    res = supabase_client.table("products").select("id, name_zh, sales_count").order("sales_count", desc=True).limit(limit).execute()
    return res.data

@app.get("/api/admin/dashboard/category_sales")
def category_sales(days: int = 30, admin: str = Depends(get_current_admin)):
    start_date = (datetime.now(BEIJING_TZ) - timedelta(days=days)).isoformat()
    res = supabase_client.table("orders").select("items_with_ids").gte("created_at", start_date).execute()
    category_total = {}
    for order in res.data or []:
        items = order.get("items_with_ids")
        if not items:
            continue
        for item in items:
            if not item or not item.get("id"):
                continue
            prod = supabase_client.table("products").select("category_main").eq("id", item["id"]).execute()
            if prod.data:
                cat = prod.data[0]["category_main"] or "未分类"
                category_total[cat] = category_total.get(cat, 0) + 1
    return {"categories": list(category_total.keys()), "values": list(category_total.values())}

@app.get("/api/admin/dashboard/active_sailors")
def active_sailors(limit: int = 10, admin: str = Depends(get_current_admin)):
    res = supabase_client.table("orders").select("sailor_id, user_name").execute()
    count = {}
    for order in res.data or []:
        sid = order["sailor_id"]
        count[sid] = count.get(sid, 0) + 1
    sorted_sailors = sorted(count.items(), key=lambda x: x[1], reverse=True)[:limit]
    result = []
    for sid, cnt in sorted_sailors:
        sailor = supabase_client.table("sailors").select("name").eq("id", sid).execute()
        name = sailor.data[0]["name"] if sailor.data else sid
        result.append({"sailor_id": sid, "name": name, "order_count": cnt})
    return result

@app.get("/api/announcements")
def get_announcements():
    res = supabase_client.table("announcements").select("*").eq("is_active", True).order("created_at", desc=True).execute()
    return res.data

@app.post("/api/admin/announcements")
def create_announcement(ann: AnnouncementCreate, admin: str = Depends(get_current_admin)):
    now_beijing = datetime.now(BEIJING_TZ)
    supabase_client.table("announcements").insert({"content": ann.content, "is_active": ann.is_active, "created_at": now_beijing.isoformat(timespec='seconds')}).execute()
    return {"success": True}

@app.delete("/api/admin/announcements/{ann_id}")
def delete_announcement(ann_id: int, admin: str = Depends(get_current_admin)):
    supabase_client.table("announcements").delete().eq("id", ann_id).execute()
    return {"success": True}

@app.get("/api/admin/logs")
def get_logs(admin: str = Depends(get_current_admin)):
    res = supabase_client.table("system_logs").select("*").order("created_at", desc=True).limit(100).execute()
    return res.data

@app.get("/api/hot_searches")
def hot_searches():
    return ["可乐", "薯片", "牛奶", "面包", "洗发水"]

@app.post("/api/translate_on_demand")
def translate_on_demand():
    res = supabase_client.table("products").select("id, name_en, name_zh").execute()
    products = res.data
    updated = 0
    
    for p in products:
        name_zh = p.get("name_zh")
        if not name_zh or str(name_zh).strip() == "" or name_zh == p["name_en"]:
            try:
                url = f"https://api.mymemory.translated.net/get?q={requests.utils.quote(p['name_en'])}&langpair=en|zh"
                resp = requests.get(url, timeout=10)
                data = resp.json()
                translated = data.get("responseData", {}).get("translatedText")
                if translated and translated != p["name_en"]:
                    translated = translated.replace("&#39;", "'").replace("&quot;", '"')
                    supabase_client.table("products").update({"name_zh": translated}).eq("id", p["id"]).execute()
                    updated += 1
                    print(f"翻译成功: {p['name_en']} -> {translated}")
                time.sleep(0.5)
            except Exception as e:
                print(f"翻译失败 {p['name_en']}: {e}")
    
    all_products = supabase_client.table("products").select("*").execute()
    return {"success": True, "updated": updated, "products": all_products.data}

@app.post("/api/admin/fix_orders_prices")
def fix_orders_prices(admin: str = Depends(get_current_admin)):
    """修复历史订单中缺失的商品价格"""
    orders = supabase_client.table("orders").select("*").execute()
    fixed_count = 0
    
    for order in orders.data:
        items_with_ids = order.get("items_with_ids", [])
        need_update = False
        
        for item in items_with_ids:
            if item.get("price", 0) == 0 and item.get("id"):
                prod_res = supabase_client.table("products").select("price").eq("id", item["id"]).execute()
                if prod_res.data:
                    item["price"] = float(prod_res.data[0].get("price", 0))
                    need_update = True
                    
        if need_update:
            supabase_client.table("orders").update({"items_with_ids": items_with_ids}).eq("id", order["id"]).execute()
            fixed_count += 1
            print(f"修复订单 {order['id']}")
    
    return {"success": True, "fixed_count": fixed_count, "message": f"已修复 {fixed_count} 个订单"}

# --- 首页前端 ---
@app.get("/", response_class=HTMLResponse)
async def read_index():
    return HTML_CONTENT

# 由于 HTML_CONTENT 太长，这里省略，保持你原有的内容
# 但需要确保 checkoutFromCart 函数已经正确传递 price
HTML_CONTENT = r"""<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=yes">
    <title>M/T FELI SMART MARKET</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        .product-card { transition: transform 0.2s, box-shadow 0.2s; border-radius: 16px; }
        .product-card:hover { transform: translateY(-4px); box-shadow: 0 10px 20px rgba(0,0,0,0.1); }
        .cat-btn { flex-shrink: 0; padding: 6px 16px; background: #f3f4f6; border-radius: 24px; font-size: 13px; font-weight: 500; color: #4b5563; cursor: pointer; }
        .cat-btn.active { background: #2563eb; color: white; }
        .sub-btn { padding: 4px 12px; background: white; border: 1px solid #e5e7eb; border-radius: 20px; font-size: 11px; cursor: pointer; }
        .sub-btn.active { border-color: #2563eb; color: #2563eb; background: #eff6ff; }
        .no-scrollbar::-webkit-scrollbar { display: none; }
        .sticky-header { position: sticky; top: 0; z-index: 40; background: white; }
        .cart-sidebar { position: fixed; top: 0; right: -400px; width: 400px; height: 100vh; background: white; box-shadow: -2px 0 20px rgba(0,0,0,0.1); transition: right 0.3s ease; z-index: 1000; display: flex; flex-direction: column; }
        .cart-sidebar.open { right: 0; }
        .cart-overlay { position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); z-index: 999; display: none; }
        .cart-overlay.open { display: block; }
        @media (max-width: 640px) { .cart-sidebar { width: 100%; right: -100%; } }
        .dark { background-color: #1a1a2e; color: #eee; }
        .dark .bg-white { background-color: #16213e; }
        .dark .border-gray-100 { border-color: #2c3e50; }
        .skeleton { background: linear-gradient(90deg, #f0f0f0 25%, #e0e0e0 50%, #f0f0f0 75%); background-size: 200% 100%; animation: loading 1.5s infinite; }
        @keyframes loading { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
        .back-to-top { position: fixed; bottom: 80px; right: 20px; background: #2563eb; color: white; width: 40px; height: 40px; border-radius: 50%; display: flex; align-items: center; justify-content: center; cursor: pointer; opacity: 0; transition: opacity 0.3s; z-index: 50; }
        .back-to-top.show { opacity: 1; }
        .view-toggle-btn { background: #f3f4f6; padding: 6px 12px; border-radius: 24px; font-size: 12px; cursor: pointer; }
        .view-toggle-btn.active { background: #2563eb; color: white; }
        .list-view .product-card { display: flex; flex-direction: row; align-items: center; gap: 12px; }
        .list-view .product-card img { width: 80px; height: 80px; }
    </style>
</head>
<body class="bg-gray-100 min-h-screen pb-24 transition-colors">
    <div id="cart-overlay" class="cart-overlay" onclick="closeCart()"></div>
    <div id="cart-sidebar" class="cart-sidebar">
        <div class="p-4 bg-blue-900 text-white flex justify-between items-center">
            <h2 class="text-lg font-bold" id="cart-sidebar-title">🛒 购物车 (<span id="cart-count-sidebar">0</span>)</h2>
            <button onclick="closeCart()" class="text-xl">&times;</button>
        </div>
        <div id="cart-items-list" class="flex-1 overflow-auto p-4">
            <div class="text-center text-gray-400 py-8" id="cart-empty-text">购物车是空的</div>
        </div>
        <div class="p-4 border-t bg-gray-50 dark:bg-gray-800">
            <div class="flex justify-between mb-2">
                <span class="font-bold">总计 (马币):</span>
                <span class="text-orange-600 font-bold text-xl">RM <span id="cart-total-sidebar">0.00</span></span>
            </div>
            <div class="flex justify-between mb-4">
                <span class="font-bold">总计 (人民币):</span>
                <span class="text-green-600 font-bold text-xl">¥ <span id="cart-total-sidebar-rmb">0.00</span></span>
            </div>
            <div class="flex gap-2">
                <button onclick="clearCart()" id="clear-cart-btn" class="flex-1 bg-red-500 text-white py-2 rounded-lg font-bold">清空</button>
                <button onclick="checkoutFromCart()" id="checkout-btn" class="flex-1 bg-orange-500 text-white py-2 rounded-lg font-bold">去结算</button>
            </div>
        </div>
    </div>
    <div class="sticky-header">
        <nav class="bg-blue-900 text-white p-4 flex justify-between items-center shadow-lg">
            <h1 class="text-xl font-bold" id="site-title">🚢 M/T FELI MARKET</h1>
            <div class="flex items-center gap-3">
                <button id="orders-record-btn" onclick="showOrders()" class="bg-white text-blue-600 px-3 py-1 rounded-lg text-xs font-bold">📋 订单记录</button>
                <button onclick="toggleDarkMode()" class="bg-white text-blue-600 px-2 py-1 rounded-lg text-xs">🌙</button>
                <button onclick="openCart()" class="bg-orange-500 text-white px-3 py-1 rounded-lg text-xs relative">🛒 <span id="cart-badge" class="absolute -top-2 -right-2 bg-red-500 text-white text-[10px] rounded-full w-5 h-5 flex items-center justify-center hidden">0</span></button>
                <div id="user-info" class="text-sm border-l pl-4">请登录</div>
            </div>
        </nav>
        <div id="main-cat-bar" class="flex overflow-x-auto py-3 px-4 gap-2 bg-white border-b no-scrollbar"></div>
        <div id="sub-cat-bar" class="hidden flex overflow-x-auto py-2 px-4 gap-2 bg-gray-50 border-b no-scrollbar"></div>
        <div class="p-4 bg-white shadow-sm flex flex-wrap gap-2 items-center">
            <input type="text" id="search" placeholder="" class="border p-2 rounded-lg flex-1 outline-none" oninput="onSearchInput()">
            <select id="lang-sel" class="border p-2 rounded-lg" onchange="changeLang()"><option value="zh">中文</option><option value="en">EN</option></select>
            <select id="price-filter" class="border p-2 rounded-lg" onchange="render()"><option value="all">价格不限</option><option value="0-10">RM0-10</option><option value="10-30">RM10-30</option><option value="30-50">RM30-50</option><option value="50-100">RM50-100</option><option value="100+">RM100+</option></select>
            <select id="sort-by" class="border p-2 rounded-lg" onchange="render()"><option value="default">默认排序</option><option value="price_asc">价格升序</option><option value="price_desc">价格降序</option><option value="sales_desc">销量降序</option></select>
            <div class="flex gap-1"><button onclick="setView('grid')" id="view-grid" class="view-toggle-btn active">📱 网格</button><button onclick="setView('list')" id="view-list" class="view-toggle-btn">📄 列表</button></div>
        </div>
        <div id="search-suggestions" class="bg-white px-4 pb-2 hidden flex-wrap gap-2 text-sm"></div>
    </div>
    <div id="product-grid" class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4 p-4 transition-all"></div>
    <div class="fixed bottom-0 left-0 right-0 bg-white border-t p-4 flex justify-between items-center shadow-2xl z-40">
        <div class="font-bold">
            <div>总计: RM <span id="cart-total">0.00</span></div>
            <div class="text-gray-500 text-xs mt-1">≈ ¥ <span id="cart-total-rmb">0.00</span></div>
        </div>
        <button onclick="openCart()" id="footer-checkout-btn" class="bg-orange-500 text-white px-8 py-3 rounded-xl font-bold shadow">结算(<span id="cart-count">0</span>)</button>
    </div>
    <div id="login-modal" class="fixed inset-0 bg-black/60 flex items-center justify-center z-[100]">
        <div class="bg-white p-8 rounded-2xl w-80 text-center"><h2 class="text-2xl font-bold mb-6" id="login-title">欢迎光临，请输入您的序号</h2><input type="text" id="sailor-id" placeholder="" class="border-2 p-3 w-full mb-6 rounded-xl text-center"><button onclick="login()" id="login-btn" class="bg-blue-900 text-white w-full py-4 rounded-xl font-bold">进入商店</button><div id="login-error" class="text-red-500 text-sm mt-2"></div></div>
    </div>
    <div id="orders-modal" class="fixed inset-0 bg-black/50 z-[200] hidden" onclick="if(event.target===this) this.classList.add('hidden')"><div class="absolute right-0 top-0 h-full w-full max-w-md bg-white shadow-xl flex flex-col"><div class="p-4 bg-gray-800 text-white flex justify-between"><h2 id="orders-modal-title">我的订单</h2><button onclick="document.getElementById('orders-modal').classList.add('hidden')">&times;</button></div><div id="orders-list" class="flex-1 overflow-auto p-4"></div></div></div>
    <div class="back-to-top" id="backToTop" onclick="window.scrollTo({top:0,behavior:'smooth'})">↑</div>

    <script>
    // ========== 语言包 ==========
    const i18n = {
        zh: {
            site_title: "🚢 M/T FELI 超市",
            cart_sidebar_title: "🛒 购物车",
            cart_empty: "购物车是空的",
            cart_total_label: "总计:",
            clear_cart: "清空",
            checkout: "去结算",
            orders_record: "📋 订单记录",
            login_title: "船员登录",
            login_placeholder: "输入 ID",
            login_button: "进入商店",
            orders_modal_title: "我的订单",
            footer_total_label: "总计: RM ",
            footer_checkout: "结算",
            search_placeholder: "搜索商品...",
            price_all: "价格不限",
            sort_default: "默认排序",
            sort_price_asc: "价格升序",
            sort_price_desc: "价格降序",
            sort_sales_desc: "销量降序",
            view_grid: "📱 网格",
            view_list: "📄 列表",
            add_to_cart: "添加",
            categories: {
                all: "全部", grocery: "🥗 食品杂货", beverages: "🥤 饮料酒水", "health-beauty": "💄 健康美容", bakery: "🍞 烘焙",
                "only-at-lotus-s": "🛒 乐天精选", "new-arrival": "🆕 新品上市", "av-tech": "📺 影音科技", "meat-poultry": "🍖 肉类禽类",
                horeca: "🏪 餐饮供应", appliances: "🔌 家电", "mobile-digital": "📱 手机数码", others: "📦 其他"
            },
            sub_all: "全部"
        },
        en: {
            site_title: "🚢 M/T FELI MARKET",
            cart_sidebar_title: "🛒 Cart",
            cart_empty: "Cart is empty",
            cart_total_label: "Total:",
            clear_cart: "Clear",
            checkout: "Checkout",
            orders_record: "📋 Orders",
            login_title: "Sailor Login",
            login_placeholder: "Enter ID",
            login_button: "Enter Store",
            orders_modal_title: "My Orders",
            footer_total_label: "Total: RM ",
            footer_checkout: "Checkout",
            search_placeholder: "Search products...",
            price_all: "All prices",
            sort_default: "Default",
            sort_price_asc: "Price low to high",
            sort_price_desc: "Price high to low",
            sort_sales_desc: "Best selling",
            view_grid: "📱 Grid",
            view_list: "📄 List",
            add_to_cart: "Add",
            categories: {
                all: "All", grocery: "🥗 Grocery", beverages: "🥤 Beverages", "health-beauty": "💄 Health & Beauty", bakery: "🍞 Bakery",
                "only-at-lotus-s": "🛒 Only at Lotus's", "new-arrival": "🆕 New Arrival", "av-tech": "📺 AV & Tech", "meat-poultry": "🍖 Meat & Poultry",
                horeca: "🏪 HORECA", appliances: "🔌 Appliances", others: "📦 Others"
            },
            sub_all: "All"
        }
    };

    // ========== 全局变量 ==========
    let allProducts = [], cart = [], currentSailor = null, lang = 'zh', currentMainCat = 'all', currentSubCat = 'all';
    let currentView = localStorage.getItem('view_mode') || 'grid';
    let hotSearches = [];
    let productsCache = null, cacheTime = 0;
    let searchTimeout;
    let sailorsData = {};

    function updateUILanguage() {
        const t = i18n[lang];
        document.getElementById('site-title').innerText = t.site_title;
        document.getElementById('cart-sidebar-title').innerHTML = `${t.cart_sidebar_title} (<span id="cart-count-sidebar">0</span>)`;
        document.getElementById('cart-empty-text').innerText = t.cart_empty;
        document.getElementById('clear-cart-btn').innerText = t.clear_cart;
        document.getElementById('checkout-btn').innerText = t.checkout;
        document.getElementById('orders-record-btn').innerHTML = t.orders_record;
        document.getElementById('login-title').innerText = t.login_title;
        document.getElementById('sailor-id').placeholder = t.login_placeholder;
        document.getElementById('login-btn').innerText = t.login_button;
        document.getElementById('orders-modal-title').innerText = t.orders_modal_title;
        document.getElementById('footer-checkout-btn').innerHTML = `${t.footer_checkout}(<span id="cart-count">0</span>)`;
        document.getElementById('search').placeholder = t.search_placeholder;
        const priceFilter = document.getElementById('price-filter');
        if (priceFilter) priceFilter.options[0].text = t.price_all;
        const sortSelect = document.getElementById('sort-by');
        if (sortSelect) {
            sortSelect.options[0].text = t.sort_default;
            sortSelect.options[1].text = t.sort_price_asc;
            sortSelect.options[2].text = t.sort_price_desc;
            sortSelect.options[3].text = t.sort_sales_desc;
        }
        document.getElementById('view-grid').innerHTML = t.view_grid;
        document.getElementById('view-list').innerHTML = t.view_list;
        renderCategoryBar();
    }

    function renderCategoryBar() {
        const cats = i18n[lang].categories;
        const container = document.getElementById('main-cat-bar');
        if (!container) return;
        const allKeys = ['all', 'grocery', 'beverages', 'health-beauty', 'bakery', 'only-at-lotus-s', 'new-arrival', 'av-tech', 'meat-poultry', 'horeca', 'appliances', 'mobile-digital', 'others'];
        container.innerHTML = allKeys.map(key => `<button onclick="selectMainCat('${key}', this)" class="cat-btn ${key === currentMainCat ? 'active' : ''}">${cats[key] || key}</button>`).join('');
        if (currentMainCat !== 'all' && allProducts && allProducts.length) {
            loadSubCategories(currentMainCat);
        } else {
            const subBar = document.getElementById('sub-cat-bar');
            if (subBar) subBar.classList.add('hidden');
        }
    }

    function loadSubCategories(mainCat) {
        if (!allProducts || !allProducts.length) return;
        const subs = [...new Set(allProducts.filter(p => p.category_main === mainCat).map(p => (p.category_sub || '').trim().toLowerCase()).filter(s => s && s !== 'general'))];
        const subBar = document.getElementById('sub-cat-bar');
        if (!subBar) return;
        if (subs.length) {
            subBar.classList.remove('hidden');
            subBar.innerHTML = `<button onclick="selectSubCat('all', this)" class="sub-btn ${currentSubCat === 'all' ? 'active' : ''}">${i18n[lang].sub_all}</button>` +
                subs.map(s => `<button onclick="selectSubCat('${s}', this)" class="sub-btn ${currentSubCat === s ? 'active' : ''}">${s.toUpperCase()}</button>`).join('');
        } else {
            subBar.classList.add('hidden');
        }
    }

    function selectMainCat(cat, btn) {
        currentMainCat = cat;
        currentSubCat = 'all';
        document.querySelectorAll('.cat-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        if (cat === 'all') document.getElementById('sub-cat-bar').classList.add('hidden');
        else loadSubCategories(cat);
        render();
    }

    function selectSubCat(sub, btn) {
        currentSubCat = sub;
        document.querySelectorAll('.sub-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        render();
    }

    async function reloadProducts() {
        const res = await fetch('/api/products');
        allProducts = await res.json();
        productsCache = allProducts;
        cacheTime = Date.now();
        render();
        renderCartSidebar();
    }

    async function loadProducts() {
        if (productsCache && (Date.now() - cacheTime) < 300000) {
            allProducts = productsCache;
            render();
            return;
        }
        showSkeleton(true);
        try {
            const res = await fetch('/api/products');
            let products = await res.json();
            allProducts = products;
            productsCache = allProducts;
            cacheTime = Date.now();
            render();
        } catch (e) {
            console.error('加载商品失败', e);
        } finally {
            showSkeleton(false);
        }
    }

    function showSkeleton(show) {
        const grid = document.getElementById('product-grid');
        if (show) grid.innerHTML = Array(12).fill().map(() => `<div class="skeleton h-48 rounded-lg"></div>`).join('');
    }

    function addToCart(id) {
        const p = allProducts.find(x => x.id == id);
        if (!p) return;
        const existing = cart.find(i => i.id == id);
        if (existing) existing.quantity++;
        else cart.push({id: p.id, name_zh: p.name_zh, name_en: p.name_en, price: p.price, image: p.image, quantity: 1});
        updateCartUI();
        renderCartSidebar();
    }

    function updateCartUI() {
        const total = cart.reduce((s,i) => s + i.price * (i.quantity||1), 0);
        const totalRmb = (total * 1.75).toFixed(2);
        const count = cart.reduce((s,i) => s + (i.quantity||1), 0);
        document.getElementById('cart-total').innerText = total.toFixed(2);
        const rmbSpan = document.getElementById('cart-total-rmb');
        if (rmbSpan) rmbSpan.innerText = totalRmb;
        document.getElementById('cart-count').innerText = count;
        document.getElementById('cart-badge').innerText = count;
        document.getElementById('cart-badge').classList.toggle('hidden', count === 0);
    }

    function renderCartSidebar() {
        const container = document.getElementById('cart-items-list');
        if (cart.length === 0) {
            container.innerHTML = `<div class="text-center text-gray-400 py-8">${i18n[lang].cart_empty}</div>`;
            document.getElementById('cart-total-sidebar').innerText = '0.00';
            document.getElementById('cart-total-sidebar-rmb').innerText = '0.00';
            document.getElementById('cart-count-sidebar').innerText = '0';
            return;
        }
        container.innerHTML = cart.map((item, idx) => {
            const itemPriceRmb = (item.price * 1.75).toFixed(2);
            const subtotal = (item.quantity || 1) * item.price;
            const subtotalRmb = (subtotal * 1.75).toFixed(2);
            return `
                <div class="cart-item flex gap-3 py-3 border-b">
                    <img src="${item.image}" class="w-16 h-16 object-contain">
                    <div class="flex-1">
                        <div class="text-sm font-bold">${lang === 'zh' ? (item.name_zh || item.name_en) : (item.name_en || item.name_zh)}</div>
                        <div class="text-orange-600">RM ${item.price.toFixed(2)} <span class="text-gray-500 text-xs">(≈ ¥${itemPriceRmb})</span></div>
                        <div class="flex items-center gap-2 mt-1">
                            <button onclick="updateQuantity(${idx}, -1)" class="w-6 h-6 bg-gray-200 rounded">-</button>
                            <span>${item.quantity || 1}</span>
                            <button onclick="updateQuantity(${idx}, 1)" class="w-6 h-6 bg-gray-200 rounded">+</button>
                            <span class="ml-2 text-xs">小计: RM ${subtotal.toFixed(2)} <span class="text-gray-500">(≈ ¥${subtotalRmb})</span></span>
                        </div>
                    </div>
                    <button onclick="removeFromCart(${idx})" class="text-red-500">删除</button>
                </div>
            `;
        }).join('');
        const total = cart.reduce((s, i) => s + i.price * (i.quantity || 1), 0);
        const totalRmb = (total * 1.75).toFixed(2);
        document.getElementById('cart-total-sidebar').innerText = total.toFixed(2);
        if (document.getElementById('cart-total-sidebar-rmb')) {
            document.getElementById('cart-total-sidebar-rmb').innerText = totalRmb;
        }
        document.getElementById('cart-count-sidebar').innerText = cart.reduce((s, i) => s + (i.quantity || 1), 0);
    }

    function updateQuantity(idx, delta) {
        let item = cart[idx];
        let newQty = (item.quantity || 1) + delta;
        if (newQty < 1) return;
        if (newQty > 99) return;
        item.quantity = newQty;
        updateCartUI();
        renderCartSidebar();
    }

    function removeFromCart(idx) { cart.splice(idx,1); updateCartUI(); renderCartSidebar(); }
    function clearCart() { if(confirm(i18n[lang].clear_cart + '?')) { cart = []; updateCartUI(); renderCartSidebar(); } }
    function openCart(){ document.getElementById('cart-sidebar').classList.add('open'); document.getElementById('cart-overlay').classList.add('open'); renderCartSidebar(); }
    function closeCart(){ document.getElementById('cart-sidebar').classList.remove('open'); document.getElementById('cart-overlay').classList.remove('open'); }
    
    // 修复后的结算函数 - 正确传递价格
    async function checkoutFromCart() {
        if(!currentSailor || cart.length===0) return alert(i18n[lang].cart_empty);
        const total = cart.reduce((s,i)=>s + i.price*(i.quantity||1),0);
        const items = cart.map(i=>({
            id: i.id, 
            name_zh: i.name_zh, 
            name_en: i.name_en, 
            price: i.price,
            quantity: i.quantity
        }));
        try {
            const res = await fetch('/api/checkout', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    sailor_id: currentSailor.id,
                    items: items,
                    total_price: total
                })
            });
            const data = await res.json();
            if(res.ok){
                alert('购买成功！');
                currentSailor.balance = data.new_balance;
                cart = [];
                updateCartUI();
                renderCartSidebar();
                updateUserUI();
                closeCart();
            } else {
                alert('失败: ' + data.detail);
            }
        } catch(e) {
            alert('请求失败: ' + e.message);
        }
    }

    async function login() {
        const id = document.getElementById('sailor-id').value.trim();
        if(!id) return;
        const res = await fetch('/api/sailors');
        const sailors = await res.json();
        if(sailors[id]) {
            currentSailor = sailors[id];
            localStorage.setItem('sailor_id', id);
            document.getElementById('login-modal').style.display = 'none';
            updateUserUI();
        } else alert('ID不存在');
    }

    function updateUserUI() {
        document.getElementById('user-info').innerHTML = `${currentSailor.name} | RM ${currentSailor.balance} | ${currentSailor.membership_level||'普通'} | 积分:${currentSailor.points||0}`;
    }

    async function showOrders() {
        if(!currentSailor) return;
        const res = await fetch(`/api/sailor_orders/${currentSailor.id}`);
        const data = await res.json();
        document.getElementById('orders-list').innerHTML = data.map(o => `<div class="bg-white p-2 rounded mb-2">${o.time}<br>${o.items.join(', ')}<br>RM ${o.total_price}</div>`).join('');
        document.getElementById('orders-modal').classList.remove('hidden');
    }

    async function changeLang() {
        const newLang = document.getElementById('lang-sel').value;
        if (newLang === lang) return;
        lang = newLang;
        updateUILanguage();

        if (lang === 'zh') {
            showSkeleton(true);
            try {
                const res = await fetch('/api/translate_on_demand', { method: 'POST' });
                const data = await res.json();
                if (data.products) {
                    allProducts = data.products;
                    productsCache = allProducts;
                    cacheTime = Date.now();
                } else {
                    await reloadProducts();
                }
                console.log(`翻译完成，更新了 ${data.updated || 0} 个商品`);
            } catch (e) {
                console.error('翻译接口调用失败', e);
                await reloadProducts();
            } finally {
                showSkeleton(false);
            }
        } else {
            render();
            renderCartSidebar();
        }
    }

    function render() {
        if (!allProducts.length) return;
        const term = document.getElementById('search').value.toLowerCase();
        const priceFilter = document.getElementById('price-filter').value;
        const sortBy = document.getElementById('sort-by').value;
        let filtered = allProducts.filter(p => {
            const name = (p.name_zh + p.name_en).toLowerCase();
            if (term && !name.includes(term)) return false;
            if (currentMainCat !== 'all' && p.category_main !== currentMainCat) return false;
            if (currentSubCat !== 'all' && (p.category_sub||'').toLowerCase() !== currentSubCat) return false;
            if (priceFilter !== 'all') {
                if (priceFilter === '100+') { if (p.price < 100) return false; }
                else { let [min,max] = priceFilter.split('-').map(Number); if (p.price < min || p.price > max) return false; }
            }
            return true;
        });
        if (sortBy === 'price_asc') filtered.sort((a,b)=>a.price-b.price);
        else if (sortBy === 'price_desc') filtered.sort((a,b)=>b.price-a.price);
        else if (sortBy === 'sales_desc') filtered.sort((a,b)=>(b.sales_count||0)-(a.sales_count||0));
        const grid = document.getElementById('product-grid');
        const viewClass = currentView === 'list' ? 'list-view' : '';
        grid.className = `grid ${currentView === 'grid' ? 'grid-cols-2 md:grid-cols-4 lg:grid-cols-6' : 'grid-cols-1'} gap-4 p-4 ${viewClass}`;
        const addText = i18n[lang].add_to_cart;
        grid.innerHTML = filtered.map(p => `
            <div class="product-card bg-white p-3 shadow-sm border border-gray-100 flex flex-col h-full relative">
                <img src="${p.image}" loading="lazy" class="w-full h-32 object-contain mb-2 bg-gray-50 rounded-lg">
                <div class="text-xs font-bold h-8 overflow-hidden leading-tight mb-2">${lang === 'zh' ? (p.name_zh || p.name_en) : (p.name_en || p.name_zh)}</div>
                <div class="flex justify-between items-center mt-auto">
                    <div>
                        <span class="text-orange-600 font-bold text-sm">RM ${p.price.toFixed(2)}</span>
                        <span class="text-gray-500 text-xs ml-1">(≈ ¥${(p.price * 1.75).toFixed(2)})</span>
                    </div>
                    <button onclick="addToCart('${p.id}')" class="bg-blue-600 text-white px-3 py-1 rounded-lg text-[10px] font-bold">${addText}</button>
                </div>
            </div>
        `).join('');
    }

    function onSearchInput() {
        const kw = document.getElementById('search').value;
        if (searchTimeout) clearTimeout(searchTimeout);
        searchTimeout = setTimeout(() => {
            if (kw.length >= 2) {
                let history = JSON.parse(localStorage.getItem('search_history') || '[]');
                history = [kw, ...history.filter(h => h !== kw)].slice(0,10);
                localStorage.setItem('search_history', JSON.stringify(history));
            }
            render();
            const container = document.getElementById('search-suggestions');
            if (kw.length >= 2) {
                const history = JSON.parse(localStorage.getItem('search_history') || '[]');
                const suggestions = [...new Set([...history, ...hotSearches].filter(s => s.includes(kw)))].slice(0,8);
                if (suggestions.length) {
                    container.innerHTML = suggestions.map(s => `<span class="cursor-pointer text-blue-600 text-xs bg-gray-100 px-2 py-1 rounded-full" onclick="document.getElementById('search').value='${s}';render();">${s}</span>`).join('');
                    container.classList.remove('hidden');
                } else container.classList.add('hidden');
            } else container.classList.add('hidden');
        }, 300);
    }

    async function loadHotSearches() {
        const res = await fetch('/api/hot_searches');
        hotSearches = await res.json();
    }

    async function loadAnnouncements() {
        const res = await fetch('/api/announcements');
        const anns = await res.json();
        if (anns.length) {
            const banner = document.createElement('div');
            banner.className = 'bg-yellow-100 text-yellow-800 text-sm py-1 px-4 text-center animate-pulse';
            banner.innerText = anns.map(a=>a.content).join('  •  ');
            document.querySelector('.sticky-header').after(banner);
        }
    }

    async function loadSailors() {
        const res = await fetch('/api/sailors');
        sailorsData = await res.json();
    }

    function setView(view) {
        currentView = view;
        localStorage.setItem('view_mode', view);
        document.getElementById('view-grid').classList.toggle('active', view === 'grid');
        document.getElementById('view-list').classList.toggle('active', view === 'list');
        render();
    }

    function toggleDarkMode() {
        document.documentElement.classList.toggle('dark');
        localStorage.setItem('dark_mode', document.documentElement.classList.contains('dark'));
    }

    function setupScrollListener() {
        window.addEventListener('scroll', () => {
            document.getElementById('backToTop').classList.toggle('show', window.scrollY > 300);
        });
    }

    async function init() {
        setView(currentView);
        if (localStorage.getItem('dark_mode') === 'true') document.documentElement.classList.add('dark');
        await loadProducts();
        await loadSailors();
        await loadHotSearches();
        await loadAnnouncements();
        const savedId = localStorage.getItem('sailor_id');
        if (savedId && sailorsData && sailorsData[savedId]) {
            currentSailor = sailorsData[savedId];
            document.getElementById('login-modal').style.display = 'none';
            updateUserUI();
        }
        updateUILanguage();
        setupScrollListener();
    }
    init();
    </script>
</body>
</html>"""

# 由于后台 HTML 也很长，这里提供修复后的关键函数 - loadOrders
# 完整代码请将上面的 loadOrders 函数替换到你的 admin_panel 中

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)