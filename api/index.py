from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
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
    product_name: str
    price: float

# --- 2. 内存数据库 ---
# 王船长，这里统一用 "001"，确保和下方前端逻辑对应
sailors_db = {
    "001": {"id": "001", "name": "CAPT XI JUNQI", "balance": 8888.0, "role": "Master"},
    "002": {"id": "002", "name": "FAN JINZHAO", "balance": 5000.0, "role": "C/O"},
}

# --- 3. 货单读取逻辑 ---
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
    return [{"name_en": "No Data", "name_zh": "无数据", "price": 0, "image": ""}]

# --- 4. 页面路由 (HTML/JS 控制台) ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🚢 M/T FELI 综合管理系统</title>
        <style>
            :root { --navy: #1a2a6c; --gold: #d4af37; --red: #ff4d4f; --green: #3d9970; }
            body { font-family: 'Segoe UI', sans-serif; background: var(--navy); color: white; margin: 0; padding: 15px; }
            .container { max-width: 1100px; margin: 0 auto; }
            .card { background: white; color: #333; padding: 20px; border-radius: 15px; margin-bottom: 20px; box-shadow: 0 8px 25px rgba(0,0,0,0.4); }
            .form-box { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; margin-bottom: 20px; }
            input, select { padding: 12px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; }
            .btn-green { background: var(--green); color: white; border: none; padding: 12px 25px; border-radius: 8px; cursor: pointer; font-weight: bold; }
            .sailor-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 15px; }
            .s-badge { background: #f8f9fa; padding: 15px; border-radius: 10px; border-top: 4px solid var(--gold); }
            .s-badge span { color: var(--red); font-weight: bold; }
            .btn-del { margin-top: 10px; width: 100%; padding: 5px; background: none; border: 1px solid var(--red); color: var(--red); border-radius: 5px; cursor: pointer; }
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 15px; }
            .p-card { background: white; color: #333; padding: 15px; border-radius: 12px; text-align: center; }
            .p-card img { width: 100px; height: 100px; object-fit: contain; }
            .lang-bar { margin: 20px 0; display: flex; gap: 10px; justify-content: center; }
            .btn-lang { background: rgba(255,255,255,0.2); color: white; border: 1px solid white; padding: 8px 20px; border-radius: 20px; cursor: pointer; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1 style="text-align:center;">🚢 M/T FELI 强攻号管理舱</h1>
            <div class="card">
                <h3>👥 船员在职名单</h3>
                <div class="form-box">
                    <input type="text" id="sid" placeholder="编号 (如 003)">
                    <input type="text" id="sname" placeholder="姓名">
                    <select id="srole">
                        <option value="AB">水手 (AB)</option>
                        <option value="Oiler">机工 (Oiler)</option>
                        <option value="Cook">大厨 (Cook)</option>
                    </select>
                    <button class="btn-green" onclick="addSailor()">确认入职</button>
                </div>
                <div id="sailor-list" class="sailor-grid"></div>
            </div>
            <div class="lang-bar">
                <button class="btn-lang" onclick="loadProducts('zh')">中文界面</button>
                <button class="btn-lang" onclick="loadProducts('en')">English</button>
            </div>
            <div id="products-grid" class="products-grid"></div>
        </div>
        <script>
            function fetchSailors() {
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    let html = '';
                    Object.values(data).forEach(s => {
                        // 修正：判断 ID 为 001
                        const delBtn = s.id !== '001' ? 
                            `<button class="btn-del" onclick="deleteSailor('${s.id}')">办理离船</button>` : 
                            `<div style="font-size:10px; color:#999; margin-top:10px;">(Master)</div>`;
                        html += `<div class="s-badge"><strong>${s.name}</strong><small>${s.id} | ${s.role}</small><br><span>💰 ${s.balance} FELI</span>${delBtn}</div>`;
                    });
                    document.getElementById('sailor-list').innerHTML = html;
                });
            }

            function addSailor() {
                const sailor = {
                    id: document.getElementById('sid').value,
                    name: document.getElementById('sname').value,
                    role: document.getElementById('srole').value
                };
                fetch('/api/add_sailor', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(sailor)
                }).then(res => res.json()).then(data => { alert(data.message); fetchSailors(); });
            }

            function deleteSailor(s_id) {
                if(!confirm(`确认离船 ${s_id}?`)) return;
                fetch(`/api/delete_sailor/${s_id}`, { method: 'DELETE' }).then(() => fetchSailors());
            }

            function loadProducts(lang) {
                fetch('/api/products').then(res => res.json()).then(data => {
                    let html = '';
                    data.forEach(item => {
                        const name = lang === 'zh' ? (item.name_zh || item.name_en) : item.name_en;
                        html += `
                        <div class="p-card">
                            <img src="${item.image}" onerror="this.src='https://via.placeholder.com/100'">
                            <div style="font-size:11px; height:30px; overflow:hidden;">${name}</div>
                            <div style="color:var(--gold); font-weight:bold;">RM ${item.price}</div>
                            <button onclick="buyItem('${name}', ${item.price})" style="background:var(--red); color:white; border:none; padding:5px; border-radius:5px; cursor:pointer; width:100%;">购买</button>
                        </div>`;
                    });
                    document.getElementById('products-grid').innerHTML = html;
                });
            }

            function buyItem(pName, pPrice) {
                const sid = prompt("请输入购买者编号:", "001");
                if(!sid) return;
                fetch('/api/buy', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ sailor_id: sid, product_name: pName, price: pPrice })
                }).then(res => res.json()).then(data => {
                    alert(data.message);
                    fetchSailors();
                });
            }

            fetchSailors();
            loadProducts('zh');
        </script>
    </body>
    </html>
    """

# --- 5. 后端 API 接口 ---

@app.get("/api/sailors")
def get_sailors():
    return sailors_db

@app.post("/api/add_sailor")
def add_sailor(sailor: Sailor):
    if sailor.id in sailors_db:
        return {"message": "ID 已存在"}
    sailors_db[sailor.id] = sailor.dict()
    return {"message": "成功登船"}

@app.delete("/api/delete_sailor/{s_id}")
def delete_sailor(s_id: str):
    if s_id == "001": return {"message": "Master 不可调离"}
    if s_id in sailors_db:
        del sailors_db[s_id]
        return {"message": "离船成功"}

@app.post("/api/buy")
def buy_product(req: PurchaseRequest):
    if req.sailor_id not in sailors_db:
        return {"success": False, "message": "编号不存在"}
    
    sailor = sailors_db[req.sailor_id]
    if sailor["balance"] >= req.price:
        sailor["balance"] = round(sailor["balance"] - req.price, 2)
        return {"success": True, "message": f"支付成功！余额: {sailor['balance']}"}
    return {"success": False, "message": "余额不足"}

@app.get("/api/products")
def get_products():
    return load_real_products()