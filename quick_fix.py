"""
快速修复脚本 - 更新所有未分类的商品
运行这个脚本前，请确保 .env 文件正确配置
"""

from supabase import create_client, Client
import os

print("🔧 快速修复商品分类\n")

# 从环境变量加载凭证
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("❌ 错误：.env 文件未配置或 SUPABASE_KEY 未设置")
    print("\n请按以下步骤操作：")
    print("1. 复制 .env.example 为 .env")
    print("2. 在 .env 中填入你的 Supabase URL 和 KEY")
    print("3. 再次运行此脚本")
    exit(1)

client = create_client(SUPABASE_URL, SUPABASE_KEY)

print("📥 正在获取商品信息...")
try:
    res = client.table("products").select("*").execute()
    products = res.data
    print(f"✅ 获取了 {len(products)} 个商品\n")
except Exception as e:
    print(f"❌ 错误: {e}")
    exit(1)

# 分析当前状态
uncategorized = [p for p in products if not p.get('category_main')]
print(f"📊 当前状态:")
print(f"   - 已分类: {len(products) - len(uncategorized)} 个")
print(f"   - 未分类: {len(uncategorized)} 个\n")

if not uncategorized:
    print("✅ 所有商品都已分类，无需修复！")
    exit(0)

# 显示未分类的商品
print("未分类的商品：")
for i, p in enumerate(uncategorized, 1):
    name = p.get('name_zh') or p.get('name_en') or p.get('id')
    print(f"   {i}. {name}")

# 询问用户
print("\n" + "=" * 60)
response = input("\n确认要将所有未分类商品设为 'snacks'（零食）吗？(y/n): ").strip().lower()

if response != 'y':
    print("已取消操作")
    exit(0)

print("\n🔄 正在更新商品分类...")
updated = 0
errors = 0

for product in uncategorized:
    try:
        client.table("products").update({
            "category_main": "snacks"
        }).eq("id", product["id"]).execute()
        updated += 1
        name = product.get('name_zh') or product.get('name_en') or product.get('id')
        print(f"   ✅ {name} → snacks")
    except Exception as e:
        errors += 1
        name = product.get('name_zh') or product.get('name_en') or product.get('id')
        print(f"   ❌ {name} 更新失败: {e}")

print("\n" + "=" * 60)
print(f"✅ 修复完成!")
print(f"   - 成功更新: {updated} 个")
print(f"   - 失败: {errors} 个")
print("\n🔄 请刷新网页看看效果！")
