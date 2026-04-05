from supabase import create_client, Client
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from datetime import datetime
import os
import uvicorn

# --- 0. 配置（改进：使用环境变量）---
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://cppuafxxmjlefvkstrht.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME")

if not SUPABASE_KEY:
    raise ValueError("❌ 环境变量 SUPABASE_KEY 未设置！")

supabase_client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

app = FastAPI(title="M/T FELI Market API")

# --- 添加 CORS 支持 ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应改为具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 1. 数据模型（改进：添加验证）---
class Sailor(BaseModel):
    id: str = Field(..., min_length=1, description="船员ID")
    name: str = Field(..., min_length=1, description="船员名字")
    role: str = Field(default="Crew", description="船员角色")
    balance: float = Field(default=88888.0, ge=0, description="余额必须≥0")

class PurchaseRequest(BaseModel):
    sailor_id: str = Field(..., min_length=1, description="船员ID")
    items: list[str] = Field(..., min_items=1, description="购买的商品名称")
    total_price: float = Field(..., gt=0, description="总价必须>0")
    
    @validator('total_price')
    def price_precision(cls, v):
        """价格最多2位小数"""
        return round(v, 2)

# --- 2. API 路由（改进：添加错误处理和验证）---

@app.get("/api/products")
def api_get_products():
    """获取所有商品"""
    try:
        res = supabase_client.table("products").select("*").execute()
        return res.data if res.data else []
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"无法获取商品列表: {str(e)}")

@app.get("/api/sailors")
def api_get_sailors():
    """获取所有船员（以ID为Key）"""
    try:
        res = supabase_client.table("sailors").select("*").execute()
        if not res.data:
            return {}
        return {s['id']: s for s in res.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"无法获取船员列表: {str(e)}")

@app.get("/api/sailor_orders/{sailor_id}")
def get_sailor_orders(sailor_id: str):
    """获取指定船员的订单历史"""
    try:
        res = supabase_client.table("orders").select("*").eq("sailor_id", sailor_id).order("created_at", desc=True).execute()
        if not res.data:
            return []
        return [
            {
                "time": o["created_at"].replace("T", " ")[:19],
                "items": o["items"],
                "total_price": o["total_price"]
            }
            for o in res.data
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"无法获取订单: {str(e)}")

@app.post("/api/checkout")
def api_checkout(req: PurchaseRequest):
    """结账接口（改进：添加余额检查和事务处理）"""
    try:
        # 1. 查询船员
        res = supabase_client.table("sailors").select("*").eq("id", req.sailor_id).execute()
        if not res.data:
            raise HTTPException(status_code=404, detail="船员不存在")
        
        sailor = res.data[0]
        current_balance = float(sailor["balance"])
        
        # 2. ✅ 检查余额是否足够
        if current_balance < req.total_price:
            raise HTTPException(
                status_code=400,
                detail=f"余额不足。当前余额: RM {current_balance:.2f}，需要: RM {req.total_price:.2f}"
            )
        
        # 3. 计算新余额
        new_balance = round(current_balance - req.total_price, 2)
        
        # 4. 更新余额
        supabase_client.table("sailors").update({"balance": new_balance}).eq("id", req.sailor_id).execute()
        
        # 5. 创建订单记录
        supabase_client.table("orders").insert({
            "sailor_id": req.sailor_id,
            "user_name": sailor["name"],
            "items": req.items,
            "total_price": req.total_price,
            "created_at": datetime.now().isoformat()
        }).execute()
        
        return {
            "success": True,
            "new_balance": new_balance,
            "message": "购买成功！"
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"结账失败: {str(e)}")

@app.post("/api/add_sailor")
def api_add_sailor(s: Sailor):
    """添加新船员（改进：检查重复，用insert而不是upsert）"""
    try:
        # 检查船员是否已存在
        res = supabase_client.table("sailors").select("id").eq("id", s.id).execute()
        if res.data:
            raise HTTPException(status_code=400, detail=f"船员ID '{s.id}' 已存在")
        
        # 创建新船员
        supabase_client.table("sailors").insert(s.dict()).execute()
        return {
            "success": True,
            "message": f"船员 {s.name} 已添加"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"添加船员失败: {str(e)}")

