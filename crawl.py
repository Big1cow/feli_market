import json
import time
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium_stealth import stealth
from googletrans import Translator

# 初始化翻译官
translator = Translator(service_urls=['translate.google.com', 'translate.google.com.hk'])

def safe_translate(en_name):
    """鲁棒翻译逻辑"""
    if not en_name: return ""
    try:
        res = translator.translate(en_name, dest='zh-cn').text
        return res
    except Exception as e:
        print(f"  ⚠️ 翻译略有延迟: {e}")
        return en_name

def feli_unlimited_scan():
    print("🚢 M/T FELI 动力全开：基于 CelcomDigi 不限量网络执行扫描...")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless") # 依然建议开启，除非你想看弹窗
    chrome_options.add_argument("--disable-gpu")
    # ✅ 删除了禁用图片的参数，现在全量加载页面元素
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    stealth(driver, languages=["en-US", "en"], vendor="Google Inc.", platform="Win32")

    # 目标航道
    target_categories = [
        "https://www.lotuss.com.my/en/category/chilled-frozen",
        "https://www.lotuss.com.my/en/category/beverages",
        "https://www.lotuss.com.my/en/category/biscuits-snacks-confectionery",
        "https://www.lotuss.com.my/en/category/grocery-food-cupboard"
    ]
    
    all_products = []
    seen_names = set()

    try:
        for url in target_categories:
            cat_name = url.split('/')[-1]
            print(f"\n📍 正在横扫航道: [{cat_name}]")
            driver.get(url)
            
            # 显式等待
            wait = WebDriverWait(driver, 20)
            try:
                wait.until(EC.presence_of_element_located((By.CLASS_NAME, "product-grid-item")))
            except:
                print("⏳ 页面响应中，准备执行深度滚动...")

            # 既然流量不限量，我们滚得深一点，抓得更多
            for i in range(12): # 增加到 12 次滚动，货架更长
                driver.execute_script("window.scrollBy(0, 1000);")
                time.sleep(1.5) # 缩短等待时间，全速前进
                if i % 4 == 0:
                    print(f"📡 已潜行至第 {i} 深度...")

            items = driver.find_elements(By.CSS_SELECTOR, "div.product-grid-item")
            print(f"✅ 发现 {len(items)} 件货物，开始双语录入...")

            for item in items:
                try:
                    name_en = item.find_element(By.ID, "product-title").text.strip()
                    if name_en in seen_names: continue

                    price_el = item.find_element(By.CSS_SELECTOR, "span.sc-ehIJor")
                    price_val = float(price_el.text.strip())

                    # 抓取图片链接
                    img_el = item.find_element(By.TAG_NAME, "img")
                    img_url = img_el.get_attribute("src")

                    # 执行翻译
                    name_zh = safe_translate(name_en)

                    all_products.append({
                        "id": 6000 + len(all_products),
                        "name_en": name_en,
                        "name_zh": name_zh,
                        "price": price_val,
                        "image": img_url
                    })
                    seen_names.add(name_en)
                    print(f"📦 [已入库] {name_zh}")
                except:
                    continue

    finally:
        driver.quit()

    # 最终账本存盘
    output_path = 'products.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(all_products, f, indent=4, ensure_ascii=False)
    
    print(f"\n📦 【大捷！】共计 {len(all_products)} 件带图双语商品已上架。")

if __name__ == "__main__":
    feli_unlimited_scan()