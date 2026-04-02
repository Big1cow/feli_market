import json
import time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium_stealth import stealth

def feli_visual_scan():
    print("🚢 M/T FELI 视觉雷达启动：正在抓取商品图片及价格...")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

    stealth(driver, languages=["en-US", "en"], vendor="Google Inc.", platform="Win32")

    target_categories = [
        "https://www.lotuss.com.my/en/category/chilled-frozen",
        "https://www.lotuss.com.my/en/category/beverages"
    ]
    
    all_products = []
    seen_names = set()

    try:
        for url in target_categories:
            print(f"\n📍 正在进入航道: {url.split('/')[-1]}")
            driver.get(url)
            time.sleep(5) 

            # 滚动 5 次，确保图片加载出来（图片通常是懒加载，不滚不显示）
            for i in range(5):
                driver.execute_script("window.scrollBy(0, 800);")
                time.sleep(1.5)

            items = driver.find_elements(By.CSS_SELECTOR, "div.product-grid-item")
            
            for item in items:
                try:
                    name_el = item.find_element(By.ID, "product-title")
                    name_val = name_el.text.strip()

                    price_el = item.find_element(By.CSS_SELECTOR, "span.sc-ehIJor")
                    price_text = price_el.text.strip()
                    
                    # 📸 核心：抓取图片 URL (对应你源码里的 img 标签)
                    img_el = item.find_element(By.TAG_NAME, "img")
                    img_url = img_el.get_attribute("src")
                    
                    if name_val and price_text and name_val not in seen_names:
                        all_products.append({
                            "id": 2000 + len(all_products),
                            "name": name_val,
                            "price": float(price_text),
                            "image": img_url # 新增图片字段
                        })
                        seen_names.add(name_val)
                except:
                    continue

    finally:
        driver.quit()

    with open('products.json', 'w', encoding='utf-8') as f:
        json.dump(all_products, f, indent=4, ensure_ascii=False)
    
    print(f"✅ 视觉扫描完成！共计 {len(all_products)} 件带图商品入库。")

if __name__ == "__main__":
    feli_visual_scan()