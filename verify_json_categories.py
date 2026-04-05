# verify_json_categories.py
import json

with open('live_cargo.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

# 统计 JSON 中实际的 category_main
counts = {}
for p in products:
    cat = p.get('category_main', 'missing')
    counts[cat] = counts.get(cat, 0) + 1

print("JSON 文件中的 category_main 分布:")
for cat, count in counts.items():
    print(f"  {cat}: {count}")

# 显示几个不同分类的商品示例
print("\n示例商品:")
for p in products[:20]:
    print(f"  {p.get('category_main')}: {p.get('name_zh', p.get('name_en', ''))[:40]}")