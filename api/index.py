from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI()

# 模拟数据库
sailors_db = {
    "C001": {"name": "Captain ", "balance": 5000.0, "role": "Master"},
    "S001": {"name": "Zhang San", "balance": 5000.0, "role": "AB"},
}

import json
import os

# 动态读取生成的真货单
def load_real_products():
    # Vercel 的路径处理更推荐直接引用项目根目录下的文件
    # 尝试在 api 目录下找，或者在外层找
    potential_paths = [
        os.path.join(os.getcwd(), "products.json"), # 根目录
        os.path.join(os.path.dirname(__file__), "..", "products.json") # 上级目录
    ]
    
    for path in potential_paths:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    
    # 如果都没找到，返回这个，方便你调试
    return [{"name": "未找到 products.json，请运行爬虫并推送", "price": 0}]

products_db = load_real_products()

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
        <h1>🚢 FELI 超市</h1>
        <div class="card">
            <h2>当前余额: <span id="balance">5000</span> FELI</h2>
            <p>欢迎光临</p>
        </div>
        <div id="products"></div>
        <script>
         // 在 script 标签里的 fetch 逻辑中修改
fetch('/api/products').then(res => res.json()).then(data => {
    let html = '';
    data.forEach(item => {
        // 这里加入了 <img> 标签来显示抓到的图片
        html += `
        <div class="card">
            <img src="${item.image}" style="width:100px; height:100px; object-fit:contain;">
            <h3>${item.name}</h3>
            <p>价格: ${item.price} FELI</p>
            <button class="btn">购买</button>
        </div>`;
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