# correct_import.py
import json
from supabase import create_client
import os
from datetime import datetime

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://cppuafxxmjlefvkstrht.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# 读取所有商品
with open('live_cargo.json', 'r', encoding='utf-8') as f:
    all_products = json.load(f)

print(f"JSON 文件中共有 {len(all_products)} 个商品")

# 添加 created_at
for p in all_products:
    if 'created_at' not in p:
        p['created_at'] = datetime.now().isoformat()

# 清空所有商品（谨慎！会删除所有数据）
print("清空商品表...")
supabase.table("products").delete().neq("id", 0).execute()

# 分批导入，每批 100 条（不是 1000！）
batch_size = 100
total = len(all_products)

for i in range(0, total, batch_size):
    batch = all_products[i:i+batch_size]
    result = supabase.table("products").insert(batch).execute()
    print(f"已导入 {min(i+batch_size, total)} / {total}")

print("\n导入完成！验证结果...")

# 验证
res = supabase.table("products").select("category_main", count="exact").execute()
print(f"数据库总商品数: {res.count}")

counts = {}
res = supabase.table("products").select("category_main").execute()
for row in res.data:
    cat = row.get('category_main', 'unknown')
    counts[cat] = counts.get(cat, 0) + 1

print("\n各分类商品数量:")
for cat, count in sorted(counts.items(), key=lambda x: -x[1]):
    print(f"  {cat}: {count}")