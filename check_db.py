# 保存为 check_db.py
from supabase import create_client
import json

SUPABASE_URL = "https://cppuafxxmjlefvkstrht.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME"

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

print("=" * 60)
print("检查 sailors 表")
print("=" * 60)

try:
    res = supabase.table("sailors").select("*").execute()
    print(f"找到 {len(res.data)} 条记录\n")
    
    if len(res.data) > 0:
        print("字段名:", list(res.data[0].keys()))
        print("\n所有数据:")
        for row in res.data:
            print(json.dumps(row, ensure_ascii=False, indent=2))
            print("-" * 40)
    else:
        print("⚠️ sailors 表是空的！")
        
except Exception as e:
    print(f"错误: {e}")

print("\n" + "=" * 60)
print("检查 orders 表")
print("=" * 60)

try:
    res = supabase.table("orders").select("*").execute()
    print(f"找到 {len(res.data)} 条记录")
    if len(res.data) > 0:
        print("字段名:", list(res.data[0].keys()))
except Exception as e:
    print(f"错误: {e}")

print("\n" + "=" * 60)
print("检查 products 表")
print("=" * 60)

try:
    res = supabase.table("products").select("*").execute()
    print(f"找到 {len(res.data)} 条记录")
    if len(res.data) > 0:
        print("字段名:", list(res.data[0].keys()))
except Exception as e:
    print(f"错误: {e}")