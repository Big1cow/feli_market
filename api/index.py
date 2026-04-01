from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI()

# 模拟数据库
sailors_db = {
    "C001": {"name": "Captain Xi", "balance": 5000.0, "role": "Master"},
    "S001": {"name": "Zhang San", "balance": 5000.0, "role": "AB"},
}

products_db = [
    {"id": 101, "name": "Coca-Cola 1.5L", "price": 4.0},
    {"id": 102, "name": "Indomie (5pkts)", "price": 5.5},
    {"id": 103, "name": "Milo Powder 1kg", "price": 19.0},
    {"id": 104, "name": "Red Bull", "price": 3.5},
]

# 直接在根目录返回 HTML 页面
@app.get("/", response_class=HTMLResponse)
def read_root():
    return """
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>M/T FELI 超市</title>
        <style>
            body { font-family: sans-serif; background: #1a2a6c; color: white; margin: 0; padding: 20px; text-align: center; }
            .card { background: white; color: #333; padding: 20px; border-radius: 15px; max-width: 400px; margin: 20px auto; }
            .btn { background: #ff4d4f; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; }
        </style>
    </head>
    <body>
        <h1>🚢 M/T FELI 锚地超市</h1>
        <div class="card">
            <h2>当前余额: <span id="balance">5000</span> FELI</h2>
            <p>欢迎回来，Captain Xi</p>
        </div>
        <div id="products"></div>
        <script>
            // 简单测试逻辑
            fetch('/api/products').then(res => res.json()).then(data => {
                let html = '';
                data.forEach(item => {
                    html += `<div class="card"><h3>${item.name}</h3><p>价格: ${item.price} FELI</p><button class="btn">购买</button></div>`;
                });
                document.getElementById('products').innerHTML = html;
            });
        </script>
    </body>
    </html>
    """

@app.get("/api/info")
def get_info():
    return {"vessel": "M/T FELI", "status": "Anchored", "currency": "FELI"}

@app.get("/api/products")
def get_products():
    return products_db