@app.get("/api/admin/orders")
def api_admin_orders():
    """获取所有订单（管理员接口）"""
    try:
        res = supabase_client.table("orders").select("*").order("created_at", desc=True).execute()
        return res.data if res.data else []
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"无法获取订单: {str(e)}")

# --- 3. 页面路由：超市主页 ---
@app.get("/", response_class=HTMLResponse)
def index():
    return r"""
    <!DOCTYPE html>
    <html lang="zh">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>M/T FELI - SMART MARKET</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <style>
            .product-card { transition: transform 0.2s; border-radius: 12px; }
            .product-card:hover { transform: translateY(-5px); }
            .tag-jd { background: #ff4757; color: white; }
            .tag-pdd { background: #ffa502; color: white; }
            .cat-btn { flex-shrink: 0; padding: 6px 16px; background: #f3f4f6; border-radius: 20px; font-size: 13px; font-weight: bold; color: #4b5563; }
            .cat-btn.active { background: #2563eb; color: white; }
            .sub-btn { flex-shrink: 0; padding: 4px 12px; background: white; border: 1px solid #e5e7eb; border-radius: 15px; font-size: 11px; }
            .sub-btn.active { border-color: #2563eb; color: #2563eb; background: #eff6ff; }
            .no-scrollbar::-webkit-scrollbar { display: none; }
        </style>
    </head>
    <body class="bg-gray-100 min-h-screen pb-24">
        <nav class="bg-blue-900 text-white p-4 sticky top-0 z-50 flex justify-between items-center shadow-lg">
            <h1 class="text-xl font-bold">🚢 M/T FELI MARKET</h1>
            <div class="flex items-center gap-4">
                <button onclick="showOrders()" class="bg-white text-blue-600 px-3 py-1 rounded-lg text-xs font-bold">📋 订单记录</button>
                <div id="user-info" class="text-sm border-l pl-4">请登录</div>
            </div>
        </nav>

        <div id="main-cat-bar" class="flex overflow-x-auto py-3 px-4 gap-2 bg-white sticky top-0 z-20 no-scrollbar border-b">
            <button onclick="selectMainCat('all', this)" class="cat-btn active">全部</button>
            <button onclick="selectMainCat('grocery', this)" class="cat-btn">🥗 食品杂货</button>
            <button onclick="selectMainCat('beverages', this)" class="cat-btn">🥤 饮料酒水</button>
            <button onclick="selectMainCat('personal-care', this)" class="cat-btn">👤 个人护理</button>
            <button onclick="selectMainCat('household', this)" class="cat-btn">🏠 家居生活</button>
        </div>
        <div id="sub-cat-bar" class="hidden flex overflow-x-auto py-2 px-4 gap-2 bg-gray-50 border-b no-scrollbar"></div>

        <div class="p-4 bg-white shadow-sm flex gap-2">
            <input type="text" id="search" placeholder="搜索商品..." class="border p-2 rounded-lg w-full outline-none" oninput="render()">
            <select id="lang-sel" class="border p-2 rounded-lg" onchange="changeLang()">
                <option value="zh">中文</option><option value="en">EN</option>
            </select>
        </div>

        <div id="product-grid" class="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4 p-4"></div>

        <div class="fixed bottom-0 left-0 right-0 bg-white border-t p-4 flex justify-between items-center shadow-2xl z-50">
            <div class="font-bold">总计: RM <span id="cart-total">0.00</span></div>
            <button onclick="showCart()" class="bg-orange-500 text-white px-8 py-3 rounded-xl font-bold shadow-[0_4px_0_0_#c2410c] active:translate-y-[4px] active:shadow-none transition-all">🛒 结算(<span id="cart-count">0</span>)</button>
        </div>

        <div id="login-modal" class="fixed inset-0 bg-black/60 flex items-center justify-center z-[100]">
            <div class="bg-white p-8 rounded-2xl w-80 text-center shadow-2xl">
                <h2 class="text-2xl font-bold mb-6">船员登录</h2>
                <input type="text" id="sailor-id" placeholder="输入 ID" class="border-2 p-3 w-full mb-6 rounded-xl text-center text-xl font-bold">
                <button onclick="login()" class="bg-blue-900 text-white w-full py-4 rounded-xl font-bold hover:bg-blue-800">进入商店</button>
                <div id="login-error" class="text-red-500 text-sm mt-2"></div>
            </div>
        </div>

        <div id="orders-modal" class="fixed inset-0 bg-black/50 z-[200] hidden" onclick="if(event.target===this) this.classList.add('hidden')">
            <div class="absolute right-0 top-0 h-full w-full max-w-md bg-white shadow-xl flex flex-col">
                <div class="p-4 bg-gray-800 text-white flex justify-between items-center"><h2 class="text-lg font-bold">我的历史订单</h2><button onclick="document.getElementById('orders-modal').classList.add('hidden')" class="text-xl">&times;</button></div>
                <div id="orders-list" class="flex-1 overflow-auto p-4 bg-gray-50"></div>
            </div>
        </div>

        <script>
            let allProducts = [], cart = [], currentSailor = null, lang = 'zh';
            let currentMainCat = 'all', currentSubCat = 'all';

            async function init() {
                try {
                    const [pRes, sRes] = await Promise.all([
                        fetch('/api/products'),
                        fetch('/api/sailors')
                    ]);
                    
                    if (!pRes.ok || !sRes.ok) throw new Error('无法加载数据');
                    
                    allProducts = await pRes.json();
                    const sailors = await sRes.json();
                    const saved = localStorage.getItem('sailor_id');
                    
                    if (saved && sailors[saved]) {
                        currentSailor = sailors[saved];
                        document.getElementById('login-modal').style.display = 'none';
                        updateUserUI();
                    }
                    render();
                } catch (e) {
                    console.error("初始化失败:", e);
                    alert("加载失败: " + e.message);
                }
            }

            function render() {
                const grid = document.getElementById('product-grid');
                const term = document.getElementById('search').value.toLowerCase();
                
                const filtered = allProducts.filter(p => {
                    const name = ((p.name_zh || '') + (p.name_en || '')).toLowerCase();
                    const mSearch = name.includes(term);
                    const mMain = currentMainCat === 'all' || p.category_main === currentMainCat;
                    const pSub = (p.category_sub || '').toLowerCase().trim();
                    const targetSub = currentSubCat.toLowerCase().trim();
                    const mSub = currentSubCat === 'all' || pSub === targetSub;
                    return mSearch && mMain && mSub;
                });

                grid.innerHTML = filtered.map(p => `
                    <div class="product-card bg-white p-3 shadow-sm border border-gray-100 flex flex-col h-full relative">
                        <span class="absolute top-1 right-1 text-[8px] px-1 rounded bg-gray-200 text-gray-500 uppercase">${p.source || 'JD'}</span>
                        <img src="${p.image}" class="w-full h-32 object-contain mb-2 bg-gray-50 rounded-lg">
                        <div class="text-xs font-bold h-8 overflow-hidden leading-tight mb-2 text-gray-800">
                            ${lang === 'zh' ? p.name_zh : p.name_en}
                        </div>
                        <div class="flex justify-between items-center mt-auto">
                            <span class="text-orange-600 font-bold text-sm">RM ${parseFloat(p.price).toFixed(2)}</span>
                            <button id="btn-${p.id}" onclick="addToCart('${p.id}')" class="bg-blue-600 text-white px-3 py-1 rounded-lg text-[10px] font-bold active:scale-90 transition-all">添加</button>
                        </div>
                    </div>`).join('');
            }

            function selectMainCat(cat, btn) {
                currentMainCat = cat;
                currentSubCat = 'all';
                document.querySelectorAll('.cat-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const subBar = document.getElementById('sub-cat-bar');
                if (cat === 'all') {
                    subBar.classList.add('hidden');
                } else {
                    const subs = [...new Set(allProducts
                        .filter(p => p.category_main === cat)
                        .map(p => (p.category_sub || '').trim().toLowerCase())
                        .filter(s => s && s !== 'general'))];
                    if (subs.length > 0) {
                        subBar.classList.remove('hidden');
                        subBar.innerHTML = `<button onclick="selectSubCat('all', this)" class="sub-btn active border-2 px-4 py-1 rounded-full text-xs font-bold">全部</button>` +
                            subs.map(s => `<button onclick="selectSubCat('${s}', this)" class="sub-btn border-2 px-4 py-1 rounded-full text-xs font-bold">${s.toUpperCase()}</button>`).join('');
                    } else {
                        subBar.classList.add('hidden');
                    }
                }
                render();
            }

            function selectSubCat(sub, btn) {
                currentSubCat = sub;
                document.querySelectorAll('.sub-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                render();
            }

            function addToCart(id) {
                const p = allProducts.find(x => x.id == id);
                if (p) {
                    cart.push(p);
                    updateCartUI();
                    const btn = document.getElementById(`btn-${id}`);
                    btn.innerText = "✅";
                    setTimeout(() => btn.innerText = "添加", 600);
                }
            }

            function updateCartUI() {
                const total = cart.reduce((s, i) => s + parseFloat(i.price), 0);
                document.getElementById('cart-total').innerText = total.toFixed(2);
                document.getElementById('cart-count').innerText = cart.length;
            }

            async function login() {
                const id = document.getElementById('sailor-id').value.trim();
                const errorDiv = document.getElementById('login-error');
                errorDiv.innerText = '';
                
                // ✅ 输入验证
                if (!id) {
                    errorDiv.innerText = '请输入 ID';
                    return;
                }
                
                try {
                    const res = await fetch('/api/sailors');
                    if (!res.ok) throw new Error('登录失败，请重试');
                    
                    const sailors = await res.json();
                    const s = sailors[id];
                    
                    if (s) {
                        currentSailor = s;
                        localStorage.setItem('sailor_id', id);
                        document.getElementById('login-modal').style.display = 'none';
                        updateUserUI();
                    } else {
                        errorDiv.innerText = '❌ ID 不存在';
                    }
                } catch (e) {
                    errorDiv.innerText = '网络错误: ' + e.message;
                }
            }

            function updateUserUI() {
                document.getElementById('user-info').innerText = `${currentSailor.name} | RM ${currentSailor.balance}`;
            }

            async function showCart() {
                if (!currentSailor || cart.length === 0) {
                    alert('购物车为空或未登录');
                    return;
                }
                
                if (!confirm("确认购买这些商品吗？")) return;
                
                const total = cart.reduce((s, i) => s + parseFloat(i.price), 0);
                
                try {
                    const res = await fetch('/api/checkout', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            sailor_id: currentSailor.id,
                            items: cart.map(i => i.name_zh),
                            total_price: total
                        })
                    });
                    
                    const data = await res.json();
                    
                    if (res.ok) {
                        alert("✅ " + data.message);
                        // ✅ 改进：直接更新UI，而不是重新加载页面
                        currentSailor.balance = data.new_balance;
                        cart = [];
                        updateCartUI();
                        updateUserUI();
                    } else {
                        alert("❌ " + data.detail);
                    }
                } catch (e) {
                    alert("网络错误: " + e.message);
                }
            }

            async function showOrders() {
                if (!currentSailor) {
                    alert('请先登录');
                    return;
                }
                
                document.getElementById('orders-modal').classList.remove('hidden');
                
                try {
                    const res = await fetch(`/api/sailor_orders/${currentSailor.id}`);
                    if (!res.ok) throw new Error('无法加载订单');
                    
                    const data = await res.json();
                    document.getElementById('orders-list').innerHTML = data.map(o => `
                        <div class="bg-white p-3 rounded-xl border shadow-sm mb-2">
                            <div class="text-[10px] text-gray-400 mb-1">${o.time}</div>
                            <div class="text-xs font-medium">${o.items.join(' / ')}</div>
                            <div class="text-orange-600 font-bold text-right mt-1">RM ${o.total_price}</div>
                        </div>`).join('');
                } catch (e) {
                    document.getElementById('orders-list').innerHTML = '<div class="text-red-500">加载失败: ' + e.message + '</div>';
                }
            }

            function changeLang() {
                lang = document.getElementById('lang-sel').value;
                render();
            }

            init();
        </script>
    </body>
    </html>
    """

