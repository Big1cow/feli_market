from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import json
import os

app = FastAPI()

# --- 1. 定义人员数据模型 ---
class Sailor(BaseModel):
    id: str
    name: str
    role: str
    balance: float = 5000.0  # 默认入职发 5000 FELI

# --- 2. 模拟数据库 (内存存储，重启后重置) ---
# 王船长，后期如果需要永久保存，我们可以改成写入 sailors.json
sailors_db = {
    "C001": {"id": "C001", "name": "CAPT XI JUNQI", "balance": 8888.0, "role": "Master"},
    "S001": {"id": "S001", "name": "ZHENGEN", "balance": 5000.0, "role": "Crew"},
}

# --- 3. 动态读取货单 (保持之前的逻辑) ---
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

# --- 4. 页面路由 ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🚢 M/T FELI 超市</title>
        <style>
            :root { --main-blue: #1a2a6c; --gold: #d4af37; --red: #ff4d4f; --green: #3d9970; }
            body { font-family: sans-serif; background: var(--main-blue); color: white; margin: 0; padding: 10px; }
            .container { max-width: 1000px; margin: 0 auto; }
            .header { text-align: center; padding: 20px; }
            .card { background: white; color: #333; padding: 15px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 10px rgba(0,0,0,0.3); }
            
            /* 表单样式 */
            input, select { padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; width: 180px; }
            .btn-action { background: var(--green); color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; }
            
            /* 船员列表样式 */
            .sailor-list { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
            .sailor-badge { background: #eee; padding: 10px; border-radius: 8px; border-left: 5px solid var(--gold); min-width: 150px; text-align: left; }

            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 15px; }
            .p-card { background: white; color: #333; padding: 10px; border-radius: 10px; text-align: center; }
            .p-card img { width: 100px; height: 100px; object-fit: contain; }
            .active { background: white !important; color: var(--main-blue) !important; font-weight: bold; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🚢 M/T FELI 超市/h1>
                <p>当前网络: CelcomDigi 5G Unlimited</p>
            </div>

            <div class="card">
                <h3>📋 船员入职登记</h3>
                <div style="display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: center;">
                    <input type="text" id="s_id" placeholder="编号 (如 S002)">
                    <input type="text" id="s_name" placeholder="姓名">
                    <select id="s_role">
                        <option value="AB">水手 (AB)</option>
                        <option value="Oiler">机工 (Oiler)</option>
                        <option value="Cook">大厨 (Cook)</option>
                        <option value="Officer">高级船员 (Officer)</option>
                    </select>
                    <button class="btn-action" onclick="addSailor()">确认入职</button>
                </div>
                <hr>
                <h4>👥 当前在船人员</h4>
                <div id="sailor-list" class="sailor-list">
                    </div>
            </div>

            <div class="header">
                <h2>🛒 船员超市 (实时库存)</h2>
                <button onclick="loadProducts('zh')" class="btn-action">中文</button>
                <button onclick="loadProducts('en')" class="btn-action">English</button>
            </div>
            <div id="products-grid" class="products-grid"></div>
        </div>

        <script>
            // --- 人员管理逻辑 ---
            function fetchSailors() {
                fetch('/api/sailors').then(res => res.json()).then(data => {
                    let html = '';
                    Object.values(data).forEach(s => {
                        html += `
                        <div class="sailor-badge">
                            <strong>${s.name}</strong><br>
                            <small>ID: ${s.id} | ${s.role}</small><br>
                            <span style="color:var(--red)">💰 ${s.balance} FELI</span>
                        </div>`;
                    });
                    document.getElementById('sailor-list').innerHTML = html;
                });
            }

            function addSailor() {
                const sailor = {
                    id: document.getElementById('s_id').value,
                    name: document.getElementById('s_name').value,
                    role: document.getElementById('s_role').value
                };

                if(!sailor.id || !sailor.name) return alert('请填写完整信息');

                fetch('/api/add_sailor', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(sailor)
                }).then(res => res.json()).then(data => {
                    alert(data.message);
                    fetchSailors(); // 刷新列表
                });
            }

            // --- 超市逻辑 ---
            function loadProducts(lang) {
                fetch('/api/products').then(res => res.json()).then(data => {
                    let html = '';
                    data.forEach(item => {
                        const name = lang === 'zh' ? (item.name_zh || item.name_en) : item.name_en;
                        html += `
                        <div class="p-card">
                            <img src="${item.image}">
                            <div style="font-size:12px; height:35px; overflow:hidden;">${name}</div>
                            <div style="color:var(--gold); font-weight:bold;">RM ${item.price}</div>
                            <button style="width:100%; margin-top:5px; cursor:pointer;">购买</button>
                        </div>`;
                    });
                    document.getElementById('products-grid').innerHTML = html;
                });
            }

            // 初始加载
            fetchSailors();
            loadProducts('zh');
        </script>
    </body>
    </html>
    """

# --- 5. 人员 API 接口 ---

@app.get("/api/sailors")
def get_sailors():
    return sailors_db

@app.post("/api/add_sailor")
def add_sailor(sailor: Sailor):
    if sailor.id in sailors_db:
        return {"message": f"错误：编号 {sailor.id} 已存在！"}
    
    # 将 Pydantic 模型转为字典存入模拟库
    sailors_db[sailor.id] = sailor.dict()
    return {"message": f"成功！欢迎 {sailor.name} 加入 M/T FELI。"}

@app.get("/api/products")
def get_products():
    return load_real_products()