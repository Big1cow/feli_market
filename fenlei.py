import json

def auto_classify(name):
    name = name.upper()
    # 定义分类关键词词库
    rules = {
        "冷冻食品": ["PARATHA", "FRIES", "CHICKEN", "NUGGET", "FRANKFURTER", "SAMOSA", "PASTRY", "PIZZA", "SPRING ROLL", "罗蒂", "薯条", "鸡", "肉", "饺", "春卷"],
        "饮品/乳品": ["MILK", "JUICE", "WATER", "COFFEE", "MILO", "DRINK", "TEA", "COLA", "牛奶", "奶", "水", "饮", "咖啡", "橙汁", "茶"],
        "休闲零食": ["WAFFLE", "BISCUIT", "CHOCOLATE", "CHIP", "CANDY", "SNACK", "华夫", "饼干", "巧克力", "糖", "薯片"],
        "生活用品": ["SHAMPOO", "SOAP", "TISSUE", "PASTE", "WASH", "洗", "皂", "纸", "膏"]
    }
    
    for category, keywords in rules.items():
        if any(key in name for key in keywords):
            return category
    return "其他"

# 读取你上传的 products.json
with open('products.json', 'r', encoding='utf-8') as f:
    products = json.load(f)

# 开始批量打标签
for item in products:
    item['category'] = auto_classify(item['name_en'] + (item.get('name_zh') or ""))

# 保存回文件
with open('products.json', 'w', encoding='utf-8') as f:
    json.dump(products, f, indent=4, ensure_ascii=False)

print(f"✅ 处理完成！已为 {len(products)} 件商品打上分类标签。")