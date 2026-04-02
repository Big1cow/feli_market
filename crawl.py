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

def feli_super_scan():
    print("🚢 M/T FELI 全能补给舰启动：执行多航道深度扫描任务...")
    
    chrome_options = Options()
    chrome_options.add_argument("--headless") # 隐藏浏览器界面，节省性能
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)

    # 伪装涂层，防止被雷达发现
    stealth(driver, languages=["en-US", "en"], vendor="Google Inc.", platform="Win32")

    # 目标航道：冷冻、饮料、零食、粮油
    target_categories = [
        "https://www.lotuss.com.my/en/category/chilled-frozen",
        "https://www.lotuss.com.my/en/category/beverages",
        "https://www.lotuss.com.my/en/category/biscuits-snacks-confectionery",
        "https://www.lotuss.com.my/en/category/grocery-food-cupboard"
    ]
    
    all_products = []
    seen_names = set() # 用来去重，防止可乐在两个分类里都出现

    try:
        for url in target_categories:
            category_name = url.split('/')[-1]
            print(f"\n📍 正在切入航道: [{category_name}]")
            driver.get(url)
            
            # 等待货架显影
            wait = WebDriverWait(driver, 15)
            try:
                wait.until(EC.presence_of_element_located((By.CLASS_NAME, "product-grid-item")))
            except:
                print(f"⚠️ 航道 [{category_name}] 响应超时，跳向下一站...")
                continue

            # 深度扫描：向下滚动 10 次，每次滚 800 像素
            for i in range(10):
                driver.execute_script("window.scrollBy(0, 800);")
                time.sleep(1.5) # 给服务器一点补货时间
                if i % 3 == 0:
                    print(f"📡 正在深度下潜... 第 {i+1} 层货架已扫描")

            # 开始打捞当前航道的货物
            items = driver.find_elements(By.CSS_SELECTOR, "div.product-grid-item")
            print(f"✅ 航道扫描完毕，发现 {len(items)} 个潜在目标，正在筛选入库...")

            for item in items:
                try:
                    name_el = item.find_element(By.ID, "product-title")
                    name_val = name_el.text.strip()

                    # 价格定位（基于王船长提供的坐标）
                    price_el = item.find_element(By.CSS_SELECTOR, "span.sc-ehIJor")
                    price_text = price_el.text.strip()
                    
                    if name_val and price_text and name_val not in seen_names:
                        all_products.append({
                            "id": 1000 + len(all_products),
                            "name": name_val,
                            "price": float(price_text)
                        })
                        seen_names.add(name_val)
                except:
                    continue

    except Exception as e:
        print(f"❌ 航程遇到风浪（报错）: {e}")
    finally:
        driver.quit()

    # 最终结算：写入 D:\FlutterProjects\feli_market\products.json
    with open('products.json', 'w', encoding='utf-8') as f:
        json.dump(all_products, f, indent=4, ensure_ascii=False)
    
    print(f"\n📦 【大捷！】全库扫描完成！")
    print(f"📊 报告船长：共计 {len(all_products)} 件精选真货入库。")
    print(f"📍 货单位置: D:\\FlutterProjects\\feli_market\\products.json")

if __name__ == "__main__":
    feli_super_scan()