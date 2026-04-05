import json

def batch_translate():
    with open('live_cargo.json', 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 针对马来西亚 Lotus 超市货物的专业翻译字典
    mapping = {
        "MARKET": "Lotus", # 修改 source
        "KOTEX": "高洁丝",
        "DETTOL": "滴露",
        "BW": "沐浴露",
        "LASTING FRESH": "持久清新",
        "COMFORT+PROTECTION": "舒适保洁",
        "MAXI": "大号/厚型",
        "NIGHT": "夜用",
        "WING": "护翼",
        "32CM": "32厘米",
        "12S": "12片装",
        "950ML": "950毫升",
        "DATES": "椰枣",
        "FOAM COOLER BOX": "泡沫保温箱"
    }

    for item in data:
        # 1. 强制改 Source
        item["source"] = "Lotus"
        
        # 2. 翻译逻辑
        en_name = item["name_en"].upper()
        zh_name = en_name
        for en, zh in mapping.items():
            zh_name = zh_name.replace(en, zh)
        
        item["name_zh"] = zh_name

    with open('live_cargo_translated.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
    print("处理完成，新文件为: live_cargo_translated.json")

# batch_translate()