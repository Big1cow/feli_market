import os
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response  # 添加 Response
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
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends, Query, Request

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

# 定义一个子模型
class OrderItem(BaseModel):
    id: Optional[Union[int, str, float]] = None
    name: Optional[str] = None
    name_zh: Optional[str] = None
    price: float = 0.0  # 默认值为0，但我们会从前端传
    quantity: int = 1

class PurchaseRequest(BaseModel):
    sailor_id: str
    items: List[Union[OrderItem, str, dict]] # 允许更丰富的类型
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

# --- API 路由（原有保留）---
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
        # 直接查出所有字段，不要手动组装列表，防止漏掉 items_with_ids
        res = supabase_client.table("orders").select("*").eq("sailor_id", sailor_id).order("created_at", desc=True).execute()
        
        # 为了兼容你前端显示的 time 格式，我们只做一个字段映射
        output = []
        for o in (res.data or []):
            output.append({
                "time": o["created_at"].replace("T", " ")[:19] if o.get("created_at") else "N/A",
                "items": o.get("items", []),
                "items_with_ids": o.get("items_with_ids", []), # <--- 关键：必须把这个传给前端
                "total_price": o.get("total_price", 0)
            })
        return output
    except Exception as e:
        print(f"Error fetching orders: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/checkout")
