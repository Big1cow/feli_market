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
    balance: float = 88888.0

class PurchaseRequest(BaseModel):
    sailor_id: str
    items: list
    total_price: float

# --- 2. 内存数据库 (保留您原本的所有船员名单) ---
sailors_db = {
    "001": {"id": "001", "name": "CAPT XI JUNQI", "balance": 88888.0, "role": "Master"},
    "002": {"id": "002", "name": "樊金招", "balance": 88888.0, "role": "C/O"},
    "003": {"id": "003", "name": "刘志伟", "balance": 88888.0, "role": "2/O"},
    "004": {"id": "004", "name": "张来东", "balance": 88888.0, "role": "C/E"},
    "005": {"id": "005", "name": "李协峰", "balance": 88888.0, "role": "2/E"},
    "006": {"id": "006", "name": "张龙", "balance": 88888.0, "role": "3/E"},
    "007": {"id": "007", "name": "张理博", "balance": 88888.0, "role": "3/O"},
    "008": {"id": "008", "name": "王伟", "balance": 88888.0, "role": "ETO"},
}
orders_db = [] 

# --- 3. 货单读取逻辑 (保留您原本的路径判断) ---
def load_real_products():
    potential_paths = [
        os.path.join(os.getcwd(), "products.json"),
        os.path.join(os.path.dirname(__file__), "..", "products.json")
    ]
    for path in potential_paths:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except: continue
    return []

