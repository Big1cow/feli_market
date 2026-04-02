from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from datetime import datetime
import json
import os

app = FastAPI()

# --- 1. 文件存储路径 ---
# 在 Vercel 上，/tmp 是唯一可写目录，但重启会丢。
# 建议本地开发时用以下路径，部署后考虑接入数据库。
DATA_DIR = os.path.join(os.getcwd(), "data")
if not os.path.exists(DATA_DIR):
    os.makedirs(DATA_DIR)

SAILORS_FILE = os.path.join(os.getcwd(), "sailors.json")
ORDERS_FILE = os.path.join(os.getcwd(), "orders.json")

# --- 2. 数据模型 ---
class Sailor(BaseModel):
    id: str
    name: str
    role: str
    balance: float = 5000.0

class Order(BaseModel):
    order_id: str
    sailor_id: str
    items: list
    total_price: float
    timestamp: str

# --- 3. 初始化/读取数据 ---
def load_data(file_path, default):
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def save_data(file_path, data):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

# 初始加载
sailors_db = load_data(SAILORS_FILE, {
    "001": {"id": "001", "name": "CAPT", "balance": 8888.0, "role": "Master"}
})
orders_db = load_data(ORDERS_FILE, [])

# --- 4. 页面路由 ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>M/T FELI 船员系统</title>
        <style>
            :root { --navy: #001f3f; --gold: #ffd700; --white: #ffffff; }
            body { font-family: sans-serif; background: var(--navy); color: white; margin:0; padding:10px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 10px; margin-bottom: 15px; }
            .btn { cursor: pointer; border: none; padding: 10px; border-radius: 5px; font-weight: bold; }
            .btn-buy { background: #ff4d4f; color: white; }
            .btn-cart { background: #ffa940; color: white; margin-top:5px; }
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
            .p-card { background: white; color: #333; padding: 10px; border-radius: 8px; text-align:center; }
            .p-card img { width: 80px; height: 80px; object-fit: contain; }
            #login-screen { position: fixed; top:0; left:0; width:100%; height:100%; background: var(--navy); z-index:100; display: flex; align-items:center; justify-content:center; flex-direction:column; }
            .cart-panel { position: fixed; bottom: 0; left:0; width:100%; background: #eee; color:#333; padding:15px; display:none; border-radius: 20px 20px 0 0; }
        </style>
    </head>
    <body>
        <div id="login-screen">
            <h2>🚢 M/T FELI 身份验证</h2>
            <input type="text" id="login-id" placeholder="请输入船员编号 (如 001)" style="padding:10px; border-radius:5px; border:none; width:250px;">
            <button class="btn" onclick="login()" style="margin-top:10px; width:250px; background:var(--gold);">登录</button>
        </div>

        <div class="container">
            <div class="card" id="user-info">
                <h3 id="user-display">欢迎登录...</h3>
                <p>账户余额: <span id="user-balance" style="color:red; font-weight:bold;">0</span> FELI</p>
                <button onclick="logout()" style="background:#999; color:white; border:none; padding:5px; border-radius:3px;">切换账号</button>
            </div>

            <div class="products-grid" id="products-grid"></div>
        </div>

        <div id="cart-panel" class="cart-panel">
            <h4>🛒 待结算清单</h4>
            <div id="cart-items"></div>
            <div style="margin-top:10px; font-weight:bold;">总计: <span id="cart-total">0</span> FELI</div>
            <button class="btn btn-buy" onclick="checkout()" style="width:100%; margin-top:10px;">生成账单并支付</button>
        </div>

        <script>
            let currentUser = null;
            let cart = [];

            function login() {
                const id = document.getElementById('login-id').value;
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    if (data[id]) {
                        currentUser = data[id];
                        document.getElementById('login-screen').style.display = 'none';
                        updateUI();
                    } else { alert('编号不存在！'); }
                });
            }

            function logout() { location.reload(); }

            function updateUI() {
                document.getElementById('user-display').innerText = `⚓ ${currentUser.role}: ${currentUser.name}`;
                document.getElementById('user-balance').innerText = currentUser.balance;
                loadProducts();
            }

            function loadProducts() {
                fetch('/api/products').then(res => res.json()).then(data => {
                    let html = '';
                    data.forEach(item => {
                        html += `
                        <div class="p-card">
                            <img src="${item.image}">
                            <div style="font-size:11px; height:30px; overflow:hidden;">${item.name_zh || item.name_en}</div>
                            <div style="color:orange; font-weight:bold;">${item.price} FELI</div>
                            <button class="btn btn-cart" onclick="addToCart('${item.name_zh}', ${item.price})">加入购物车</button>
                        </div>`;
                    });
                    document.getElementById('products-grid').innerHTML = html;
                });
            }

            function addToCart(name, price) {
                cart.push({name, price});
                renderCart();
            }

            function renderCart() {
                const panel = document.getElementById('cart-panel');
                if(cart.length === 0) { panel.style.display = 'none'; return; }
                panel.style.display = 'block';
                let total = 0;
                let html = cart.map((item, index) => {
                    total += item.price;
                    return `<div>${item.name} - ${item.price} <small onclick="cart.splice(${index},1);renderCart()" style="color:red; cursor:pointer;">[删]</small></div>`;
                }).join('');
                document.getElementById('cart-items').innerHTML = html;
                document.getElementById('cart-total').innerText = total.toFixed(2);
            }

            function checkout() {
                const total = parseFloat(document.getElementById('cart-total').innerText);
                if(currentUser.balance < total) return alert('余额不足！');

                fetch('/api/checkout', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        sailor_id: currentUser.id,
                        items: cart,
                        total_price: total
                    })
                }).then(res => res.json()).then(data => {
                    alert(data.message);
                    if(data.success) {
                        currentUser.balance = data.new_balance;
                        cart = [];
                        renderCart();
                        updateUI();
                    }
                });
            }
        </script>
    </body>
    </html>
    """

# --- 5. 核心 API 接口 ---

@app.get("/api/sailors")
def get_sailors():
    return sailors_db

@app.post("/api/checkout")
def checkout(data: dict):
    s_id = data['sailor_id']
    if s_id not in sailors_db: return {"success": False, "message": "身份失效"}
    
    sailor = sailors_db[s_id]
    total = data['total_price']
    
    if sailor['balance'] >= total:
        # 1. 扣费
        sailor['balance'] = round(sailor['balance'] - total, 2)
        # 2. 生成账单
        order = {
            "order_id": datetime.now().strftime("%Y%m%d%H%M%S"),
            "sailor_id": s_id,
            "name": sailor['name'],
            "items": data['items'],
            "total_price": total,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        orders_db.append(order)
        # 3. 持久化 (保存到文件)
        save_data(SAILORS_FILE, sailors_db)
        save_data(ORDERS_FILE, orders_db)
        
        return {"success": True, "message": "账单已生成并支付成功", "new_balance": sailor['balance']}
    return {"success": False, "message": "余额不足"}

@app.get("/api/admin/orders")
def view_orders():
    # 王船长，这是你的秘密通道：访问 /api/admin/orders 查看谁下了单
    return orders_db

@app.get("/api/products")
def get_products():
    # 这里引用你爬虫生成的 products.json
    if os.path.exists("products.json"):
        with open("products.json", "r", encoding="utf-8") as f:
            return json.load(f)
    return []