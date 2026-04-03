from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from datetime import datetime
import json
import os

app = FastAPI()

# --- 1. 数据模型定义 ---
class Sailor(BaseModel):
    id: str
    name: str
    role: str
    balance: float = 88888.0

class PurchaseRequest(BaseModel):
    sailor_id: str
    items: list
    total_price: float

# --- 2. 核心数据库 (内存存储) ---
# 包含您原本的所有兄弟名单，确保部署后立即可用
sailors_db = {
    "001": {"id": "001", "name": "CAPT", "balance": 88888.0, "role": "Master"},
 
}
orders_db = [] 

# 船上标准职级列表
ROLES = [
    "Master", "C/O", "2/O", "3/O", "C/E", "2/E", "3/E", "4/E", "E/E", 
    "BSN", "PM", "AB", "OS", "D/C", "FTR", "OLR", "WPR", "E/C", 
    "C/CK", "MM", "PRODUCTION"
]

def load_products_from_json():
    # 尝试多个路径读取，确保 Vercel 环境兼容
    paths = [
        os.path.join(os.getcwd(), "products.json"),
        os.path.join(os.path.dirname(__file__), "..", "products.json")
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f)
            except: continue
    return []

# --- 3. 船员移动端前端 (HTML/CSS/JS) ---
@app.get("/", response_class=HTMLResponse)
def crew_interface():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
        <title>M/T FELI 超市</title>
        <style>
            :root { --navy: #001f3f; --gold: #ffd700; --red: #ff4d4f; --blue: #007bff; --gray: #f4f4f4; }
            body { font-family: -apple-system, sans-serif; background: var(--navy); color: white; margin:0; padding:10px; padding-bottom: 100px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 12px; margin-bottom: 15px; box-shadow: 0 4px 10px rgba(0,0,0,0.3); }
            
            /* 登录框 */
            #login-screen { position: fixed; top:0; left:0; width:100%; height:100%; background: var(--navy); z-index:9999; display:flex; align-items:center; justify-content:center; flex-direction:column; }
            .login-input { padding:15px; width:260px; border-radius:8px; border:none; text-align:center; font-size:18px; margin-bottom:15px; }
            
            /* 导航与分类 */
            .nav-bar { display: flex; gap: 10px; overflow-x: auto; padding: 5px 0; margin-bottom: 15px; -webkit-overflow-scrolling: touch; }
            .nav-bar::-webkit-scrollbar { display: none; }
            .btn-nav { background: rgba(255,255,255,0.1); color: white; border: 1px solid var(--gold); padding: 8px 18px; border-radius: 25px; cursor: pointer; white-space: nowrap; font-size: 14px; }
            .btn-nav.active { background: var(--gold); color: var(--navy); font-weight: bold; }

            /* 商品展示 */
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(145px, 1fr)); gap: 12px; }
            .p-card { background: white; color: #333; padding: 12px; border-radius: 10px; text-align:center; display: flex; flex-direction: column; }
            .p-card img { width: 100%; height: 100px; object-fit: contain; margin-bottom: 8px; }
            .p-name { font-size: 12px; height: 32px; overflow: hidden; line-height: 1.3; font-weight: 500; }
            .p-price { color: var(--red); font-weight: bold; font-size: 16px; margin: 8px 0; }
            .btn-buy { background: var(--gold); border: none; padding: 8px; border-radius: 5px; font-weight: bold; cursor: pointer; }

            /* 购物车浮层 */
            .cart-panel { position: fixed; bottom: 0; left:0; width:100%; background: white; color:#333; padding:20px; border-radius: 20px 20px 0 0; z-index: 1000; box-shadow: 0 -5px 20px rgba(0,0,0,0.5); box-sizing: border-box; display:none; }
            .cart-scroll { max-height: 250px; overflow-y: auto; }
            .cart-item { display: flex; align-items: center; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee; }
            
            /* 弹窗样式 */
            .modal { display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.9); z-index:10000; }
            .modal-content { background:white; color:#333; margin:20px 10px; padding:20px; border-radius:15px; max-height:85vh; overflow-y:auto; }
        </style>
    </head>
    <body>
        <div id="login-screen">
            <h1 style="color:var(--gold); margin-bottom:5px;">🚢 M/T FELI</h1>
            <p style="color:#aaa; margin-bottom:30px;">Vessel Internal Provision System</p>
            <input type="text" id="login-id" class="login-input" placeholder="Enter Crew ID (001)">
            <button onclick="handleLogin()" style="width:260px; padding:15px; background:var(--gold); border:none; border-radius:8px; font-weight:bold; font-size:16px;">LOG IN / 登录</button>
        </div>

        <div id="app-shell" style="display:none;">
            <div class="card">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div>
                        <h2 id="display-name" style="margin:0; color:var(--navy);">--</h2>
                        <p style="margin:5px 0; font-size:14px;">Balance: <span id="display-balance" style="color:var(--red); font-weight:bold; font-size:20px;">0.00</span> FELI</p>
                    </div>
                    <button onclick="openHistory()" style="background:var(--navy); color:white; border:none; padding:10px 15px; border-radius:8px; font-size:13px;">📜 History</button>
                </div>
                <div style="margin-top:15px; display:flex; gap:10px;">
                    <button onclick="setLang('zh')" class="btn-nav" style="flex:1; border-color:#ccc; color:#333;">中文</button>
                    <button onclick="setLang('en')" class="btn-nav" style="flex:1; border-color:#ccc; color:#333;">English</button>
                    <button onclick="location.reload()" class="btn-nav" style="flex:1; border-color:var(--red); color:var(--red);">Logout</button>
                </div>
            </div>

            <div id="category-list" class="nav-bar"></div>
            <div id="products-container" class="products-grid"></div>
        </div>

        <div id="cart-panel" class="cart-panel">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:15px;">
                <h3 style="margin:0;">🛒 Cart / 结算单</h3>
                <span onclick="toggleCart(false)" style="color:#999; font-size:20px;">✕</span>
            </div>
            <div id="cart-items" class="cart-scroll"></div>
            <div style="margin-top:15px; border-top:2px solid #eee; padding-top:15px; display:flex; justify-content:space-between; font-weight:bold; font-size:18px;">
                <span>Total:</span>
                <span style="color:var(--red);"><span id="cart-total-price">0.00</span> FELI</span>
            </div>
            <button onclick="processCheckout()" style="width:100%; margin-top:20px; padding:18px; background:var(--red); color:white; border:none; border-radius:12px; font-weight:bold; font-size:18px;">PAY NOW / 确认支付</button>
        </div>

        <div id="history-modal" class="modal">
            <div class="modal-content">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:20px;">
                    <h3 id="history-title">History</h3>
                    <button onclick="closeHistory()" style="font-size:30px; border:none; background:none; color:#ccc;">&times;</button>
                </div>
                <div id="history-list"></div>
            </div>
        </div>

        <script>
            let currentUser = null; let allItems = []; let cart = []; 
            let lang = 'zh'; let activeCat = '全部'; let imgCache = {};

            function handleLogin() {
                const id = document.getElementById('login-id').value;
                fetch('/api/sailors').then(r => r.json()).then(data => {
                    if(data[id]) {
                        currentUser = data[id];
                        document.getElementById('login-screen').style.display = 'none';
                        document.getElementById('app-shell').style.display = 'block';
                        refreshUserUI();
                        loadStoreData();
                    } else { alert('Invalid ID / 编号无效'); }
                });
            }

            function refreshUserUI() {
                document.getElementById('display-name').innerText = `⚓ ${currentUser.role}: ${currentUser.name}`;
                document.getElementById('display-balance').innerText = currentUser.balance.toFixed(2);
            }

            function loadStoreData() {
                fetch('/api/products').then(r => r.json()).then(data => {
                    allItems = data;
                    allItems.forEach(i => { imgCache[i.name_zh] = i.image; imgCache[i.name_en] = i.image; });
                    renderCats();
                    renderItems();
                });
            }

            function setLang(l) { lang = l; activeCat = (l==='zh'?'全部':'All'); renderCats(); renderItems(); }

            function renderCats() {
                const base = lang==='zh'?'全部':'All';
                const cats = [base, ...new Set(allItems.map(i => i.category).filter(Boolean))];
                document.getElementById('category-list').innerHTML = cats.map(c => 
                    `<button onclick="filterByCat('${c}')" class="btn-nav ${c===activeCat?'active':''}">${c}</button>`
                ).join('');
            }

            function filterByCat(c) { activeCat = c; renderCats(); renderItems(); }

          function renderItems() {
    const base = lang === 'zh' ? '全部' : 'All';
    const filtered = (activeCat === base) ? allItems : allItems.filter(i => i.category === activeCat);
    
    document.getElementById('products-container').innerHTML = filtered.map(i => {
        // 1. 获取基础名称
        const baseName = lang === 'zh' ? (i.name_zh || i.name_en) : i.name_en;
        
        // 2. 处理平台前缀：如果有平台字段，就加上 [平台名]
        // 加上颜色样式，让它更醒目，方便您下单
        const platformTag = i.platform ? `<span style="color: #007bff; font-weight: bold;">[${i.platform}]</span> ` : "";
        
        // 3. 组合最终显示的名称
        const finalDisplayName = platformTag + baseName;

        return `
        <div class="p-card">
            <img src="${i.image}" onerror="this.src='https://via.placeholder.com/100?text=FELI'">
            <div class="p-name" style="text-align: left; font-size: 12px;">${finalDisplayName}</div>
            <div class="p-price">${i.price.toFixed(2)}</div>
            <button class="btn-buy" onclick="addToCart('${baseName}', ${i.price})">+ 🛒 Add</button>
        </div>`;
    }).join('');
}

            function addToCart(name, price) {
                cart.push({name, price});
                updateCartUI();
            }

            function updateCartUI() {
                const panel = document.getElementById('cart-panel');
                if(cart.length === 0) { panel.style.display = 'none'; return; }
                panel.style.display = 'block';
                
                let sum = 0;
                document.getElementById('cart-items').innerHTML = cart.map((it, idx) => {
                    sum += it.price;
                    return `
                    <div class="cart-item">
                        <div style="display:flex; align-items:center;">
                            <img src="${imgCache[it.name] || ''}" style="width:35px; height:35px; object-fit:contain; margin-right:10px;">
                            <span style="font-size:13px; max-width:180px;">${it.name}</span>
                        </div>
                        <div>
                            <b>${it.price.toFixed(2)}</b>
                            <span onclick="removeFromCart(${idx})" style="color:red; margin-left:15px; font-weight:bold;">✕</span>
                        </div>
                    </div>`;
                }).join('');
                document.getElementById('cart-total-price').innerText = sum.toFixed(2);
            }

            function removeFromCart(i) { cart.splice(i, 1); updateCartUI(); }
            function toggleCart(show) { document.getElementById('cart-panel').style.display = show ? 'block' : 'none'; }

            function processCheckout() {
                const total = parseFloat(document.getElementById('cart-total-price').innerText);
                if(currentUser.balance < total) return alert('Insufficient Balance / 余额不足');
                
                fetch('/api/checkout', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ sailor_id: currentUser.id, items: cart, total_price: total })
                }).then(r => r.json()).then(res => {
                    if(res.success) {
                        alert('Payment Successful / 支付成功');
                        currentUser.balance = res.new_balance;
                        cart = []; updateCartUI(); refreshUserUI();
                    } else { alert(res.message); }
                });
            }

            function openHistory() {
                document.getElementById('history-modal').style.display = 'block';
                fetch('/api/admin/orders').then(r => r.json()).then(data => {
                    const mine = data.filter(o => o.user_id === currentUser.id).reverse();
                    document.getElementById('history-list').innerHTML = mine.map(o => `
                        <div style="border:1px solid #eee; border-radius:10px; margin-bottom:15px;">
                            <div style="background:#f8f9fa; padding:8px 12px; font-size:12px; display:flex; justify-content:space-between; border-bottom:1px solid #eee;">
                                <span>${o.time}</span>
                                <span style="color:var(--red); font-weight:bold;">${o.total.toFixed(2)} FELI</span>
                            </div>
                            <div style="padding:10px;">
                                ${o.items.map(it => `
                                    <div style="display:flex; align-items:center; margin-bottom:5px; font-size:12px;">
                                        <img src="${imgCache[it.name] || ''}" style="width:25px; height:25px; object-fit:contain; margin-right:8px;">
                                        <span style="flex:1;">${it.name}</span>
                                        <span>${it.price.toFixed(2)}</span>
                                    </div>
                                `).join('')}
                            </div>
                        </div>
                    `).join('') || "No Records.";
                });
            }
            function closeHistory() { document.getElementById('history-modal').style.display = 'none'; }
        </script>
    </body>
    </html>
    """

# --- 4. 管理后台 (HTML/JS) ---
@app.get("/admin", response_class=HTMLResponse)
def admin_portal():
    role_options = "".join([f"<option value='{r}'>{r}</option>" for r in ROLES])
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>M/T FELI Admin Center</title>
        <style>
            body {{ font-family: sans-serif; background: #f0f2f5; padding: 20px; color: #333; }}
            .card {{ background: white; padding: 20px; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); margin-bottom: 25px; }}
            .flex-container {{ display: grid; grid-template-columns: 320px 1fr; gap: 20px; }}
            table {{ width: 100%; border-collapse: collapse; background: white; }}
            th, td {{ text-align: left; padding: 12px; border-bottom: 1px solid #eee; }}
            th {{ background: #1a2a6c; color: white; position: sticky; top: 0; }}
            input, select {{ padding: 10px; border: 1px solid #ddd; border-radius: 6px; width: 100%; box-sizing: border-box; }}
            .btn {{ padding: 10px 15px; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin: 2px; transition: 0.2s; }}
            .btn:active {{ transform: scale(0.95); }}
            .btn-edit {{ background: #ffc107; }}
            .btn-save {{ background: #28a745; color: white; display: none; }}
            .btn-del {{ background: #dc3545; color: white; }}
            .btn-add {{ background: #1a2a6c; color: white; margin-top: 15px; padding: 15px; }}
            .log-row {{ padding: 10px; border-bottom: 1px solid #eee; font-size: 13px; }}
        </style>
    </head>
    <body>
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <h1>🚢 M/T FELI 超市管理中心</h1>
            <button onclick="location.href='/'" class="btn" style="background:#666; color:white;">返回超市首页</button>
        </div>
        
        <div class="flex-container">
            <div class="card">
                <h3>➕ 登记新船员 (Register)</h3>
                <label>ID 编号:</label><input type="text" id="nid" placeholder="如 009"><br><br>
                <label>Name 姓名:</label><input type="text" id="nname" placeholder="如 ZHANG SAN"><br><br>
                <label>Role 职务:</label>
                <select id="nrole">{role_options}</select><br><br>
                <label>Balance 初始余额:</label><input type="number" id="nbal" value="88888"><br>
                <button class="btn btn-add" onclick="addNewSailor()">确认入职 / REGISTER</button>
            </div>

            <div class="card">
                <h3>👥 在船人员名单 (Management)</h3>
                <div style="max-height: 500px; overflow-y: auto;">
                    <table>
                        <thead><tr><th>ID</th><th>姓名</th><th>职务</th><th>余额</th><th>操作</th></tr></thead>
                        <tbody id="sailor-list-body"></tbody>
                    </table>
                </div>
            </div>
        </div>

        <div class="card">
            <h3>📜 全船交易流水 (Global Sales Log)</h3>
            <div id="global-orders" style="max-height: 400px; overflow-y: auto;"></div>
        </div>

        <script>
            const MASTER_ROLES = {json.dumps(ROLES)};

            function refreshData() {{
                fetch('/api/sailors').then(r => r.json()).then(data => {{
                    let html = '';
                    for (let id in data) {{
                        const s = data[id];
                        let optHtml = `<select class="e-role" style="display:none">`;
                        MASTER_ROLES.forEach(r => {{
                            optHtml += `<option value="${{r}}" ${{s.role === r ? 'selected' : ''}}>${{r}}</option>`;
                        }});
                        optHtml += `</select>`;

                        html += `<tr id="row-${{id}}">
                            <td>${{id}}</td>
                            <td><span class="v-txt">${{s.name}}</span><input class="e-name" type="text" value="${{s.name}}" style="display:none; width:150px;"></td>
                            <td><span class="v-txt">${{s.role}}</span>${{optHtml}}</td>
                            <td><span class="v-txt" style="color:red; font-weight:bold;">${{s.balance.toFixed(2)}}</span><input class="e-bal" type="number" value="${{s.balance}}" style="display:none; width:100px;"></td>
                            <td>
                                <button class="btn btn-edit" onclick="toggleEditMode('${{id}}', true)">编辑</button>
                                <button class="btn btn-save" onclick="saveSailor('${{id}}')">保存</button>
                                <button class="btn btn-del" onclick="removeSailor('${{id}}')">删除</button>
                            </td>
                        </tr>`;
                    }}
                    document.getElementById('sailor-list-body').innerHTML = html;
                }});

                fetch('/api/admin/orders').then(r => r.json()).then(data => {{
                    document.getElementById('global-orders').innerHTML = data.reverse().map(o => `
                        <div class="log-row">
                            <span style="color:#999;">${{o.time}}</span> | 
                            <strong>${{o.user_name || 'User'}}(${{o.user_id}})</strong> 
                            消费了 <span style="color:red;">${{o.total.toFixed(2)}} FELI</span>
                            <span style="color:#666; margin-left:10px;">(清单: ${{o.items.map(i=>i.name).join(', ')}})</span>
                        </div>
                    `).join('') || "暂无记录";
                }});
            }}

            function toggleEditMode(id, edit) {{
                const row = document.getElementById(`row-${{id}}`);
                row.querySelectorAll('.v-txt').forEach(el => el.style.display = edit ? 'none' : 'block');
                row.querySelector('.e-name').style.display = edit ? 'block' : 'none';
                row.querySelector('.e-role').style.display = edit ? 'block' : 'none';
                row.querySelector('.e-bal').style.display = edit ? 'block' : 'none';
                row.querySelector('.btn-edit').style.display = edit ? 'none' : 'inline-block';
                row.querySelector('.btn-save').style.display = edit ? 'inline-block' : 'none';
            }}

            function saveSailor(id) {{
                const row = document.getElementById(`row-${{id}}`);
                const updateData = {{
                    id: id,
                    name: row.querySelector('.e-name').value,
                    role: row.querySelector('.e-role').value,
                    balance: parseFloat(row.querySelector('.e-bal').value)
                }};
                fetch('/api/update_sailor', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify(updateData)
                }}).then(r => r.json()).then(res => {{ alert(res.message); refreshData(); }});
            }}

            function addNewSailor() {{
                const s = {{
                    id: document.getElementById('nid').value,
                    name: document.getElementById('nname').value,
                    role: document.getElementById('nrole').value,
                    balance: parseFloat(document.getElementById('nbal').value)
                }};
                if(!s.id || !s.name) return alert("请填写编号和姓名");
                fetch('/api/add_sailor', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify(s)
                }}).then(r => r.json()).then(res => {{ alert(res.message); refreshData(); }});
            }}

            function removeSailor(id) {{
                if(confirm('确定要永久删除该船员吗？')) {{
                    fetch(`/api/delete_sailor/${{id}}`, {{ method: 'DELETE' }}).then(r => r.json()).then(res => {{ alert(res.message); refreshData(); }});
                }}
            }}

            refreshData();
        </script>
    </body>
    </html>
    """

