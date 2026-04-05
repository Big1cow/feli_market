"""
Supabase 商品分类诊断和修复脚本
用于检查和修复商品的 category_main 字段
"""

from supabase import create_client, Client
import os
from collections import defaultdict

# 配置
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://cppuafxxmjlefvkstrht.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME")

if not SUPABASE_KEY:
    print("❌ 环境变量 SUPABASE_KEY 未设置！")
    exit(1)

client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# 前端期望的分类
EXPECTED_CATEGORIES = {
    'snacks': '零食小食',
    'grocery': '食品杂货',
    'beverages': '饮料酒水',
    'personal-care': '个人护理',
    'household': '家居生活'
}

print("=" * 60)
print("🔍 Supabase 商品分类诊断工具")
print("=" * 60)

# 1. 获取所有商品
print("\n📥 正在获取所有商品...")
try:
    res = client.table("products").select("*").execute()
    all_products = res.data
    print(f"✅ 获取了 {len(all_products)} 个商品")
except Exception as e:
    print(f"❌ 获取商品失败: {e}")
    exit(1)

# 2. 统计各分类数量
print("\n📊 分类统计:")
print("-" * 60)

category_stats = defaultdict(int)
uncategorized = []
invalid_categories = set()

for product in all_products:
    category = product.get('category_main')
    if not category:
        uncategorized.append(product.get('name_zh', product.get('name_en', product.get('id'))))
    else:
        category_stats[category] += 1
        if category not in EXPECTED_CATEGORIES:
            invalid_categories.add(category)

# 显示统计信息
for cat_key, cat_name in EXPECTED_CATEGORIES.items():
    count = category_stats.get(cat_key, 0)
    status = "✅" if count > 0 else "❌"
    print(f"{status} {cat_name:<15} ({cat_key:<15}): {count:>3} 个商品")

print("-" * 60)
print(f"⚠️  未分类的商品: {len(uncategorized)} 个")
if uncategorized:
    for name in uncategorized[:5]:
        print(f"   - {name}")
    if len(uncategorized) > 5:
        print(f"   ... 还有 {len(uncategorized) - 5} 个")

if invalid_categories:
    print(f"\n⚠️  未识别的分类: {invalid_categories}")

# 3. 详细检查
print("\n" + "=" * 60)
print("🔎 详细检查 - 前3个商品的数据结构")
print("=" * 60)

if all_products:
    for i, p in enumerate(all_products[:3]):
        print(f"\n商品 #{i+1}: {p.get('name_zh', p.get('name_en', '未命名'))}")
        print(f"  ID: {p.get('id')}")
        print(f"  category_main: {p.get('category_main')} (当前值)")
        print(f"  category_sub: {p.get('category_sub')}")
        print(f"  价格: RM {p.get('price')}")

# 4. 提供修复建议
print("\n" + "=" * 60)
print("💡 修复建议")
print("=" * 60)

if uncategorized or invalid_categories:
    print("\n❌ 检测到分类问题，请按以下步骤修复：\n")
    
    print("选项 1: 使用 SQL 直接修复（推荐）")
    print("-" * 60)
    print("在 Supabase SQL 编辑器中运行：\n")
    
    print("""-- 更新所有未分类的商品为 'snacks'（零食）
UPDATE products 
SET category_main = 'snacks' 
WHERE category_main IS NULL OR category_main = '';

-- 或者根据商品名称智能分类
UPDATE products 
SET category_main = CASE
    WHEN name_zh ILIKE '%饮料%' OR name_en ILIKE '%drink%' THEN 'beverages'
    WHEN name_zh ILIKE '%零食%' OR name_en ILIKE '%snack%' THEN 'snacks'
    WHEN name_zh ILIKE '%食品%' OR name_en ILIKE '%food%' THEN 'grocery'
    WHEN name_zh ILIKE '%护理%' OR name_en ILIKE '%care%' THEN 'personal-care'
    WHEN name_zh ILIKE '%家%' OR name_en ILIKE '%home%' THEN 'household'
    ELSE 'snacks'
END
WHERE category_main IS NULL OR category_main = '';""")
    
    print("\n选项 2: 使用 Python 脚本修复")
    print("-" * 60)
    print("将下方脚本保存为 fix_categories.py 并运行\n")
else:
    print("✅ 所有商品分类正确！无需修复。")

# 5. 修复函数
def show_fix_script():
    print("""
# ===== 复制下面的代码到 fix_categories.py =====

from supabase import create_client, Client
import os

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
client = create_client(SUPABASE_URL, SUPABASE_KEY)

# 获取所有产品
res = client.table("products").select("*").execute()
products = res.data

# 修复分类
updates = 0
for product in products:
    if not product.get('category_main'):
        # 默认设为 snacks（零食）
        client.table("products").update({
            "category_main": "snacks"
        }).eq("id", product["id"]).execute()
        updates += 1

print(f"✅ 已更新 {updates} 个商品的分类为 'snacks'")

# ===== 运行方式 =====
# python fix_categories.py
""")

if uncategorized or invalid_categories:
    show_fix_script()

# 6. 检查前端代码是否匹配
print("\n" + "=" * 60)
print("📋 前端分类配置检查")
print("=" * 60)
print("\n前端期望的分类值：")
for cat_key, cat_name in EXPECTED_CATEGORIES.items():
    print(f"  • {cat_key:<15} → {cat_name}")

print("\n⚠️ 确保 Supabase 中的 category_main 值与上面的值完全一致")
print("（包括大小写和连字符）")

# 7. 测试 API
print("\n" + "=" * 60)
print("🧪 测试 API")
print("=" * 60)
print("\n运行以下命令测试 API：")
print("""
# 获取所有商品
curl http://localhost:8000/api/products

# 检查返回的数据中 category_main 的值
# 应该包含: 'snacks', 'grocery', 'beverages', 'personal-care', 'household'
""")

print("\n" + "=" * 60)
