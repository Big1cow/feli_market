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
    """鲁棒翻译逻辑，应对 CelcomDigi 网络波动"""
    if not en_name: return ""
    try:
        res = translator.translate(en_name, dest='zh-cn').text
        return res
    except Exception as e:
        print(f"  ⚠️ 翻译延迟: {e}")
        return en_name

def feli_unlimited_scan():
    print("🚢 M/T FELI 动力全开：基于 CelcomDigi 不限量网络执行逐级深潜扫描...")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    stealth(driver, languages=["en-US", "en"], vendor="Google Inc.", platform="Win32")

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
            
            # --- 强化：等待初始货架加载 ---
            wait = WebDriverWait(driver, 25)
            try:
                # 优先寻找商品容器
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div.product-grid-item")))
                print("✅ 货架已进入雷达视距，开始逐级深潜...")
            except:
                print("⏳ 信号加载中，准备强制执行深潜以激活页面...")

            # --- 逐级深潜逻辑：一级一级增加 ---
            total_levels = 12
            for i in range(1, total_levels + 1):
                driver.execute_script("window.scrollBy(0, 1000);")
                # 给予 CelcomDigi 足够的响应时间（2秒）
                time.sleep(2) 
                print(f"📡 正在下潜... 进度: [深度 {i} / {total_levels}]")

            # 触底后稍作停留，确保最后加载的内容稳定
            time.sleep(3)

            # --- 多重选择器捕获，防止 0 件货物情况 ---
            items = driver.find_elements(By.CSS_SELECTOR, "div.product-grid-item")
            if not items:
                # 备用选择器：如果 Lotus's 稍微变动了类名
                items = driver.find_elements(By.CSS_SELECTOR, "[data-testid='product-grid-item']")

            print(f"📊 报告船长：航道 [{cat_name}] 成功锁定 {len(items)} 件目标。")

            for item in items:
                try:
                    # 抓取英文名
                    name_en = item.find_element(By.ID, "product-title").text.strip()
                    if name_en in seen_names: continue

                    # 抓取价格
                    price_el = item.find_element(By.CSS_SELECTOR, "span.sc-ehIJor")
                    price_val = float(price_el.text.strip())

                    # 抓取图片
                    img_el = item.find_element(By.TAG_NAME, "img")
                    img_url = img_el.get_attribute("src")

                    # 执行双语翻译
                    name_zh = safe_translate(name_en)

                    all_products.append({
                        "id": 7000 + len(all_products),
                        "name_en": name_en,
                        "name_zh": name_zh,
                        "price": price_val,
                        "image": img_url
                    })
                    seen_names.add(name_en)
                    print(f"📦 [录入] {name_zh}")
                except:
                    continue

    finally:
        driver.quit()

    # 结算存盘
    output_path = 'products.json'
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(all_products, f, indent=4, ensure_ascii=False)
    
    print(f"\n📦 【大获全胜】本次航行共采集 {len(all_products)} 件带图双语货品！")
    print(f"📍 坐标：D:\\FlutterProjects\\feli_market\\products.json")

if __name__ == "__main__":
    feli_unlimited_scan()