def api_checkout(req: PurchaseRequest):
    try:
        # 1. 验证船员是否存在
        res = supabase_client.table("sailors").select("*").eq("id", str(req.sailor_id)).execute()
        if not res.data:
            return JSONResponse(status_code=404, content={"detail": "船员不存在"})
        sailor = res.data[0]

        # 2. 强制使用数据库真实价格，忽略前端传递的任何价格
        items_for_order = []
        items_detailed_to_save = []
        total_price_calculated = 0.0

        for item in req.items:
            # --- 兼容 Pydantic 对象和字典两种形式 ---
            if hasattr(item, 'id'):
                p_id = item.id
                qty = item.quantity
            elif isinstance(item, dict):
                p_id = item.get("id")
                qty = item.get("quantity", 1)
            else:
                continue   # 无法识别的类型，跳过

            if not p_id:
                continue

            # 必须从数据库获取最新价格和名称
            p_res = supabase_client.table("products").select("price, name_zh, name_en").eq("id", p_id).execute()
            if not p_res.data:
                continue
            product = p_res.data[0]
            price = float(product["price"])
            name = product.get("name_zh") or product.get("name_en") or "未知商品"

            for _ in range(qty):
                items_for_order.append(name)
                items_detailed_to_save.append({
                    "id": p_id,
                    "name": name,
                    "price": price
                })
            total_price_calculated += price * qty

            # 更新销量（安全写法，避免一次性长链调用出错）
            try:
                # 先获取当前销量
                sales_res = supabase_client.table("products").select("sales_count").eq("id", p_id).execute()
                if sales_res.data:
                    current_sales = sales_res.data[0].get("sales_count", 0) or 0
                    supabase_client.table("products").update({"sales_count": current_sales + qty}).eq("id", p_id).execute()
            except Exception:
                pass   # 销量更新失败不影响主流程

        # 如果计算结果与前端传的总价差异过大（容忍0.01误差），使用后端计算值
        if abs(total_price_calculated - float(req.total_price)) > 0.01:
            print(f"价格不一致警告: 前端 {req.total_price} vs 后端 {total_price_calculated}")
            req.total_price = total_price_calculated

        current_balance = float(sailor.get("balance", 0) or 0)
        new_balance = round(current_balance - float(req.total_price), 2)
        old_total_spent = float(sailor.get("total_spent", 0) or 0)
        new_total_spent = round(old_total_spent + float(req.total_price), 2)

        # 3. 原子操作：更新余额时增加余额检查条件，防止并发超扣
        update_res = supabase_client.table("sailors").update({
            "balance": new_balance,
            "total_spent": new_total_spent
        }).eq("id", str(req.sailor_id)).gte("balance", float(req.total_price)).execute()

        if not update_res.data:
            return JSONResponse(status_code=400, content={"detail": "余额不足或系统繁忙，请稍后重试"})

        # 4. 插入订单（此时余额已成功扣减）
        beijing_time = datetime.now(timezone(timedelta(hours=8)))
        order_data = {
            "sailor_id": str(req.sailor_id),
            "user_name": sailor.get("name", "未知船员"),
            "items": items_for_order,
            "items_with_ids": items_detailed_to_save,
            "total_price": float(req.total_price),
            "created_at": beijing_time.isoformat()
        }
        order_res = supabase_client.table("orders").insert(order_data).execute()

        # 5. 更新会员等级（非关键操作）
        update_membership(str(req.sailor_id), float(req.total_price))

        return {
            "status": "success",
            "new_balance": new_balance,
            "order_id": order_res.data[0].get("id") if order_res.data else None
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={"status": "error", "detail": f"系统错误: {str(e)}"}
        )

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
def admin_login(creds: AdminLogin, request: Request):   # 添加 Request 依赖
    res = supabase_client.table("admin_users").select("*").eq("username", creds.username).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    admin = res.data[0]
    if not bcrypt.checkpw(creds.password.encode(), admin["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_admin_token(creds.username)

    now_beijing = datetime.now(BEIJING_TZ)
    client_ip = request.headers.get("X-Forwarded-For", request.client.host).split(",")[0].strip()

    supabase_client.table("system_logs").insert({
        "admin_id": admin["id"],
        "action": "login",
        "details": {},   # 可以为空或放额外信息
        "ip_address": client_ip,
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
    all: bool = False,           # 新增：是否获取全部
    category: str = None,        # 新增：分类筛选
    admin: str = Depends(get_current_admin)
):
    query = supabase_client.table("products").select("*")
    if category:
        query = query.eq("category_main", category)
    
    if all:
        # 返回全部商品（不分页）
        res = query.execute()
        return {"data": res.data, "total": len(res.data), "page": 1, "page_size": len(res.data)}
    else:
        # 分页逻辑
        start = (page - 1) * page_size
        end = start + page_size - 1
        res = query.range(start, end).execute()
        # 获取总数（忽略分页）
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
    try:
        # 获取订单数据
        orders = admin_orders(sailor_id, admin)
        if not orders:
            # 如果没有订单，创建一个空的 DataFrame，至少包含提示信息
            df = pd.DataFrame([{"提示": "没有符合条件的订单"}])
        else:
            # 处理复杂字段：将 items_with_ids 和 items 转换为字符串，便于 Excel 显示
            processed_orders = []
            for order in orders:
                order_copy = order.copy()
                # 将 items_with_ids JSONB 字段转为格式化的字符串
                if order_copy.get("items_with_ids"):
                    try:
                        items_str = json.dumps(order_copy["items_with_ids"], ensure_ascii=False, indent=2)
                    except:
                        items_str = str(order_copy["items_with_ids"])
                    order_copy["items_with_ids"] = items_str
                # items 字段同样处理
                if order_copy.get("items"):
                    order_copy["items"] = str(order_copy["items"])
                processed_orders.append(order_copy)
            df = pd.DataFrame(processed_orders)

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name="Orders")
        output.seek(0)
        return Response(
            content=output.read(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=orders.xlsx"}
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")

@app.put("/api/admin/sailors/{sailor_id}")
def admin_update_sailor(sailor_id: str, sailor: Sailor, admin: str = Depends(get_current_admin)):
    # 检查船员是否存在
    existing = supabase_client.table("sailors").select("id").eq("id", sailor_id).execute()
    if not existing.data:
        raise HTTPException(status_code=404, detail="船员不存在")
    # 更新数据（不允许修改 id）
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
    """前端切换语言时调用：翻译缺失中文名的商品并更新数据库"""
    res = supabase_client.table("products").select("id, name_en, name_zh").execute()
    products = res.data
    updated = 0
    
    for p in products:
        name_zh = p.get("name_zh")
        # 安全判断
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

# --- 首页（完整前端，带稳定翻译功能）---
@app.get("/", response_class=HTMLResponse)
async def read_index():
    return HTML_CONTENT
HTML_CONTENT = r"""
<!DOCTYPE html>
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
        #orders-list {
    background-color: #f8fafc;
    padding: 16px;
}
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
    let searchHistory = JSON.parse(localStorage.getItem('search_history') || '[]');
    let hotSearches = [];
    let productsCache = null, cacheTime = 0;
    let productsImageMap = {};   // 用于存储商品ID到图片URL的映射
    let searchTimeout;
    let sailorsData = {};

    // ========== UI 语言更新 ==========
    function updateUILanguage() {
    const t = i18n[lang];
    document.getElementById('site-title').innerText = t.site_title;
    document.getElementById('cart-sidebar-title').innerHTML = `${t.cart_sidebar_title} (<span id="cart-count-sidebar">0</span>)`;
    document.getElementById('cart-empty-text').innerText = t.cart_empty;
    // document.getElementById('cart-total-label').innerText = t.cart_total_label; // 注释掉
    document.getElementById('clear-cart-btn').innerText = t.clear_cart;
    document.getElementById('checkout-btn').innerText = t.checkout;
    document.getElementById('orders-record-btn').innerHTML = t.orders_record;
    document.getElementById('login-title').innerText = t.login_title;
    document.getElementById('sailor-id').placeholder = t.login_placeholder;
    document.getElementById('login-btn').innerText = t.login_button;
    document.getElementById('orders-modal-title').innerText = t.orders_modal_title;
    // document.getElementById('footer-total-label').innerHTML = `${t.footer_total_label}<span id="cart-total">0.00</span>`; // 注释掉，因为该元素不存在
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

    // ========== 重新加载商品（从服务器获取最新数据） ==========
    async function reloadProducts() {
        const res = await fetch('/api/products');
        allProducts = await res.json();
        productsCache = allProducts;
        cacheTime = Date.now();
        render();
        renderCartSidebar();
    }

    // ========== 商品加载（不包含前端翻译） ==========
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

    // ========== 购物车相关 ==========
    function addToCart(id) {
    const p = allProducts.find(x => x.id == id);
    if (!p) return;
    const existing = cart.find(i => i.id == id);
    if (existing) existing.quantity++;
    else cart.push({
        id: p.id, 
        name_zh: p.name_zh, 
        name_en: p.name_en, 
        price: p.price, 
        image: p.image,   // 确保有这一行
        quantity: 1
    });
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
        container.innerHTML = `<div class="flex flex-col items-center justify-center h-64 text-gray-400">
            <span class="text-5xl mb-3">🛒</span>
            <span>${i18n[lang].cart_empty}</span>
        </div>`;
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
            <div class="flex gap-4 py-4 border-b border-gray-100 hover:bg-gray-50 rounded-lg px-2 transition">
                <img src="${item.image || 'https://via.placeholder.com/60?text=🍕'}" class="w-16 h-16 rounded-xl object-cover bg-gray-100" onerror="this.src='https://via.placeholder.com/60?text=🍕'">
                <div class="flex-1">
                    <div class="font-medium text-gray-800 text-sm leading-tight">${lang === 'zh' ? (item.name_zh || item.name_en) : (item.name_en || item.name_zh)}</div>
                    <div class="flex items-baseline gap-2 mt-1">
                        <span class="text-orange-600 font-bold">RM ${item.price.toFixed(2)}</span>
                        <span class="text-gray-400 text-xs">≈ ¥${itemPriceRmb}</span>
                    </div>
                    <div class="flex items-center justify-between mt-2">
                        <div class="flex items-center gap-2">
                            <button onclick="updateQuantity(${idx}, -1)" class="w-7 h-7 bg-gray-100 rounded-full text-gray-600 hover:bg-gray-200 text-lg leading-6">−</button>
                            <span class="w-6 text-center font-medium">${item.quantity || 1}</span>
                            <button onclick="updateQuantity(${idx}, 1)" class="w-7 h-7 bg-gray-100 rounded-full text-gray-600 hover:bg-gray-200 text-lg leading-6">+</button>
                        </div>
                        <span class="text-sm font-medium text-gray-700">RM ${subtotal.toFixed(2)}</span>
                    </div>
                </div>
                <button onclick="removeFromCart(${idx})" class="text-red-400 hover:text-red-600 p-1">🗑️</button>
            </div>
        `;
    }).join('');

    const total = cart.reduce((s, i) => s + i.price * (i.quantity || 1), 0);
    const totalRmb = (total * 1.75).toFixed(2);
    document.getElementById('cart-total-sidebar').innerText = total.toFixed(2);
    document.getElementById('cart-total-sidebar-rmb').innerText = totalRmb;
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

    // ========== 其他功能 ==========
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
    const modal = document.getElementById('orders-modal');
    const list = document.getElementById('orders-list');
    const title = document.getElementById('orders-modal-title');
    
    const lang = document.getElementById('lang-sel').value;
    title.innerText = i18n[lang].orders_modal_title;
    modal.classList.remove('hidden');
    list.innerHTML = '<div class="p-10 text-center text-blue-500 animate-pulse">⚓ 正在同步航行账单...</div>';

    if (!currentSailor) {
        list.innerHTML = '<div class="p-10 text-center text-red-400">请先选择您的名字</div>';
        return;
    }

    try {
        const res = await fetch(`/api/sailor_orders/${currentSailor.id}?t=${Date.now()}`);
        if (!res.ok) throw new Error('订单加载失败');
        const orders = await res.json();

        if (!orders || orders.length === 0) {
            list.innerHTML = `<div class="py-20 text-center text-gray-400">📦<br>暂无历史订单</div>`;
            return;
        }

        // 等待商品图片映射加载（用于显示图片）
        await loadProductsImageMapIfNeeded();

        list.innerHTML = orders.map(order => {
            // 汇总商品数量与价格
            const rawItems = order.items_with_ids || [];
            let itemsArray = [];
            try {
                itemsArray = typeof rawItems === 'string' ? JSON.parse(rawItems) : rawItems;
            } catch (e) {
                itemsArray = [];
            }

            const itemCounts = {};
            itemsArray.forEach(item => {
                const id = item.id;
                const name = item.name || '未知商品';
                const price = parseFloat(item.price) || 0;
                const img = productsImageMap[id] || 'https://via.placeholder.com/40?text=🍕';
                if (!itemCounts[id]) {
                    itemCounts[id] = { name, price, count: 0, img };
                }
                itemCounts[id].count += 1;
            });

            const itemsHtml = Object.entries(itemCounts).map(([id, info]) => {
                const subtotal = (info.price * info.count).toFixed(2);
                return `
                    <div class="flex items-center justify-between py-3 border-b border-gray-100 last:border-0">
                        <div class="flex items-center gap-3">
                            <img src="${info.img}" class="w-10 h-10 rounded-lg object-cover bg-gray-100" onerror="this.src='https://via.placeholder.com/40?text=🍕'">
                            <div>
                                <div class="font-medium text-gray-800">${info.name}</div>
                                <div class="text-xs text-gray-500">单价 RM ${info.price.toFixed(2)}</div>
                            </div>
                        </div>
                        <div class="text-right">
                            <div class="font-bold text-blue-600">x${info.count}</div>
                            <div class="text-sm text-gray-600">RM ${subtotal}</div>
                        </div>
                    </div>
                `;
            }).join('');

            const dateStr = new Date(order.created_at).toLocaleString('zh-CN', { hour12: false });

            return `
            <div class="bg-white rounded-2xl shadow-sm border border-gray-200 mb-5 overflow-hidden transition hover:shadow-md">
                <!-- 订单头部 -->
                <div class="bg-gradient-to-r from-blue-50 to-indigo-50 px-5 py-3 flex justify-between items-center border-b border-gray-200">
                    <div>
                        <div class="text-[10px] uppercase tracking-wider text-gray-500 font-semibold">下单时间</div>
                        <div class="text-sm font-medium text-gray-700">${dateStr}</div>
                    </div>
                    <div class="flex items-center gap-2">
                        <span class="bg-green-100 text-green-700 text-[10px] px-3 py-1 rounded-full font-bold flex items-center gap-1">
                            ✅ 已完成
                        </span>
                    </div>
                </div>
                
                <!-- 商品明细 -->
                <div class="p-5 bg-white">
                    <div class="mb-3 text-xs font-bold text-gray-400 uppercase tracking-wider flex items-center gap-2">
                        <span>🛍️ 购买商品</span>
                        <span class="bg-gray-200 h-px flex-1"></span>
                    </div>
                    ${itemsHtml}
                </div>
                
                <!-- 总计 -->
                <div class="px-5 py-4 bg-gray-50 flex justify-between items-center border-t border-gray-200">
                    <span class="text-sm font-bold text-gray-500">订单总额</span>
                    <span class="text-2xl font-black text-orange-600">RM ${parseFloat(order.total_price).toFixed(2)}</span>
                </div>
            </div>
            `;
        }).join('');

    } catch (e) {
        console.error("同步失败:", e);
        list.innerHTML = `<div class="p-10 text-center text-red-500 text-xs">同步异常: ${e.message}</div>`;
    }
}

// 辅助函数：加载商品图片映射（用于订单内显示图片）
async function loadProductsImageMapIfNeeded() {
    if (Object.keys(productsImageMap).length > 0) return;
    try {
        const res = await fetch('/api/products');
        const products = await res.json();
        productsImageMap = {};
        products.forEach(p => {
            if (p.id && p.image) {
                productsImageMap[p.id] = p.image;
            }
        });
    } catch (e) {
        console.warn('加载商品图片映射失败', e);
    }
}

    async function changeLang() {
    const newLang = document.getElementById('lang-sel').value;
    if (newLang === lang) return;
    lang = newLang;
    updateUILanguage();

    if (lang === 'zh') {
        showSkeleton(true);
        try {
            await fetch('/api/translate_on_demand', { method: 'POST' });
            await reloadProducts();
        } catch (e) {
            console.error('触发翻译任务失败', e);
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

# --- 管理后台（完整版，已修复 JS 错误）---
@app.get("/admin", response_class=HTMLResponse)
def admin_panel():
    return """<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=yes">
    <title>M/T FELI 管理后台</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        * { font-family: system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .tab-btn { cursor: pointer; transition: all 0.2s; border-bottom: 2px solid transparent; }
        .tab-btn.active { border-bottom-color: #3b82f6; color: #2563eb; font-weight: 600; }
        .admin-table { width: 100%; border-collapse: separate; border-spacing: 0; border-radius: 12px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        .admin-table th { background-color: #f8fafc; padding: 12px 16px; text-align: left; font-weight: 600; color: #1e293b; border-bottom: 1px solid #e2e8f0; }
        .admin-table td { padding: 12px 16px; border-bottom: 1px solid #f1f5f9; background-color: white; vertical-align: top; }
        .admin-table tr:hover td { background-color: #fefce8; }
        .scrollable-x { overflow-x: auto; }
        .badge { display: inline-block; padding: 2px 8px; border-radius: 9999px; font-size: 0.75rem; font-weight: 500; }
        .badge-active { background: #dcfce7; color: #15803d; }
        .badge-disabled { background: #fee2e2; color: #b91c1c; }
        @media (max-width: 768px) { .admin-table th, .admin-table td { padding: 8px 12px; } }
    </style>
</head>
<body class="bg-gradient-to-br from-slate-50 to-slate-100 min-h-screen">
<div class="max-w-7xl mx-auto px-4 py-6">
    <div class="flex flex-wrap justify-between items-center gap-4 mb-8 bg-white p-4 rounded-2xl shadow-sm">
        <div>
            <h1 class="text-2xl font-bold bg-gradient-to-r from-blue-900 to-blue-600 bg-clip-text text-transparent">🚢 M/T FELI 管理后台</h1>
            <p class="text-gray-500 text-sm mt-1">订单 · 商品 · 船员 · 数据看板</p>
        </div>
        <div class="flex items-center gap-3">
            <span id="admin-name" class="font-medium text-gray-700"></span>
            <button onclick="logout()" class="bg-red-500 hover:bg-red-600 text-white px-4 py-2 rounded-xl text-sm font-medium transition shadow-sm">🚪 退出</button>
        </div>
    </div>
    <div class="flex flex-wrap gap-1 border-b border-gray-200 bg-white rounded-t-xl px-4 pt-2">
        <button onclick="switchTab('products')" class="tab-btn px-5 py-3 text-sm font-medium text-gray-600 hover:text-blue-600 transition">📦 商品管理</button>
        <button onclick="switchTab('orders')" class="tab-btn px-5 py-3 text-sm font-medium text-gray-600 hover:text-blue-600 transition">📋 订单管理</button>
        <button onclick="switchTab('sailors')" class="tab-btn px-5 py-3 text-sm font-medium text-gray-600 hover:text-blue-600 transition">⚓ 船员管理</button>
        <button onclick="switchTab('dashboard')" class="tab-btn px-5 py-3 text-sm font-medium text-gray-600 hover:text-blue-600 transition">📊 数据看板</button>
        <button onclick="switchTab('settings')" class="tab-btn px-5 py-3 text-sm font-medium text-gray-600 hover:text-blue-600 transition">⚙️ 系统设置</button>
    </div>
   <div id="tab-products" class="tab-content bg-white rounded-b-xl rounded-tr-xl shadow-sm p-5 mt-1">
    <div class="flex justify-between items-center mb-4 flex-wrap gap-2">
        <h2 class="text-lg font-bold text-gray-800">商品列表</h2>
        <button onclick="showAddProduct()" class="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg text-sm font-medium shadow">➕ 添加商品</button>
    </div>
    <!-- 分类按钮栏 -->
    <div id="admin-cat-bar" class="flex flex-wrap gap-2 mb-4 pb-2 border-b">
        <button onclick="filterProductsByCategory('')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white transition">全部</button>
        <button onclick="filterProductsByCategory('grocery')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🥗 食品杂货</button>
        <button onclick="filterProductsByCategory('beverages')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🥤 饮料酒水</button>
        <button onclick="filterProductsByCategory('health-beauty')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">💄 健康美容</button>
        <button onclick="filterProductsByCategory('bakery')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🍞 烘焙</button>
        <button onclick="filterProductsByCategory('only-at-lotus-s')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🛒 乐天精选</button>
        <button onclick="filterProductsByCategory('new-arrival')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🆕 新品上市</button>
        <button onclick="filterProductsByCategory('av-tech')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">📺 影音科技</button>
        <button onclick="filterProductsByCategory('meat-poultry')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🍖 肉类禽类</button>
        <button onclick="filterProductsByCategory('horeca')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🏪 餐饮供应</button>
        <button onclick="filterProductsByCategory('appliances')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">🔌 家电</button>
        <button onclick="filterProductsByCategory('mobile-digital')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">📱 手机数码</button>
        <button onclick="filterProductsByCategory('others')" class="cat-filter-btn px-3 py-1 rounded-full text-sm bg-gray-200 hover:bg-blue-500 hover:text-white">📦 其他</button>
    </div>
    <div id="product-list" class="scrollable-x"></div>
</div>
        <div id="product-list" class="scrollable-x"></div>
    </div>
    <div id="tab-orders" class="tab-content bg-white rounded-b-xl rounded-tr-xl shadow-sm p-5 mt-1">
        <h2 class="text-lg font-bold text-gray-800 mb-3">订单查询与导出</h2>
        <div class="flex flex-wrap gap-3 mb-4 items-end">
            <div>
                <label class="block text-xs text-gray-500 mb-1">船员ID</label>
                <input type="text" id="search-sailor-id" placeholder="例如 CREW001" class="border border-gray-300 rounded-lg px-3 py-2 w-48 focus:ring-2 focus:ring-blue-400">
            </div>
            <button onclick="loadOrders()" class="bg-blue-600 hover:bg-blue-700 text-white px-5 py-2 rounded-lg text-sm font-medium">🔍 搜索</button>
            <button onclick="exportOrders()" class="bg-emerald-600 hover:bg-emerald-700 text-white px-5 py-2 rounded-lg text-sm font-medium">📎 导出Excel</button>
        </div>
        <div id="orders-table" class="scrollable-x"></div>
    </div>
    <div id="tab-sailors" class="tab-content bg-white rounded-b-xl rounded-tr-xl shadow-sm p-5 mt-1">
        <div class="flex flex-wrap justify-between items-center gap-3 mb-4">
            <h2 class="text-lg font-bold text-gray-800">船员信息</h2>
            <div class="flex gap-2">
                <input type="file" id="import-csv" accept=".csv" class="text-sm border rounded-lg px-2 py-1">
                <button onclick="batchImport()" class="bg-purple-600 hover:bg-purple-700 text-white px-4 py-2 rounded-lg text-sm">📂 批量导入</button>
                <button onclick="showAddSailor()" class="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg text-sm">➕ 添加船员</button>
            </div>
        </div>
        <div id="sailors-table" class="scrollable-x"></div>
    </div>
    <div id="tab-dashboard" class="tab-content bg-white rounded-b-xl rounded-tr-xl shadow-sm p-5 mt-1">
        <h2 class="text-lg font-bold text-gray-800 mb-4">销售趋势</h2>
        <canvas id="salesChart" width="400" height="200" class="mb-8"></canvas>
        <div class="grid md:grid-cols-2 gap-6">
            <div>
                <h3 class="font-semibold text-gray-700 mb-2">🔥 热销商品TOP10</h3>
                <div id="hot-products" class="space-y-1"></div>
            </div>
            <div>
                <h3 class="font-semibold text-gray-700 mb-2">🥧 分类销售占比</h3>
                <canvas id="categoryChart" width="300" height="200"></canvas>
            </div>
        </div>
    </div>
    <div id="tab-settings" class="tab-content bg-white rounded-b-xl rounded-tr-xl shadow-sm p-5 mt-1">
        <h2 class="text-lg font-bold text-gray-800 mb-3">📢 公告管理</h2>
        <textarea id="ann-content" rows="2" class="border border-gray-300 rounded-lg w-full p-2 mb-2" placeholder="输入公告内容..."></textarea>
        <button onclick="addAnnouncement()" class="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm mb-6">发布公告</button>
        <div id="ann-list" class="space-y-2 mb-8"></div>
        <h2 class="text-lg font-bold text-gray-800 mb-3">📜 系统日志</h2>
        <div id="logs" class="bg-gray-50 rounded-lg p-3 text-xs font-mono max-h-64 overflow-auto"></div>
    </div>
</div>




    <!-- 商品编辑/添加模态框 -->
<div id="product-modal" class="fixed inset-0 bg-black/50 z-[300] hidden items-center justify-center" onclick="if(event.target===this) closeProductModal()">
    <div class="bg-white rounded-xl max-w-md w-full mx-4 shadow-2xl">
        <div class="bg-gradient-to-r from-blue-900 to-blue-700 px-6 py-4 rounded-t-xl flex justify-between items-center">
            <h3 id="product-modal-title" class="text-white font-bold text-lg">添加商品</h3>
            <button onclick="closeProductModal()" class="text-white text-2xl hover:text-gray-200">&times;</button>
        </div>
        <div class="p-6 space-y-4">
            <input type="hidden" id="product-id">
            <div><label class="block text-sm font-medium">中文名 *</label><input id="product-name-zh" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">英文名 *</label><input id="product-name-en" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">价格 (RM) *</label><input id="product-price" type="number" step="0.01" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">图片 URL</label><input id="product-image" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">主分类</label><select id="product-category-main" class="w-full border rounded p-2">
                <option value="grocery">食品杂货</option><option value="beverages">饮料酒水</option><option value="health-beauty">健康美容</option>
                <option value="bakery">烘焙</option><option value="only-at-lotus-s">乐天精选</option><option value="new-arrival">新品上市</option>
                <option value="av-tech">影音科技</option><option value="meat-poultry">肉类禽类</option><option value="horeca">餐饮供应</option>
                <option value="appliances">家电</option><option value="mobile-digital">手机数码</option><option value="others">其他</option>
            </select></div>
            <div><label class="block text-sm font-medium">子分类 (可选)</label><input id="product-category-sub" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">来源</label><input id="product-source" value="JD" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">库存</label><input id="product-stock" type="number" value="999" class="w-full border rounded p-2"></div>
            <div class="flex gap-2 pt-2">
                <button onclick="saveProduct()" class="flex-1 bg-blue-600 text-white py-2 rounded-lg">保存</button>
                <button onclick="closeProductModal()" class="flex-1 bg-gray-300 py-2 rounded-lg">取消</button>
            </div>
        </div>
    </div>
</div>

<!-- 船员编辑/添加模态框 -->
<div id="sailor-modal" class="fixed inset-0 bg-black/50 z-[300] hidden items-center justify-center" onclick="if(event.target===this) closeSailorModal()">
    <div class="bg-white rounded-xl max-w-md w-full mx-4 shadow-2xl">
        <div class="bg-gradient-to-r from-green-900 to-green-700 px-6 py-4 rounded-t-xl flex justify-between items-center">
            <h3 id="sailor-modal-title" class="text-white font-bold text-lg">添加船员</h3>
            <button onclick="closeSailorModal()" class="text-white text-2xl hover:text-gray-200">&times;</button>
        </div>
        <div class="p-6 space-y-4">
            <input type="hidden" id="sailor-id">
            <div><label class="block text-sm font-medium">船员ID *</label><input id="sailor-id-input" class="w-full border rounded p-2" placeholder="例如 CREW001"></div>
            <div><label class="block text-sm font-medium">姓名 *</label><input id="sailor-name" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">余额 (RM)</label><input id="sailor-balance" type="number" step="0.01" value="88888" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">角色</label><input id="sailor-role" value="Crew" class="w-full border rounded p-2"></div>
            <div><label class="block text-sm font-medium">状态</label><select id="sailor-status" class="w-full border rounded p-2">
                <option value="active">启用</option><option value="disabled">禁用</option>
            </select></div>
            <div class="flex gap-2 pt-2">
                <button onclick="saveSailor()" class="flex-1 bg-blue-600 text-white py-2 rounded-lg">保存</button>
                <button onclick="closeSailorModal()" class="flex-1 bg-gray-300 py-2 rounded-lg">取消</button>
            </div>
        </div>
    </div>
</div>


<script>
    let adminToken = localStorage.getItem('admin_token');
    let productsImageMap = {};

    async function loadProductsImageMap() {
        try {
            const res = await fetch('/api/products');
            const products = await res.json();
            productsImageMap = {};
            products.forEach(p => {
                if (p.id && p.image) {
                    productsImageMap[p.id] = p.image;
                }
            });
            console.log(`✅ 加载了 ${Object.keys(productsImageMap).length} 个商品图片`);
        } catch (e) {
            console.error('加载商品图片映射失败', e);
        }
    }

    let currentProductCategory = '';  // 当前选中的分类（空字符串表示全部）

    async function filterProductsByCategory(category) {
    currentProductCategory = category;
    // 高亮当前选中的分类按钮
    document.querySelectorAll('#admin-cat-bar .cat-filter-btn').forEach(btn => {
        btn.classList.remove('bg-blue-500', 'text-white');
        btn.classList.add('bg-gray-200');
    });
    if (category === '') {
        const allBtn = document.querySelector('#admin-cat-bar .cat-filter-btn:first-child');
        if (allBtn) allBtn.classList.add('bg-blue-500', 'text-white');
    } else {
        const activeBtn = Array.from(document.querySelectorAll('#admin-cat-bar .cat-filter-btn')).find(btn => btn.getAttribute('onclick').includes(category));
        if (activeBtn) activeBtn.classList.add('bg-blue-500', 'text-white');
    }
    await loadProducts();  // 重新加载商品
}

    if (!adminToken) showLogin();
    else { document.getElementById('admin-name').innerText = localStorage.getItem('admin_username'); loadTab('products'); }

    function showLogin() {
        let pwd = prompt('🔐 管理员密码');
        if (pwd) {
            fetch('/api/admin/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ username: 'admin', password: pwd })
            })
            .then(r => r.json())
            .then(data => {
                if (data.token) {
                    localStorage.setItem('admin_token', data.token);
                    localStorage.setItem('admin_username', data.username);
                    location.reload();
                } else alert('❌ 登录失败，密码错误');
            })
            .catch(() => alert('网络错误'));
        }
    }

    function logout() { localStorage.clear(); location.reload(); }

    function switchTab(tab) {
        document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
        document.getElementById(`tab-${tab}`).classList.add('active');
        loadTab(tab);
        document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
        event.target.classList.add('active');
    }

    function loadTab(tab) {
        if (tab === 'products') {
    currentProductCategory = '';  // 重置分类
    // 重置按钮高亮（全部按钮高亮）
    document.querySelectorAll('#admin-cat-bar .cat-filter-btn').forEach(btn => {
        btn.classList.remove('bg-blue-500', 'text-white');
        btn.classList.add('bg-gray-200');
    });
    const allBtn = document.querySelector('#admin-cat-bar .cat-filter-btn:first-child');
    if (allBtn) allBtn.classList.add('bg-blue-500', 'text-white');
    loadProducts();
}
        else if (tab === 'orders') loadOrders();
        else if (tab === 'sailors') loadSailors();
        else if (tab === 'dashboard') loadDashboard();
        else if (tab === 'settings') loadSettings();
    }

    // 修复：正确的商品加载函数（使用后端API）
    async function loadProducts() {
    const token = localStorage.getItem('admin_token');
    let url = `/api/admin/products?admin_token=${token}&all=true`;
    if (currentProductCategory) {
        url += `&category=${encodeURIComponent(currentProductCategory)}`;
    }
    try {
        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const products = data.data || [];
        const container = document.getElementById('product-list');
        if (!products.length) {
            container.innerHTML = '<div class="text-center text-gray-400 py-8">暂无商品</div>';
            return;
        }
        container.innerHTML = `
            <table class="admin-table">
                <thead><tr><th>ID</th><th>中文名</th><th>英文名</th><th>价格(RM)</th><th>分类</th><th>操作</th></tr></thead>
                <tbody>${products.map(p => `
                    <tr>
                        <td class="font-mono text-xs">${p.id}</td>
                        <td>${escapeHtml(p.name_zh || '')}</td>
                        <td>${escapeHtml(p.name_en || '')}</td>
                        <td>${parseFloat(p.price).toFixed(2)}</td>
                        <td>${p.category_main || '-'}</td>
                        <td><button onclick="editProduct(${p.id})" class="text-blue-600 mr-2">编辑</button><button onclick="deleteProduct(${p.id})" class="text-red-500">删除</button></td>
                    </tr>`).join('')}</tbody>
            </table>`;
    } catch (e) {
        console.error('加载商品失败', e);
        document.getElementById('product-list').innerHTML = '<div class="text-red-500 py-8">加载失败: ' + e.message + '</div>';
    }
}

    async function loadOrders() {
    // 确保商品图片映射表已加载
    if (Object.keys(productsImageMap).length === 0) {
        await loadProductsImageMap();
    }

    const sid = document.getElementById('search-sailor-id').value;
    try {
        const res = await fetch(`/api/admin/orders?admin_token=${localStorage.getItem('admin_token')}&sailor_id=${sid}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();

        if (!data.length) {
            document.getElementById('orders-table').innerHTML = '<div class="text-center text-gray-400 py-8">暂无订单</div>';
            return;
        }

        // 表头更新说明
        let tableHtml = `<table class="admin-table w-full border-collapse">
            <thead>
                <tr class="bg-gray-50 text-xs">
                    <th class="p-2 border text-left">时间</th>
                    <th class="p-2 border text-left">船员</th>
                    <th class="p-2 border text-left">商品明细 (单价 | 数量 | 小计)</th>
                    <th class="p-2 border text-left">总额(RM)</th>
                </tr>
            </thead>
            <tbody>`;

        for (const order of data) {
            let itemsList = '';
            
            // --- 内部计数与价格计算逻辑 ---
            const tallyItems = (items, isObject) => {
                const counts = {};
                items.forEach(item => {
                    const name = isObject ? (item.name || '未知商品') : item;
                    const id = isObject ? (item.id || '') : '';
                    // 优先获取 item 里的 price，如果没有则设为 0
                    const price = isObject ? (parseFloat(item.price) || 0) : 0;
                    
                    if (!counts[name]) {
                        counts[name] = { count: 0, id: id, price: price };
                    }
                    counts[name].count += 1;
                });
                return counts;
            };

            // 处理不同格式的订单数据
            let summarized = {};
            if (order.items_with_ids && order.items_with_ids.length) {
                summarized = tallyItems(order.items_with_ids, true);
            } else if (order.items && order.items.length) {
                summarized = tallyItems(order.items, false);
            }

            // 生成商品清单 HTML
            if (Object.keys(summarized).length > 0) {
                itemsList = Object.entries(summarized).map(([name, info], idx) => {
                    const imgUrl = productsImageMap[info.id];
                    const imgHtml = imgUrl 
                        ? `<img src="${imgUrl}" class="w-8 h-8 object-cover rounded mr-2 inline-block border" onerror="this.style.display='none'">` 
                        : '<span class="w-8 h-8 bg-gray-100 rounded mr-2 inline-block text-center text-xs pt-2">📦</span>';
                    
                    // 计算单项总价 (单价 * 数量)
                    const itemSubtotal = (info.price * info.count).toFixed(2);
                    const unitPrice = info.price.toFixed(2);

                    return `
                    <div class="flex items-center justify-between py-2 border-b border-gray-100 last:border-0 hover:bg-gray-50">
                        <div class="flex items-center flex-1">
                            <span class="text-gray-400 text-[10px] mr-1">${idx + 1}.</span>
                            ${imgHtml}
                            <div class="flex flex-col">
                                <span class="text-sm font-medium leading-tight">${escapeHtml(name)}</span>
                                <span class="text-[10px] text-gray-400">Unit: RM ${unitPrice}</span>
                            </div>
                        </div>
                        <div class="text-right ml-4 min-w-[80px]">
                            <div class="text-xs font-bold text-blue-600">x${info.count}</div>
                            <div class="text-xs font-bold text-gray-700">RM ${itemSubtotal}</div>
                        </div>
                    </div>`;
                }).join('');
            } else {
                itemsList = '<span class="text-gray-400 text-xs">无商品数据</span>';
            }

            // 拼接行
            tableHtml += `
            <tr class="hover:bg-gray-50">
                <td class="p-2 border text-[10px] text-gray-500 whitespace-nowrap">
                    ${new Date(order.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}
                </td>
                <td class="p-2 border">
                    <div class="text-sm font-bold">${escapeHtml(order.user_name || '未知')}</div>
                    <div class="text-[10px] text-gray-400">${order.sailor_id}</div>
                </td>
                <td class="p-2 border min-w-[280px]">${itemsList}</td>
                <td class="p-2 border">
                    <div class="text-[10px] text-gray-400">Grand Total</div>
                    <div class="font-bold text-orange-600 text-sm">RM ${parseFloat(order.total_price || 0).toFixed(2)}</div>
                </td>
            </tr>`;
        }

        tableHtml += `</tbody></table>`;
        document.getElementById('orders-table').innerHTML = tableHtml;

    } catch (e) {
        console.error('加载订单失败:', e);
        document.getElementById('orders-table').innerHTML = `<div class="text-red-500 py-8 text-center">加载失败: ${e.message}</div>`;
    }
}

    async function exportOrders() {
        const sid = document.getElementById('search-sailor-id').value;
        window.open(`/api/admin/orders/export?admin_token=${localStorage.getItem('admin_token')}&sailor_id=${sid}`);
    }

    async function loadSailors() {
        const res = await fetch(`/api/admin/sailors/list?admin_token=${localStorage.getItem('admin_token')}`);
        const data = await res.json();
        document.getElementById('sailors-table').innerHTML = `
            <table class="admin-table">
                <thead><tr><th style="min-width:100px">船员ID</th><th style="min-width:140px">姓名</th><th>余额(RM)</th><th>积分</th><th>等级</th><th>状态</th><th>操作</th></tr></thead>
                <tbody>${data.data.map(s => `
                    <tr>
                        <td class="font-mono text-xs">${escapeHtml(s.id)}</td>
                        <td class="font-medium">${escapeHtml(s.name)}</td>
                        <td>${parseFloat(s.balance).toFixed(2)}</td>
                        <td>${s.points || 0}</td>
                        <td><span class="badge ${s.membership_level==='钻石'?'bg-amber-100 text-amber-800':s.membership_level==='黄金'?'bg-yellow-100 text-yellow-800':'bg-gray-100'}">${s.membership_level || '普通'}</span></td>
                        <td><span class="badge ${s.status==='active'?'badge-active':'badge-disabled'}">${s.status==='active'?'启用':'禁用'}</span></td>
                        <td>
    <button onclick="editSailor('${s.id}')" class="text-green-600 text-sm mr-2">编辑</button>
    <button onclick="adjustBalance('${s.id}')" class="text-blue-600 text-sm mr-2">充值/扣减</button>
    <button onclick="toggleStatus('${s.id}')" class="text-orange-600 text-sm">切换状态</button>
</td>
                    </tr>`).join('')}</tbody>
            </table>`;
    }

    async function loadDashboard() {
        const token = localStorage.getItem('admin_token');
        const trend = await fetch(`/api/admin/dashboard/sales_trend?admin_token=${token}`).then(r=>r.json());
        const hot = await fetch(`/api/admin/dashboard/hot_products?admin_token=${token}`).then(r=>r.json());
        const cat = await fetch(`/api/admin/dashboard/category_sales?admin_token=${token}`).then(r=>r.json());
        new Chart(document.getElementById('salesChart'), { type: 'line', data: { labels: trend.dates, datasets: [{ label: '销售额 (RM)', data: trend.values, borderColor: '#3b82f6', tension: 0.3 }] } });
        new Chart(document.getElementById('categoryChart'), { type: 'pie', data: { labels: cat.categories, datasets: [{ data: cat.values, backgroundColor: ['#f97316','#10b981','#8b5cf6','#ec489a','#06b6d4'] }] } });
        document.getElementById('hot-products').innerHTML = hot.map(p => `<div class="flex justify-between border-b py-1"><span>${escapeHtml(p.name_zh)}</span><span class="font-mono">销量 ${p.sales_count || 0}</span></div>`).join('');
    }

    async function loadSettings() {
        const token = localStorage.getItem('admin_token');
        const ann = await fetch('/api/announcements').then(r=>r.json());
        const logs = await fetch(`/api/admin/logs?admin_token=${token}`).then(r=>r.json());
        document.getElementById('ann-list').innerHTML = ann.map(a => `<div class="flex justify-between bg-gray-50 p-2 rounded"><span>📢 ${escapeHtml(a.content)}</span><button onclick="deleteAnn(${a.id})" class="text-red-500 text-xs">删除</button></div>`).join('');
        document.getElementById('logs').innerHTML = logs.map(l => `<div class="border-b border-gray-200 py-1">[${l.created_at}] ${l.action}</div>`).join('');
    }

    function adjustBalance(id) {
        let amt = prompt('输入金额（正数充值，负数扣减）');
        if (amt !== null && !isNaN(parseFloat(amt))) {
            let action = parseFloat(amt) >= 0 ? 'add' : 'deduct';
            fetch(`/api/admin/sailors/${id}/balance?admin_token=${localStorage.getItem('admin_token')}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ amount: Math.abs(parseFloat(amt)), action: action })
            }).then(() => loadSailors());
        }
    }

    function toggleStatus(id) {
        fetch(`/api/admin/sailors/${id}/toggle_status?admin_token=${localStorage.getItem('admin_token')}`, { method: 'POST' }).then(() => loadSailors());
    }

    function batchImport() {
        let file = document.getElementById('import-csv').files[0];
        if (!file) return alert('请选择CSV文件');
        let form = new FormData();
        form.append('file', file);
        fetch(`/api/admin/sailors/batch_import?admin_token=${localStorage.getItem('admin_token')}`, { method: 'POST', body: form }).then(() => loadSailors());
    }

    function addAnnouncement() {
        let content = document.getElementById('ann-content').value;
        if (!content) return;
        fetch(`/api/admin/announcements?admin_token=${localStorage.getItem('admin_token')}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content: content })
        }).then(() => { loadSettings(); document.getElementById('ann-content').value = ''; });
    }

    function deleteAnn(id) {
        fetch(`/api/admin/announcements/${id}?admin_token=${localStorage.getItem('admin_token')}`, { method: 'DELETE' }).then(() => loadSettings());
    }

    function deleteProduct(id) {
        if (confirm('确定删除此商品？')) {
            fetch(`/api/admin/products/${id}?admin_token=${localStorage.getItem('admin_token')}`, { method: 'DELETE' }).then(() => loadProducts());
        }
    }

    function editProduct(id) { alert('编辑功能请在后端实现'); }
    function showAddProduct() { alert('请通过Supabase直接添加商品，或扩展此功能'); }

    function escapeHtml(str) {
        if (!str) return '';
        return str.replace(/[&<>]/g, function(m) {
            if (m === '&') return '&amp;';
            if (m === '<') return '&lt;';
            if (m === '>') return '&gt;';
            return m;
        });
    }

    // ========== 船员管理（添加/编辑）函数 ==========
function showAddSailor() {
    document.getElementById('sailor-modal-title').innerText = '添加船员';
    document.getElementById('sailor-id').value = '';
    document.getElementById('sailor-id-input').value = '';
    document.getElementById('sailor-name').value = '';
    document.getElementById('sailor-balance').value = '88888';
    document.getElementById('sailor-role').value = 'Crew';
    document.getElementById('sailor-status').value = 'active';
    document.getElementById('sailor-modal').classList.remove('hidden');
    document.getElementById('sailor-modal').style.display = 'flex';
}

async function editSailor(id) {
    const token = localStorage.getItem('admin_token');
    const res = await fetch(`/api/admin/sailors/list?admin_token=${token}`);
    const data = await res.json();
    const sailor = data.data.find(s => s.id == id);
    if (!sailor) return;
    document.getElementById('sailor-modal-title').innerText = '编辑船员';
    document.getElementById('sailor-id').value = sailor.id;
    document.getElementById('sailor-id-input').value = sailor.id;
    document.getElementById('sailor-id-input').disabled = true;  // ID 不可修改
    document.getElementById('sailor-name').value = sailor.name;
    document.getElementById('sailor-balance').value = sailor.balance;
    document.getElementById('sailor-role').value = sailor.role || 'Crew';
    document.getElementById('sailor-status').value = sailor.status || 'active';
    document.getElementById('sailor-modal').classList.remove('hidden');
    document.getElementById('sailor-modal').style.display = 'flex';
}

function closeSailorModal() {
    document.getElementById('sailor-modal').classList.add('hidden');
    document.getElementById('sailor-modal').style.display = 'none';
    const idInput = document.getElementById('sailor-id-input');
    if (idInput) idInput.disabled = false;
}

async function saveSailor() {
    const token = localStorage.getItem('admin_token');
    const id = document.getElementById('sailor-id').value;
    const sailorData = {
        id: document.getElementById('sailor-id-input').value,
        name: document.getElementById('sailor-name').value,
        balance: parseFloat(document.getElementById('sailor-balance').value),
        role: document.getElementById('sailor-role').value,
        status: document.getElementById('sailor-status').value,
        points: 0,
        total_spent: 0,
        membership_level: '普通'
    };
    if (!sailorData.id || !sailorData.name) {
        alert('请填写船员ID和姓名');
        return;
    }
    try {
        let url, method;
        if (id) {
            url = `/api/admin/sailors/${sailorData.id}?admin_token=${token}`;
            method = 'PUT';
        } else {
            url = `/api/add_sailor?admin_token=${token}`;
            method = 'POST';
        }
        const res = await fetch(url, {
            method: method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(sailorData)
        });
        if (!res.ok) throw new Error(await res.text());
        alert(id ? '船员信息更新成功' : '船员添加成功');
        closeSailorModal();
        loadSailors();  // 刷新列表
    } catch (e) {
        alert('操作失败: ' + e.message);
    }
}

        // ========== 商品管理（添加/编辑）函数 ==========
    function showAddProduct() {
        document.getElementById('product-modal-title').innerText = '添加商品';
        document.getElementById('product-id').value = '';
        document.getElementById('product-name-zh').value = '';
        document.getElementById('product-name-en').value = '';
        document.getElementById('product-price').value = '';
        document.getElementById('product-image').value = '';
        document.getElementById('product-category-main').value = 'grocery';
        document.getElementById('product-category-sub').value = '';
        document.getElementById('product-source').value = 'JD';
        document.getElementById('product-stock').value = '999';
        document.getElementById('product-modal').classList.remove('hidden');
        document.getElementById('product-modal').style.display = 'flex';
    }

    async function editProduct(id) {
        const token = localStorage.getItem('admin_token');
        const res = await fetch(`/api/admin/products?admin_token=${token}&all=true`);
        const data = await res.json();
        const product = data.data.find(p => p.id == id);
        if (!product) return;
        document.getElementById('product-modal-title').innerText = '编辑商品';
        document.getElementById('product-id').value = product.id;
        document.getElementById('product-name-zh').value = product.name_zh || '';
        document.getElementById('product-name-en').value = product.name_en || '';
        document.getElementById('product-price').value = product.price;
        document.getElementById('product-image').value = product.image || '';
        document.getElementById('product-category-main').value = product.category_main || 'grocery';
        document.getElementById('product-category-sub').value = product.category_sub || '';
        document.getElementById('product-source').value = product.source || 'JD';
        document.getElementById('product-stock').value = product.stock || 999;
        document.getElementById('product-modal').classList.remove('hidden');
        document.getElementById('product-modal').style.display = 'flex';
    }

    function closeProductModal() {
        document.getElementById('product-modal').classList.add('hidden');
        document.getElementById('product-modal').style.display = 'none';
    }

    async function saveProduct() {
        const token = localStorage.getItem('admin_token');
        const id = document.getElementById('product-id').value;
        const productData = {
            name_zh: document.getElementById('product-name-zh').value,
            name_en: document.getElementById('product-name-en').value,
            price: parseFloat(document.getElementById('product-price').value),
            image: document.getElementById('product-image').value,
            category_main: document.getElementById('product-category-main').value,
            category_sub: document.getElementById('product-category-sub').value,
            source: document.getElementById('product-source').value,
            stock: parseInt(document.getElementById('product-stock').value)
        };
        if (!productData.name_zh || !productData.name_en || isNaN(productData.price)) {
            alert('请填写中文名、英文名和价格');
            return;
        }
        try {
            let url, method;
            if (id) {
                url = `/api/admin/products/${id}?admin_token=${token}`;
                method = 'PUT';
            } else {
                url = `/api/admin/products?admin_token=${token}`;
                method = 'POST';
            }
            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(productData)
            });
            if (!res.ok) throw new Error(await res.text());
            alert(id ? '商品更新成功' : '商品添加成功');
            closeProductModal();
            loadProducts();
        } catch (e) {
            alert('操作失败: ' + e.message);
        }
    }

</script>
</body>
</html>"""

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
