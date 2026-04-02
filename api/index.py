from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import json
import os

app = FastAPI()

# --- 模拟数据库 ---
sailors_db = {
    "C001": {"name": "CAPT XI JUNQI", "balance": 5000.0, "role": "Master"},
    "S001": {"name": "Zhengen", "balance": 5000.0, "role": "Crew"},
}

# --- 动态读取生成的双语货单 ---
def load_real_products():
    # 兼容本地开发和 Vercel 部署的路径
    potential_paths = [
        os.path.join(os.getcwd(), "products.json"),
        os.path.join(os.path.dirname(__file__), "..", "products.json")
    ]
    
    for path in potential_paths:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                continue
    
    # 保底数据（防止页面崩溃）
    return [{
        "name_en": "No products found. Please run crawl.py and push.",
        "name_zh": "未找到商品数据，请运行爬虫并推送",
        "price": 0.0,
        "image": ""
    }]

# --- 页面路由 ---
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>🚢 M/T FELI Supermarket</title>
        <style>
            :root { --main-blue: #1a2a6c; --gold: #d4af37; --red: #ff4d4f; }
            body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: var(--main-blue); color: white; margin: 0; padding: 10px; }
            .header { padding: 20px; text-align: center; }
            
            /* 语言切换按钮样式 */
            .lang-switch { position: absolute; top: 20px; right: 20px; display: flex; gap: 5px; }
            .btn-lang { background: rgba(255,255,255,0.2); border: 1px solid white; color: white; padding: 5px 12px; border-radius: 20px; cursor: pointer; transition: 0.3s; }
            .btn-lang.active { background: white; color: var(--main-blue); font-weight: bold; }
            
            .balance-card { background: white; color: #333; padding: 15px; border-radius: 15px; max-width: 300px; margin: 10px auto; box-shadow: 0 4px 15px rgba(0,0,0,0.3); }
            .balance-amount { font-size: 24px; color: var(--red); font-weight: bold; }

            /* 商品网格布局 */
            .products-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 15px; padding: 15px; max-width: 1000px; margin: 0 auto; }
            .product-card { background: white; color: #333; padding: 15px; border-radius: 12px; text-align: center; display: flex; flex-direction: column; align-items: center; }
            .product-card img { width: 120px; height: 120px; object-image: contain; margin-bottom: 10px; border-radius: 8px; }
            .product-title { font-size: 14px; height: 40px; overflow: hidden; margin: 8px 0; font-weight: 600; line-height: 1.2; }
            .product-price { color: var(--gold); font-weight: bold; font-size: 18px; margin-bottom: 10px; }
            .btn-buy { background: var(--red); color: white; border: none; padding: 8px 20px; border-radius: 5px; cursor: pointer; width: 100%; transition: 0.2s; }
            .btn-buy:hover { background: #cf1322; }
        </style>
    </head>
    <body>
        <div class="lang-switch">
            <button onclick="switchLang('zh')" id="btn-zh" class="btn-lang active">中</button>
            <button onclick="switchLang('en')" id="btn-en" class="btn-lang">EN</button>
        </div>

        <div class="header">
            <h1>🚢 M/T FELI 强攻号超市</h1>
            <div class="balance-card">
                <div id="welcome-msg">欢迎, 王船长!</div>
                <div class="balance-amount"><span id="balance">5000</span> FELI</div>
            </div>
        </div>

        <div id="products-grid" class="products-grid">
            <p>正在同步 Lotus's 实时库存...</p>
        </div>

        <script>
            let currentLang = 'zh';
            let allProducts = [];

            function renderProducts() {
                let html = '';
                allProducts.forEach(item => {
                    const name = currentLang === 'zh' ? (item.name_zh || item.name_en) : item.name_en;
                    const buyText = currentLang === 'zh' ? '购买' : 'Buy';
                    const pricePrefix = 'RM';

                    html += `
                    <div class="product-card">
                        <img src="${item.image}" alt="${name}" onerror="this.src='https://via.placeholder.com/120?text=No+Image'">
                        <div class="product-title">${name}</div>
                        <div class="product-price">${pricePrefix} ${item.price}</div>
                        <button class="btn-buy" onclick="alert('${name} 已加入购物车')">${buyText}</button>
                    </div>`;
                });
                document.getElementById('products-grid').innerHTML = html;
            }

            function switchLang(lang) {
                currentLang = lang;
                document.getElementById('btn-zh').classList.toggle('active', lang === 'zh');
                document.getElementById('btn-en').classList.toggle('active', lang === 'en');
                document.getElementById('welcome-msg').innerText = lang === 'zh' ? '欢迎, 王船长!' : 'Welcome, Captain!';
                renderProducts();
            }

            // 初始化：从你的 API 获取 products.json 的内容
            fetch('/api/products')
                .then(res => res.json())
                .then(data => {
                    allProducts = data;
                    renderProducts();
                })
                .catch(err => {
                    document.getElementById('products-grid').innerHTML = '<p>网络波动，请刷新页面</p>';
                });
        </script>
    </body>
    </html>
    """

@app.get("/api/products")
def get_products():
    # 每次请求重新读取，确保爬虫更新后页面即时刷新
    return load_real_products()

@app.get("/api/info")
def get_info():
    return {"vessel": "M/T FELI", "location": "Malaysia Coastal", "network": "CelcomDigi"}