# --- 4. 船员前端主页面 ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>M/T FELI 强攻号超市</title>
        <style>
            :root { --navy: #001f3f; --gold: #ffd700; --red: #ff4d4f; --blue: #007bff; --light-bg: #f4f7f6; }
            body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--navy); color: white; margin:0; padding:10px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 12px; margin-bottom: 15px; box-shadow: 0 4px 6px rgba(0,0,0,0.2); }
            
            /* 登录界面 */
            #login-screen { position: fixed; top:0; left:0; width:100%; height:100%; background: var(--navy); z-index:2000; display:flex; align-items:center; justify-content:center; flex-direction:column; }
            .login-box { text-align:center; padding:20px; }
            input[type="text"], input[type="number"] { padding:12px; border-radius:8px; border:1px solid #ddd; width:100%; box-sizing:border-box; margin-bottom:10px; }
            
            /* 分类栏 */
            .nav-bar { display: flex; gap: 10px; overflow-x: auto; padding: 10px 0; margin-bottom: 10px; scrollbar-width: none; }
            .nav-bar::-webkit-scrollbar { display: none; }
            .btn-nav { background: rgba(255,255,255,0.1); color: white; border: 1px solid var(--gold); padding: 8px 16px; border-radius: 20px; cursor: pointer; white-space: nowrap; font-size: 14px; transition: 0.3s; }
            .btn-nav.active { background: var(--gold); color: var(--navy); font-weight: bold; }

            /* 商品卡片 */
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; padding-bottom: 180px; }
            .p-card { background: white; color: #333; padding: 12px; border-radius: 10px; text-align:center; display: flex; flex-direction: column; justify-content: space-between; }
            .p-card img { width: 100%; height: 100px; object-fit: contain; margin-bottom: 8px; }
            .p-name { font-size: 12px; height: 32px; overflow: hidden; line-height: 1.3; margin-bottom: 8px; font-weight: 500; }
            .p-price { color: var(--red); font-weight: bold; font-size: 16px; margin-bottom: 8px; }
            
            /* 购物车面板 */
            .cart-panel { position: fixed; bottom: 0; left:0; width:100%; background: #fff; color:#333; padding:15px; display:none; border-radius: 20px 20px 0 0; z-index: 1000; box-shadow: 0 -5px 20px rgba(0,0,0,0.4); box-sizing: border-box; }
            .cart-item-row { display: flex; align-items: center; padding: 8px 0; border-bottom: 1px solid #eee; }
            
            /* 弹窗 */
            .modal { display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.85); z-index:3000; overflow-y:auto; }
            .modal-content { background:white; color:#333; margin:20px 10px; padding:20px; border-radius:15px; min-height: 60vh; }
            
            .btn-action { background: var(--blue); color:white; border:none; padding:10px 15px; border-radius:8px; cursor:pointer; font-weight:bold; }
        </style>
    </head>
    <body>
        <div id="login-screen">
            <div class="login-box">
                <h1 style="color:var(--gold); margin-bottom:5px;">M/T FELI</h1>
                <p style="margin-bottom:20px;">强攻号内部供应系统</p>
                <input type="text" id="login-id" placeholder="请输入船员编号 (e.g. 001)">
                <button onclick="login()" style="width:100%; padding:12px; background:var(--gold); border:none; border-radius:8px; color:var(--navy); font-weight:bold; cursor:pointer;">登 录 / LOGIN</button>
            </div>
        </div>

        <div id="main-content" style="display:none;">
            <div class="card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div>
                        <h3 id="u-name" style="margin:0; color:var(--navy);">--</h3>
                        <p style="margin:5px 0; font-size:14px;">余额/Balance: <span id="u-balance" style="color:var(--red); font-weight:bold; font-size:18px;">0</span> FELI</p>
                    </div>
                    <button onclick="showMyOrders()" class="btn-action" style="background:var(--navy);">📜 购买历史</button>
                </div>
                <div style="margin-top:12px; display:flex; gap:8px;">
                    <button onclick="changeLang('zh')" class="btn-nav" style="flex:1; border-color:#ccc; color:#333;">中文</button>
                    <button onclick="changeLang('en')" class="btn-nav" style="flex:1; border-color:#ccc; color:#333;">English</button>
                    <button onclick="location.reload()" class="btn-nav" style="flex:1; border-color:var(--red); color:var(--red);">注销</button>
                </div>
            </div>

            <div id="category-bar" class="nav-bar"></div>

            <div class="products-grid" id="products-grid"></div>
        </div>

        <div id="cart-panel" class="cart-panel">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                <h4 style="margin:0;">🛒 待结账单 / Cart</h4>
                <span onclick="closeCart()" style="color:#999; cursor:pointer;">收起 ▽</span>
            </div>
            <div id="cart-items-list" style="max-height:200px; overflow-y:auto;"></div>
            <div style="margin-top:15px; border-top:2px solid #eee; padding-top:10px; display:flex; justify-content:space-between; align-items:center;">
                <span style="font-weight:bold; font-size:16px;">总计/Total:</span>
                <span style="color:var(--red); font-weight:bold; font-size:20px;"><span id="cart-total-val">0</span> FELI</span>
            </div>
            <button onclick="checkout()" style="width:100%; margin-top:15px; padding:15px; background:var(--red); color:white; border:none; border-radius:10px; font-weight:bold; font-size:16px;">立即支付 / CONFIRM PAY</button>
        </div>

        <div id="order-modal" class="modal">
            <div class="modal-content">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px;">
                    <h3 id="modal-title" style="margin:0;">我的订单历史</h3>
                    <button onclick="closeModal()" style="font-size:28px; border:none; background:none; cursor:pointer; color:#999;">&times;</button>
                </div>
                <div id="history-container">加载中...</div>
            </div>
        </div>

        <script>
            let user = null; let cart = []; let allProducts = []; 
            let currentLang = 'zh'; let currentCat = '全部'; let imgMap = {};

            function login() {
                const id = document.getElementById('login-id').value;
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    if(data[id]) {
                        user = data[id];
                        document.getElementById('login-screen').style.display='none';
                        document.getElementById('main-content').style.display='block';
                        updateUI(); loadProducts();
                    } else { alert('编号错误！/ ID Incorrect'); }
                });
            }

            function updateUI() {
                document.getElementById('u-name').innerText = `⚓ ${user.role}: ${user.name}`;
                document.getElementById('u-balance').innerText = user.balance.toFixed(2);
            }

            function loadProducts() {
                fetch('/api/products').then(res => res.json()).then(data => {
                    allProducts = data;
                    allProducts.forEach(p => { imgMap[p.name_zh] = p.image; imgMap[p.name_en] = p.image; });
                    renderCategories(); renderProducts();
                });
            }

            function changeLang(l) { currentLang = l; currentCat = (l === 'zh' ? '全部' : 'All'); renderCategories(); renderProducts(); }

            function renderCategories() {
                const base = currentLang === 'zh' ? '全部' : 'All';
                const categories = [base, ...new Set(allProducts.map(p => p.category).filter(Boolean))];
                document.getElementById('category-bar').innerHTML = categories.map(cat => 
                    `<button onclick="filterCat('${cat}')" class="btn-nav ${cat === currentCat ? 'active' : ''}">${cat}</button>`
                ).join('');
            }

            function filterCat(c) { currentCat = c; renderCategories(); renderProducts(); }

            function renderProducts() {
                const grid = document.getElementById('products-grid');
                const base = currentLang === 'zh' ? '全部' : 'All';
                let filtered = (currentCat === base) ? allProducts : allProducts.filter(p => p.category === currentCat);
                
                grid.innerHTML = filtered.map(p => {
                    const name = currentLang === 'zh' ? (p.name_zh || p.name_en) : p.name_en;
                    return `
                    <div class="p-card">
                        <img src="${p.image}" onerror="this.src='https://via.placeholder.com/100?text=No+Img'">
                        <div class="p-name">${name}</div>
                        <div class="p-price">${p.price.toFixed(2)}</div>
                        <button onclick="addToCart('${name}', ${p.price})" style="background:var(--gold); border:none; padding:8px; border-radius:5px; font-weight:bold; cursor:pointer;">+ 🛒 购买</button>
                    </div>`;
                }).join('');
            }

            function addToCart(name, price) {
                cart.push({name, price});
                renderCart();
            }

            function renderCart() {
                const panel = document.getElementById('cart-panel');
                if(cart.length === 0) { panel.style.display='none'; return; }
                panel.style.display='block';
                
                let total = 0;
                document.getElementById('cart-items-list').innerHTML = cart.map((it, idx) => {
                    total += it.price;
                    const img = imgMap[it.name] || '';
                    return `
                    <div class="cart-item-row">
                        <span style="width:20px; font-size:12px; color:#999;">${idx+1}</span>
                        <img src="${img}" style="width:35px; height:35px; object-fit:contain; margin:0 10px;">
                        <span style="flex:1; font-size:13px;">${it.name}</span>
                        <span style="font-weight:bold; margin:0 10px;">${it.price.toFixed(2)}</span>
                        <span onclick="cart.splice(${idx},1);renderCart();" style="color:red; cursor:pointer; font-weight:bold;">✕</span>
                    </div>`;
                }).join('');
                document.getElementById('cart-total-val').innerText = total.toFixed(2);
            }

            function checkout() {
                const total = parseFloat(document.getElementById('cart-total-val').innerText);
                if(user.balance < total) return alert('余额不足！/ Insufficient Balance');
                
                fetch('/api/checkout', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ sailor_id: user.id, items: cart, total_price: total })
                }).then(res => res.json()).then(data => {
                    if(data.success) {
                        alert('支付成功！'); user.balance = data.new_balance; cart = []; renderCart(); updateUI();
                    } else { alert(data.message); }
                });
            }

            function showMyOrders() {
                document.getElementById('order-modal').style.display = 'block';
                document.getElementById('modal-title').innerText = currentLang === 'zh' ? '我的订单历史' : 'My Purchase History';
                
                fetch('/api/admin/orders').then(res => res.json()).then(all => {
                    const mine = all.filter(o => o.user_id === user.id).reverse();
                    if(mine.length === 0) {
                        document.getElementById('history-container').innerHTML = "<p style='text-align:center; color:#999; margin-top:40px;'>暂无记录</p>";
                        return;
                    }
                    document.getElementById('history-container').innerHTML = mine.map(o => `
                        <div style="border:1px solid #eee; border-radius:10px; margin-bottom:15px; overflow:hidden;">
                            <div style="background:#f8f9fa; padding:8px 12px; font-size:12px; display:flex; justify-content:space-between; border-bottom:1px solid #eee;">
                                <span>${o.time}</span>
                                <span style="color:var(--red); font-weight:bold;">总额: ${o.total.toFixed(2)} FELI</span>
                            </div>
                            <div style="padding:10px;">
                                ${o.items.map((it, i) => `
                                    <div style="display:flex; align-items:center; margin-bottom:8px; font-size:12px;">
                                        <span style="color:#999; width:20px;">${i+1}</span>
                                        <img src="${imgMap[it.name] || ''}" style="width:30px; height:30px; object-fit:contain; margin-right:10px;">
                                        <span style="flex:1;">${it.name}</span>
                                        <span style="color:#666;">${it.price.toFixed(2)}</span>
                                    </div>
                                `).join('')}
                            </div>
                        </div>
                    `).join('');
                });
            }
            function closeCart() { document.getElementById('cart-panel').style.display = 'none'; }
            function closeModal() { document.getElementById('order-modal').style.display = 'none'; }
        </script>
    </body>
    </html>
    """

# --- 5. 管理后台页面 (集成人员管理 + 订单流水) ---
@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>M/T FELI Admin</title>
        <style>
            body { font-family: sans-serif; background: #f0f2f5; padding: 20px; }
            .card { background: white; padding: 20px; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); margin-bottom: 20px; }
            .grid { display: grid; grid-template-columns: 1fr 2fr; gap: 20px; }
            input, select { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ddd; border-radius: 6px; box-sizing: border-box; }
            .btn { background: #1a2a6c; color: white; border: none; padding: 12px; border-radius: 6px; cursor: pointer; width: 100%; font-weight: bold; }
            table { width: 100%; border-collapse: collapse; background:white; }
            th, td { text-align: left; padding: 12px; border-bottom: 1px solid #eee; }
            th { background: #1a2a6c; color: white; }
            .badge { background: #eee; padding: 3px 8px; border-radius: 4px; font-size: 12px; }
        </style>
    </head>
    <body>
        <h1>🚢 M/T FELI 强攻号 - 后端管理指挥部</h1>
        
        <div class="grid">
            <div class="card">
                <h3>➕ 登记新船员</h3>
                <input type="text" id="new-id" placeholder="编号 (如 009)">
                <input type="text" id="new-name" placeholder="英文姓名 (如 ZHANG SAN)">
                <select id="new-role">
                    <option value="Officer">Officer</option>
                    <option value="Engineer">Engineer</option>
                    <option value="Rating">Rating</option>
                </select>
                <input type="number" id="new-balance" value="88888">
                <button class="btn" onclick="addSailor()">确认入职 / Register</button>
            </div>

            <div class="card">
                <h3>👥 实时船员名单</h3>
                <table>
                    <thead><tr><th>ID</th><th>姓名</th><th>职务</th><th>余额</th></tr></thead>
                    <tbody id="sailor-list"></tbody>
                </table>
            </div>
        </div>

        <div class="card">
            <h3>📜 全船交易流水 (Global Sales Log)</h3>
            <div id="global-logs" style="max-height:400px; overflow-y:auto;"></div>
        </div>

        <script>
            function refreshAll() {
                // 加载名单
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    let html = '';
                    for (let id in data) {
                        const s = data[id];
                        html += `<tr><td>${s.id}</td><td><b>${s.name}</b></td><td><span class="badge">${s.role}</span></td><td style="color:red; font-weight:bold;">${s.balance.toFixed(2)}</td></tr>`;
                    }
                    document.getElementById('sailor-list').innerHTML = html;
                });
                // 加载流水
                fetch('/api/admin/orders').then(res => res.json()).then(data => {
                    document.getElementById('global-logs').innerHTML = data.reverse().map(o => `
                        <div style="padding:10px; border-bottom:1px solid #eee; font-size:13px;">
                            <span style="color:#999;">${o.time}</span> | 
                            <strong>${o.user}</strong> 消费了 
                            <span style="color:var(--red); font-weight:bold;">${o.total.toFixed(2)} FELI</span>
                            <div style="color:#666; font-size:11px; margin-top:4px;">品项: ${o.items.map(i=>i.name).join(', ')}</div>
                        </div>
                    `).join('') || "暂无交易记录";
                });
            }

            function addSailor() {
                const sailor = {
                    id: document.getElementById('new-id').value,
                    name: document.getElementById('new-name').value,
                    role: document.getElementById('new-role').value,
                    balance: parseFloat(document.getElementById('new-balance').value)
                };
                if(!sailor.id || !sailor.name) return alert("请填写完整！");
                
                fetch('/api/add_sailor', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(sailor)
                }).then(res => res.json()).then(data => {
                    alert(data.message);
                    refreshAll();
                    document.getElementById('new-id').value = '';
                    document.getElementById('new-name').value = '';
                });
            }

            refreshAll();
            setInterval(refreshAll, 10000); // 每10秒自动刷新一次
        </script>
    </body>
    </html>
    """

# --- 6. API 接口逻辑 ---

@app.get("/api/sailors")
def get_sailors():
    return sailors_db

@app.get("/api/products")
def get_products_api():
    return load_real_products()

@app.post("/api/add_sailor")
def add_sailor_api(sailor: Sailor):
    if sailor.id in sailors_db:
        return {"success": False, "message": f"ID {sailor.id} 已存在！"}
    sailors_db[sailor.id] = sailor.dict()
    return {"success": True, "message": f"成功登记船员: {sailor.name}"}

@app.post("/api/checkout")
def checkout_api(req: PurchaseRequest):
    if req.sailor_id not in sailors_db:
        return {"success": False, "message": "账户识别失败"}
    
    sailor = sailors_db[req.sailor_id]
    if sailor["balance"] >= req.total_price:
        sailor["balance"] = round(sailor["balance"] - req.total_price, 2)
        
        order = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": req.sailor_id,
            "user": sailor["name"],
            "items": req.items,
            "total": req.total_price
        }
        orders_db.append(order)
        return {"success": True, "message": "支付成功", "new_balance": sailor["balance"]}
    return {"success": False, "message": "余额不足"}

@app.get("/api/admin/orders")
def view_orders():
    return orders_db