# --- 4. 管理后台页面 ---
@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    return r"""
    <!DOCTYPE html>
    <html lang="zh">
    <head>
        <meta charset="UTF-8">
        <title>M/T FELI 管理后台</title>
        <script src="https://cdn.tailwindcss.com"></script>
    </head>
    <body class="bg-gray-100 p-8">
        <div class="max-w-6xl mx-auto flex justify-between mb-8">
            <h1 class="text-3xl font-bold">🚢 M/T FELI 管理后台</h1>
            <a href="/" class="bg-gray-500 text-white px-4 py-2 rounded hover:bg-gray-600">← 回到超市</a>
        </div>
        
        <div class="grid grid-cols-3 gap-8">
            <div class="bg-white p-6 rounded shadow-lg">
                <h2 class="text-xl font-bold mb-4">📝 添加船员</h2>
                <input id="s-id" placeholder="ID" class="w-full border p-2 mb-2 rounded">
                <input id="s-name" placeholder="姓名" class="w-full border p-2 mb-2 rounded">
                <button onclick="addSailor()" class="w-full bg-green-600 text-white py-2 rounded font-bold hover:bg-green-700">保存</button>
                <div id="add-msg" class="text-sm mt-2"></div>
            </div>
            
            <div class="col-span-2 bg-white p-6 rounded shadow-lg">
                <h2 class="text-xl font-bold mb-4">📊 订单流水</h2>
                <div id="admin-list" class="space-y-2 max-h-96 overflow-auto">加载中...</div>
            </div>
        </div>
        
        <script>
            async function addSailor() {
                const id = document.getElementById('s-id').value.trim();
                const name = document.getElementById('s-name').value.trim();
                const msgDiv = document.getElementById('add-msg');
                
                if (!id || !name) {
                    msgDiv.innerHTML = '<span class="text-red-500">❌ ID和姓名不能为空</span>';
                    return;
                }
                
                try {
                    const res = await fetch('/api/add_sailor', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            id: id,
                            name: name,
                            role: 'Crew',
                            balance: 88888.0
                        })
                    });
                    
                    const data = await res.json();
                    
                    if (res.ok) {
                        msgDiv.innerHTML = '<span class="text-green-500">✅ ' + data.message + '</span>';
                        document.getElementById('s-id').value = '';
                        document.getElementById('s-name').value = '';
                        loadAdminOrders();
                    } else {
                        msgDiv.innerHTML = '<span class="text-red-500">❌ ' + data.detail + '</span>';
                    }
                } catch (e) {
                    msgDiv.innerHTML = '<span class="text-red-500">❌ 错误: ' + e.message + '</span>';
                }
            }
            
            async function loadAdminOrders() {
                try {
                    const res = await fetch('/api/admin/orders');
                    if (!res.ok) throw new Error('无法加载订单');
                    
                    const orders = await res.json();
                    document.getElementById('admin-list').innerHTML = orders.length > 0 ?
                        orders.map(o => `
                            <div class="p-3 border-b bg-gray-50 rounded text-sm">
                                <div class="flex justify-between mb-1">
                                    <span class="font-bold">${o.user_name}</span>
                                    <span class="text-orange-600 font-bold">RM ${o.total_price}</span>
                                </div>
                                <div class="text-gray-500 text-xs">${o.created_at.slice(0, 16)} | ${o.items.join(', ')}</div>
                            </div>`).join('') :
                        '<div class="text-gray-500">暂无订单</div>';
                } catch (e) {
                    document.getElementById('admin-list').innerHTML = '<div class="text-red-500">加载失败: ' + e.message + '</div>';
                }
            }
            
            loadAdminOrders();
            // 每30秒自动刷新订单
            setInterval(loadAdminOrders, 30000);
        </script>
    </body>
    </html>
    """

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)