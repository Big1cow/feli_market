import json
import time
import os
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from translate import Translator

# --- 路径配置 ---
OUTPUT_DIR = r"D:\FlutterProjects\feli_market"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "live_cargo.json")

def get_forced_browser():
    chrome_options = Options()
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=chrome_options)

def extract_categories_from_url(url):
    """
    直接从 URL 路径中提取大类和小类
    例如: .../category/grocery/biscuits-cakes 
    提取结果: category_main="grocery", category_sub="biscuits-cakes"
    """
    # 匹配 URL 中的 category 后的两个层级
    match = re.search(r'category/([^/?]+)/([^/?]+)', url)
    if match:
        return match.group(1), match.group(2)
    
    # 如果只有一层分类
    match_single = re.search(r'category/([^/?]+)', url)
    if match_single:
        return match_single.group(1), "general"
        
    return "others", "unclassified"

def live_monitoring():
    print("\n🚀 M/T FELI 实时哨兵 V16.3：URL 纯净提取版")
    print("⚓ 状态：已移除图标映射，直接抓取 URL 分类文本")
    
    # 确保文件存在
    if not os.path.exists(OUTPUT_FILE) or os.path.getsize(OUTPUT_FILE) == 0:
        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f: json.dump([], f)

    driver = get_forced_browser()
    translator = Translator(to_lang="zh")
    
    try:
        while True:
            # 1. 直接从当前网址提取分类字符串
            current_url = driver.current_url
            main_cat, sub_cat = extract_categories_from_url(current_url)

            # 2. 读取现有数据
            try:
                with open(OUTPUT_FILE, 'r', encoding='utf-8') as f: master_data = json.load(f)
            except: master_data = []
            seen_names = {p['name_en'] for p in master_data}

            # 3. 地毯式搜索商品块 (兼容首页和列表页)
            items = driver.find_elements(By.XPATH, "//div[contains(@class, 'product')] | //li[contains(@class, 'product')] | //a[contains(@href, '/p/')]")
            
            new_count = 0
            for item in items:
                try:
                    # 使用 V13.0 的 text 混合提取法，防止 AEM 动态类名失效
                    raw_text = item.text.replace("Â€™", "'")
                    if not raw_text or "RM" not in raw_text: continue

                    # 提取价格
                    price_match = re.search(r'RM\s?(\d+\.\d{2})', raw_text)
                    if not price_match: continue
                    price_val = price_match.group(1)

                    # 提取名称
                    lines = [l.strip() for l in raw_text.split('\n') if len(l.strip()) > 10]
                    if not lines: continue
                    name_en = lines[0]

                    if name_en in seen_names: continue

                    # 抓取图片
                    try:
                        img_el = item.find_element(By.TAG_NAME, "img")
                        img_url = img_el.get_attribute("src") or img_el.get_attribute("data-src")
                    except: img_url = "https://via.placeholder.com/150"

                    # 翻译
                    try: name_zh = translator.translate(name_en[:40])
                    except: name_zh = name_en

                    # 构建数据
                    cargo = {
                        "id": int(time.time() * 1000) + len(master_data),
                        "source": "Lotus",
                        "category_main": main_cat, # 这里直接存储 url 里的文本
                        "category_sub": sub_cat,   # 这里直接存储 url 里的文本
                        "name_en": name_en,
                        "name_zh": name_zh,
                        "price": price_val,
                        "image": img_url,
                        "time": time.strftime("%H:%M:%S")
                    }
                    
                    master_data.append(cargo)
                    seen_names.add(name_en)
                    new_count += 1
                    print(f"📦 [{main_cat} > {sub_cat}] {name_zh} | RM {price_val}")
                except: continue

            if new_count > 0:
                with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
                    json.dump(master_data, f, indent=4, ensure_ascii=False)
                print(f"✅ 成功入库 {new_count} 条数据")

            time.sleep(5)
            # 自动滚屏以触发 AEM 懒加载
            driver.execute_script("window.scrollBy(0, 500);")

    except KeyboardInterrupt: print("\n🛑 哨兵停止。")
    finally: driver.quit()

if __name__ == "__main__":
    live_monitoring()