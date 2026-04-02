from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from datetime import datetime
import json
import os

app = FastAPI()

# --- 1. 数据模型 ---
class Sailor(BaseModel):
    id: str
    name: str
    role: str
    balance: float = 5000.0

class PurchaseRequest(BaseModel):
    sailor_id: str
    items: list
    total_price: float

# --- 2. 内存数据库 (初始数据) ---
# 提醒：在 Vercel 环境下，重启后数据会恢复为此初始状态
sailors_db = {
    "001": {"id": "001", "name": "CAPT XI JUNQI", "balance": 8888.0, "role": "Master"},
    "002": {"id": "002", "name": "FAN JINZHAO", "balance": 5000.0, "role": "C/O"},
}
orders_db = []

# --- 3. 存储保护逻辑 (防止 Vercel 500 错误) ---
def safe_save():
    """尝试持久化数据，若在只读环境则优雅跳过"""
    try:
        # 仅在本地开发环境尝试写入，云端失败不报错
        with open("sailors_local.json", "w", encoding="utf-8") as f:
            json.dump(sailors_db, f, indent=4, ensure_ascii=False)
    except:
        pass

# --- 4. 货单读取 ---
def load_real_products():
    path = os.path.join(os.getcwd(), "products.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except: pass
    return [{"name_en": "No Data", "name_zh": "未找到货单", "price": 0, "image": ""}]

# --- 5. 页面路由 ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🚢 M/T FELI 管理系统</title>
        <style>
            :root { --navy: #001f3f; --gold: #ffd700; --red: #ff4d4f; }
            body { font-family: sans-serif; background: var(--navy); color: white; margin:0; padding:10px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 12px; margin-bottom: 15px; }
            #login-screen { position: fixed; top:0; left:0; width:100%; height:100%; background: var(--navy); z-index:100; display:flex; align-items:center; justify-content:center; flex-direction:column; }
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
            .p-card { background: white; color: #333; padding: 10px; border-radius: 8px; text-align:center; }
            .p-card img { width: 80px; height: 80px; object-fit: contain; }
            .cart-panel { position: fixed; bottom: 0; left:0; width:100%; background: #f1f1f1; color:#333; padding:15px; display:none; border-radius: 20px 20px 0 0; box-shadow: 0 -5px 15px rgba(0,0,0,0.3); }
            .btn { border:none; padding:10px; border-radius:5px; cursor:pointer; font-weight:bold; width:100%; }
        </style>
    </head>
    <body>
        <div id="login-screen">
            <h2 style="color:var(--gold)">🚢 M/T FELI 强攻号</h2>
            <input type="text" id="login-id" placeholder="输入编号 (如 001)" style="padding:12px; width:200px; border-radius:5px; border:none;">
            <button onclick="login()" style="margin-top:10px; width:224px; padding:10px; background:var(--gold); border:none; border-radius:5px; cursor:pointer;">登 录</button>
        </div>

        <div id="main-content" style="display:none;">
            <div class="card">
                <h3 id="u-name">欢迎</h3>
                <p>余额: <span id="u-balance" style="color:red; font-weight:bold;">0</span> FELI</p>
                <button onclick="location.reload()" style="width:80px; font-size:12px;">切换账号</button>
            </div>

            <div class="products-grid" id="products-grid"></div>
        </div>

        <div id="cart-panel" class="cart-panel">
            <h4 style="margin-top:0;">🛒 购物车</h4>
            <div id="cart-items" style="max-height:100px; overflow-y:auto; font-size:13px;"></div>
            <div style="margin:10px 0; font-weight:bold; border-top:1px solid #ccc; padding-top:5px;">总计: <span id="cart-total">0</span> FELI</div>
            <button onclick="checkout()" style="background:var(--red); color:white;" class="btn">生成账单并支付</button>
        </div>

        <script>
            let user = null;
            let cart = [];

            function login() {
                const id = document.getElementById('login-id').value;
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    if(data[id]) {
                        user = data[id];
                        document.getElementById('login-screen').style.display='none';
                        document.getElementById('main-content').style.display='block';
                        document.getElementById('u-name').innerText = `⚓ ${user.role}: ${user.name}`;
                        document.getElementById('u-balance').innerText = user.balance;
                        loadProducts();
                    } else { alert('编号识别失败！'); }
                });
            }

            function loadProducts() {
                fetch('/api/products').then(res => res.json()).then(data => {
                    let html = '';
                    data.forEach(item => {
                        html += `<div class="p-card">
                            <img src="${item.image}" onerror="this.src='https://via.placeholder.com/80'">
                            <div style="font-size:11px; height:28px; overflow:hidden;">${item.name_zh || item.name_en}</div>
                            <div style="color:var(--red); font-weight:bold; margin:5px 0;">${item.price} FELI</div>
                            <button onclick="addToCart('${item.name_zh || item.name_en}', ${item.price})" style="background:orange; color:white; border:none; padding:5px; border-radius:3px; cursor:pointer; width:100%;">加入购物车</button>
                        </div>`;
                    });
                    document.getElementById('products-grid').innerHTML = html;
                });
            }

            function addToCart(n, p) {
                cart.push({name:n, price:p});
                renderCart();
            }

            function renderCart() {
                const panel = document.getElementById('cart-panel');
                if(cart.length === 0) { panel.style.display='none'; return; }
                panel.style.display='block';
                let total = cart.reduce((sum, item) => sum + item.price, 0);
                document.getElementById('cart-items').innerHTML = cart.map((it, idx) => `<div>${it.name} - ${it.price} <span onclick="cart.splice(${idx},1);renderCart()" style="color:red;">[×]</span></div>`).join('');
                document.getElementById('cart-total').innerText = total.toFixed(2);
            }

            function checkout() {
                const total = parseFloat(document.getElementById('cart-total').innerText);
                if(user.balance < total) return alert('余额不足！');
                fetch('/api/checkout', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ sailor_id: user.id, items: cart, total_price: total })
                }).then(res => res.json()).then(data => {
                    alert(data.message);
                    if(data.success) {
                        user.balance = data.new_balance;
                        cart = [];
                        renderCart();
                        document.getElementById('u-balance').innerText = user.balance;
                    }
                });
            }
        </script>
    </body>
    </html>
    """

# --- 6. API 接口 ---

@app.get("/api/sailors")
def get_sailors():
    return sailors_db

@app.get("/api/products")
def get_products():
    return load_real_products()

@app.post("/api/checkout")
def checkout(req: PurchaseRequest):
    if req.sailor_id not in sailors_db:
        return {"success": False, "message": "账户异常"}
    
    sailor = sailors_db[req.sailor_id]
    if sailor["balance"] >= req.total_price:
        sailor["balance"] = round(sailor["balance"] - req.total_price, 2)
        
        # 记录账单（存入内存日志）
        order = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user": sailor["name"],
            "items": req.items,
            "total": req.total_price
        }
        orders_db.append(order)
        print(f"💰 账单生成: {order}") # 在 Vercel Logs 中可以查看
        
        # 尝试保存，失败也不影响当前运行
        safe_save()
        
        return {"success": True, "message": "支付成功，账单已存入系统", "new_balance": sailor["balance"]}
    return {"success": False, "message": "余额不足"}

@app.get("/api/admin/orders")
def view_orders():
    """王船长查看账单的后台接口"""
    return orders_db