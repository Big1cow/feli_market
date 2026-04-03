import json
import time
import os
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from googletrans import Translator

# --- 路径配置 ---
OUTPUT_DIR = r"D:\FlutterProjects\feli_market"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "live_cargo.json")

def get_forced_browser():
    print("🛰️ 正在校准雷达（初始化浏览器）...")
    chrome_options = Options()
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--remote-allow-origins=*")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        print("✅ 浏览器已成功弹窗！") 
        return driver
    except Exception as e:
        print(f"❌ 启动失败：{e}")
        return None

def live_monitoring():
    print("\n🚀 M/T FELI 实时哨兵 V12.2：数据续航模式")
    print("-" * 50)
    
    # --- 【新增：加载旧账本逻辑】 ---
    master_data = []
    seen_names = set()
    
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
                master_data = json.load(f)
                # 将已有的英文名放入去重集合，防止重复爬取
                seen_names = {item['name_en'] for item in master_data}
            print(f"📂 成功对接旧账本，当前货舱已有 {len(master_data)} 件货物。")
        except Exception as e:
            print(f"⚠️ 旧账本读取异常: {e}，将从零开始记录。")
    else:
        print("📝 未发现旧账本，将开启新货运清单。")

    print("-" * 50)
    print("👨‍✈️ 船长，请在弹出的 Chrome 窗口中操作：")
    print("1. 手动登录 Shopee/Lazada。")
    print("2. 正常滚动浏览商品。")
    print("3. 新抓取的商品会自动排在旧数据后面。")
    
    driver = get_forced_browser()
    if not driver: return

    translator = Translator()

    try:
        driver.get("https://www.google.com")
        
        while True:
            time.sleep(4)
            current_url = driver.current_url
            source_tag = "Market"
            if "shopee" in current_url: source_tag = "Shopee"
            elif "lotuss" in current_url: source_tag = "Lotus"
            elif "lazada" in current_url: source_tag = "Lazada"

            items = driver.find_elements(By.XPATH, "//div[@data-sqe='item'] | //div[contains(@class, 'product')] | //li[contains(@class, 'product')] | //div[@data-testid='product-grid-item']")
            
            new_count = 0
            for item in items:
                try:
                    raw_text = item.text
                    if not raw_text or "RM" not in raw_text: continue

                    price_match = re.search(r'RM\s?(\d+\.\d{2})', raw_text)
                    if not price_match: continue
                    price_val = price_match.group(1)

                    lines = [l.strip() for l in raw_text.split('\n') if len(l.strip()) > 5]
                    name_en = lines[0] if lines else "Unknown Item"

                    # --- 【去重检查：已经存在的不再处理】 ---
                    if name_en in seen_names: continue

                    try:
                        name_zh = translator.translate(name_en[:40], dest='zh-cn').text
                    except:
                        name_zh = name_en

                    cargo = {
                        "id": int(time.time() * 1000) + len(master_data), # 确保 ID 唯一性
                        "source": source_tag,
                        "name_en": name_en,
                        "name_zh": name_zh,
                        "price": price_val,
                        "time": time.strftime("%H:%M:%S")
                    }
                    
                    master_data.append(cargo)
                    seen_names.add(name_en)
                    new_count += 1
                    print(f"📦 [新增入库] {source_tag} | {name_zh} | RM {price_val}")

                except:
                    continue

            # --- 【保存：覆盖式存盘，内容上已累加】 ---
            if new_count > 0:
                if not os.path.exists(OUTPUT_DIR): os.makedirs(OUTPUT_DIR)
                # 使用 w 模式写入包含旧数据的新列表，保证 JSON 格式正确
                with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
                    json.dump(master_data, f, indent=4, ensure_ascii=False)

    except KeyboardInterrupt:
        print("\n⚓ 停止记录。")
    finally:
        driver.quit()
        print(f"🏁 任务总结：本次新增 {new_count} 件，总库存 {len(master_data)} 件。")

if __name__ == "__main__":
    live_monitoring()