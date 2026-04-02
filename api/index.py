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

# --- 2. 内存数据库 ---
sailors_db = {
    "001": {"id": "001", "name": "CAPT", "balance": 8888.0, "role": "Master"},
    "002": {"id": "002", "name": "FAN JINZHAO", "balance": 5000.0, "role": "C/O"},
    "003": {"id": "002", "name": "LIU ZHIWEI", "balance": 5000.0, "role": "2/O"},
}
orders_db = [] # 存储所有账单

# --- 3. 存储保护 ---
def safe_save():
    try:
        with open("sailors_local.json", "w", encoding="utf-8") as f:
            json.dump(sailors_db, f, indent=4, ensure_ascii=False)
    except: pass

# --- 4. 货单读取 ---
def load_real_products():
    path = os.path.join(os.getcwd(), "products.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except: pass
    return []

# --- 5. 主页面路由 (包含“我的订单”功能) ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>M/T FELI </title>
        <style>
            :root { --navy: #001f3f; --gold: #ffd700; --red: #ff4d4f; --blue: #007bff; }
            body { font-family: sans-serif; background: var(--navy); color: white; margin:0; padding:10px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 12px; margin-bottom: 15px; }
            #login-screen { position: fixed; top:0; left:0; width:100%; height:100%; background: var(--navy); z-index:100; display:flex; align-items:center; justify-content:center; flex-direction:column; }
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; }
            .p-card { background: white; color: #333; padding: 10px; border-radius: 8px; text-align:center; }
            .p-card img { width: 80px; height: 80px; object-fit: contain; }
            .cart-panel { position: fixed; bottom: 0; left:0; width:100%; background: #f1f1f1; color:#333; padding:15px; display:none; border-radius: 20px 20px 0 0; }
            .btn { border:none; padding:10px; border-radius:5px; cursor:pointer; font-weight:bold; }
            /* 弹出层样式 */
            .modal { display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.8); z-index:200; overflow-y:auto; }
            .modal-content { background:white; color:#333; margin:20px; padding:20px; border-radius:10px; }
        </style>
    </head>
    <body>
        <div id="login-screen">
            <h2 style="color:var(--gold)">🚢 M/T FELI 超市</h2>
            <input type="text" id="login-id" placeholder="输入编号 (如 001)" style="padding:12px; width:200px; border-radius:5px; border:none;">
            <button onclick="login()" style="margin-top:10px; width:224px; padding:10px; background:var(--gold); border:none; border-radius:5px; cursor:pointer;">登 录</button>
        </div>

        <div id="main-content" style="display:none;">
            <div class="card">
                <h3 id="u-name">欢迎</h3>
                <p>余额: <span id="u-balance" style="color:var(--red); font-weight:bold;">0</span> FELI</p>
                <button onclick="showMyOrders()" style="background:var(--blue); color:white; border:none; padding:8px 15px; border-radius:5px; cursor:pointer;">📜 我的订单历史</button>
                <button onclick="location.reload()" style="background:#999; color:white; border:none; padding:8px 15px; border-radius:5px; cursor:pointer; margin-left:10px;">注销</button>
            </div>
            <div class="products-grid" id="products-grid"></div>
        </div>

        <div id="cart-panel" class="cart-panel">
            <h4 style="margin:0 0 10px 0;">🛒 待结账单</h4>
            <div id="cart-items" style="font-size:13px; margin-bottom:10px;"></div>
            <div style="font-weight:bold; border-top:1px solid #ccc; padding-top:5px;">总计: <span id="cart-total">0</span> FELI</div>
            <button onclick="checkout()" style="background:var(--red); color:white; width:100%; margin-top:10px;" class="btn">立即支付</button>
        </div>

        <div id="order-modal" class="modal">
            <div class="modal-content">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <h3>我的购买记录</h3>
                    <button onclick="closeModal()" style="font-size:20px; border:none; background:none; cursor:pointer;">&times;</button>
                </div>
                <hr>
                <div id="my-orders-list">正在加载数据...</div>
            </div>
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
    if (cart.length === 0) {
        panel.style.display = 'none';
        return;
    }
    panel.style.display = 'block';

    // 1. 获取商品图库（由于购物车里只有名字，我们需要从 products 列表匹配图）
    fetch('/api/products').then(res => res.json()).then(products => {
        const imgMap = {};
        products.forEach(p => {
            imgMap[p.name_zh] = p.image;
            imgMap[p.name_en] = p.image;
        });

        let total = 0;
        let html = '<div style="max-height: 200px; overflow-y: auto;">';
        
        cart.forEach((item, index) => {
            total += item.price;
            const itemImg = imgMap[item.name] || 'https://via.placeholder.com/40';
            
            html += `
            <div style="display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #ddd;">
                <div style="display: flex; align-items: center; flex: 1;">
                    <span style="font-size: 12px; color: #888; width: 20px;">${index + 1}.</span>
                    <img src="${itemImg}" style="width: 30px; height: 30px; object-fit: contain; margin-right: 10px; border-radius: 4px; background: #fff;">
                    <div style="font-size: 13px; color: #333; line-height: 1.2;">${item.name}</div>
                </div>
                <div style="display: flex; align-items: center;">
                    <span style="font-weight: bold; color: #333; margin-right: 10px;">${item.price.toFixed(2)}</span>
                    <span onclick="cart.splice(${index},1); renderCart()" style="color: #ff4d4f; cursor: pointer; font-weight: bold; padding: 5px;">✕</span>
                </div>
            </div>`;
        });
        
        html += '</div>';

        document.getElementById('cart-items').innerHTML = html;
        document.getElementById('cart-total').innerText = total.toFixed(2);
    });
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

            // --- 新增：查看个人订单逻辑 ---
          function showMyOrders() {
    document.getElementById('order-modal').style.display = 'block';
    
    // 1. 先抓取所有商品数据，建立一个“图片查找表”
    fetch('/api/products').then(res => res.json()).then(products => {
        const imgMap = {};
        products.forEach(p => {
            // 用中文名或英文名作为 Key 存储图片
            imgMap[p.name_zh] = p.image;
            imgMap[p.name_en] = p.image;
        });

        // 2. 抓取订单数据
        fetch('/api/admin/orders').then(res => res.json()).then(allOrders => {
            const myOrders = allOrders.filter(o => o.user_id === user.id).reverse();
            if(myOrders.length === 0) {
                document.getElementById('my-orders-list').innerHTML = "<p style='text-align:center;color:#999;'>暂无购买记录。</p>";
                return;
            }

            let html = '';
            myOrders.forEach((o, idx) => {
                // 订单头部
                html += `
                <div style="margin-bottom:25px; border:2px solid #1a2a6c; border-radius:10px; overflow:hidden;">
                    <div style="background:#1a2a6c; color:white; padding:8px 12px; display:flex; justify-content:space-between;">
                        <span>单号: ${o.time.replace(/[- :]/g,'')}</span>
                        <span>${o.time}</span>
                    </div>
                    <div style="padding:10px; background:#fff;">
                        <table style="width:100%; border-collapse:collapse; color:#333;">
                            <tr style="border-bottom:1px solid #eee; font-size:12px; color:#666;">
                                <th style="text-align:left; padding:5px;"># 品项名称</th>
                                <th style="text-align:right; padding:5px;">金额</th>
                            </tr>`;

                // 订单明细：竖着排 + 带图
                o.items.forEach((item, i) => {
                    const itemImg = imgMap[item.name] || 'https://via.placeholder.com/40';
                    html += `
                    <tr style="border-bottom:1px dashed #eee;">
                        <td style="padding:8px 5px; display:flex; align-items:center;">
                            <span style="margin-right:8px; color:#999; font-size:12px;">${i+1}.</span>
                            <img src="${itemImg}" style="width:35px; height:35px; object-fit:contain; margin-right:10px; border:1px solid #eee; border-radius:4px;">
                            <div style="font-size:13px; line-height:1.2;">${item.name}</div>
                        </td>
                        <td style="text-align:right; padding:8px 5px; font-weight:bold; color:#555;">${item.price.toFixed(2)}</td>
                    </tr>`;
                });

                // 订单总计
                html += `
                        </table>
                        <div style="text-align:right; padding:10px 5px; background:#f9f9f9; border-top:1px solid #eee;">
                            <span style="font-size:14px;">总计: </span>
                            <span style="font-size:18px; color:var(--red); font-weight:bold;">${o.total.toFixed(2)} FELI</span>
                        </div>
                    </div>
                </div>`;
            });
            document.getElementById('my-orders-list').innerHTML = html;
        });
    });
}

            function closeModal() { document.getElementById('order-modal').style.display='none'; }
        </script>
    </body>
    </html>
    """

# --- 6. 后端 API ---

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
        
        order = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": req.sailor_id, # 增加 ID 识别，方便过滤
            "user": sailor["name"],
            "items": req.items,
            "total": req.total_price
        }
        orders_db.append(order)
        safe_save()
        
        return {"success": True, "message": "支付成功！", "new_balance": sailor["balance"]}
    return {"success": False, "message": "余额不足"}

@app.get("/api/admin/orders")
def view_orders():
    return orders_db

# 可视化管理后台 (王船长专用)
@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    # 这里引用之前发给你的可视化代码即可
    return "请https://feli-market.vercel.app//api/admin/orders"