# --- 5. 后端 API 逻辑 ---

@app.get("/api/sailors")
def api_get_sailors(): return sailors_db

@app.get("/api/products")
def api_get_products(): return load_store_data()

@app.post("/api/add_sailor")
def api_add_sailor(s: Sailor):
    if s.id in sailors_db: return {"success": False, "message": "ID Exists!"}
    sailors_db[s.id] = s.dict()
    return {"success": True, "message": f"Successfully registered: {s.name}"}

@app.post("/api/update_sailor")
def api_update_sailor(s: Sailor):
    if s.id not in sailors_db: return {"success": False, "message": "Not Found"}
    sailors_db[s.id] = s.dict()
    return {"success": True, "message": f"Updated info for {s.name}"}

@app.delete("/api/delete_sailor/{sid}")
def api_delete_sailor(sid: str):
    if sid in sailors_db:
        del sailors_db[sid]
        return {"success": True, "message": "Deleted"}
    return {"success": False, "message": "Not found"}

@app.post("/api/checkout")
def api_checkout(req: PurchaseRequest):
    s = sailors_db.get(req.sailor_id)
    if not s: return {"success": False, "message": "User mismatch"}
    if s["balance"] >= req.total_price:
        s["balance"] = round(s["balance"] - req.total_price, 2)
        orders_db.append({
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": req.sailor_id,
            "user_name": s["name"],
            "items": req.items,
            "total": req.total_price
        })
        return {"success": True, "new_balance": s["balance"]}
    return {"success": False, "message": "Insufficient Balance"}

@app.get("/api/admin/orders")
def api_view_orders(): return orders_db

def load_store_data():
    return load_products_from_json()