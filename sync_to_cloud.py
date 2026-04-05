import json
from supabase import create_client, Client

# 1. Supabase 凭据
url = "https://cppuafxxmjlefvkstrht.supabase.co"
key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNwcHVhZnh4bWpsZWZ2a3N0cmh0Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzUyMjc0NDgsImV4cCI6MjA5MDgwMzQ0OH0.2lkjc37y_V-ZzayHMw7yPS55i-xa4EuKxtqaFmdt1ME"
supabase: Client = create_client(url, key)

def sync_data():
    # 读取本地文件
    try:
        with open('live_cargo.json', 'r', encoding='utf-8') as f:
            products = json.load(f)
    except FileNotFoundError:
        print("❌ 错误：找不到 live_cargo.json 文件，请确认文件在当前目录下。")
        return

    print(f"🚢 检测到本地有 {len(products)} 件商品，准备同步到云端...")

    # 批量上传
    batch_size = 100
    for i in range(0, len(products), batch_size):
        batch = products[i:i + batch_size]
        
        # --- 核心修改：清洗数据，强制包含 image 字段 ---
        cleaned_batch = []
        for p in batch:
            cleaned_batch.append({
                "id": p.get("id"),
                "name_zh": p.get("name_zh"),
                "name_en": p.get("name_en"),
                "price": p.get("price"),
                "source": p.get("source"),
                # 这里会自动尝试匹配不同的图片字段名
                "image": p.get("image") or p.get("img_url") or p.get("thumb") or "" 
            })

        try:
            # upsert 代表：如果 ID 已存在则更新（包括图片），不存在则插入
            supabase.table("products").upsert(cleaned_batch).execute()
            print(f"✅ 已完成同步: {min(i + batch_size, len(products))} / {len(products)}")
        except Exception as e:
            print(f"⚠️ 第 {i} 批次同步出错: {e}")

if __name__ == "__main__":
    print("🚀 开始执行同步任务（包含图片字段）...")
    sync_data()
    print("🎊 任务执行完毕！请刷新网页查看图片。")