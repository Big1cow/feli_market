# 🔍 商品分类问题 - 完整故障排查指南

## 问题现象
- ❌ 某些分类（如"饮料酒水"、"个人护理"）显示为空
- ❌ SNACKS 分类只显示了 3 个商品，但数据库有很多商品
- ❌ 页面加载很多分类，但商品数量不对

---

## 🎯 根本原因

前端代码会按 `category_main` 字段筛选商品。如果 Supabase 中商品的分类值与前端代码不匹配，商品就不会显示。

### 前端期望的分类值：

```
snacks              → 零食小食
grocery             → 食品杂货
beverages           → 饮料酒水
personal-care       → 个人护理
household           → 家居生活
```

⚠️ **大小写和连字符必须完全一致！**

---

## 🔧 快速修复（3步）

### 方法一：运行 Python 脚本（推荐）

```bash
# 1. 确保 .env 已配置（参考前面的说明）
cat .env
# 输出应该包含：
# SUPABASE_URL=...
# SUPABASE_KEY=...

# 2. 运行诊断脚本（查看当前状态）
python diagnose_categories.py

# 3. 如果有问题，运行快速修复脚本
python quick_fix.py
```

### 方法二：使用 SQL 直接修复

在 Supabase 控制台执行以下 SQL：

#### 步骤 1：查看当前的 category_main 值

```sql
SELECT DISTINCT category_main, COUNT(*) as count
FROM products
GROUP BY category_main
ORDER BY count DESC;
```

这会显示所有现有的分类值和对应的商品数量。

#### 步骤 2：修复方案

**如果大多数商品都是 `NULL` 或空字符串：**

```sql
-- 将所有未分类的商品设为 'snacks'
UPDATE products 
SET category_main = 'snacks' 
WHERE category_main IS NULL OR category_main = '';
```

**如果商品有分类但值不对（比如都是 'SNACKS' 大写）：**

```sql
-- 统一转换为小写
UPDATE products 
SET category_main = LOWER(category_main)
WHERE category_main IS NOT NULL;
```

**如果有多个不同的错误值，使用 CASE 语句批量纠正：**

```sql
UPDATE products 
SET category_main = CASE
    WHEN category_main ILIKE 'snack%' THEN 'snacks'
    WHEN category_main ILIKE 'food%' OR category_main ILIKE 'grocer%' THEN 'grocery'
    WHEN category_main ILIKE 'drink%' OR category_main ILIKE 'beverage%' THEN 'beverages'
    WHEN category_main ILIKE 'care%' OR category_main ILIKE 'personal%' THEN 'personal-care'
    WHEN category_main ILIKE 'home%' OR category_main ILIKE 'household%' THEN 'household'
    ELSE 'snacks'
END;
```

**如果想根据商品名称自动分类（智能修复）：**

```sql
UPDATE products 
SET category_main = CASE
    WHEN name_zh ILIKE '%饮料%' OR name_zh ILIKE '%果汁%' OR name_zh ILIKE '%茶%' OR name_en ILIKE '%drink%' OR name_en ILIKE '%beverage%' THEN 'beverages'
    WHEN name_zh ILIKE '%零食%' OR name_zh ILIKE '%糖%' OR name_en ILIKE '%snack%' OR name_en ILIKE '%candy%' THEN 'snacks'
    WHEN name_zh ILIKE '%食品%' OR name_zh ILIKE '%米%' OR name_en ILIKE '%food%' OR name_en ILIKE '%grain%' THEN 'grocery'
    WHEN name_zh ILIKE '%护理%' OR name_zh ILIKE '%洗%' OR name_en ILIKE '%care%' OR name_en ILIKE '%wash%' THEN 'personal-care'
    WHEN name_zh ILIKE '%家%' OR name_zh ILIKE '%生活%' OR name_en ILIKE '%home%' OR name_en ILIKE '%household%' THEN 'household'
    ELSE 'snacks'
END
WHERE category_main IS NULL OR category_main = '';
```

#### 步骤 3：验证修复

```sql
-- 查看修复后的结果
SELECT category_main, COUNT(*) as count
FROM products
GROUP BY category_main
ORDER BY category_main;
```

应该看到这样的结果（大约）：
```
beverages      | 5
grocery        | 8
household      | 3
personal-care  | 4
snacks         | 12
```

---

## 🧪 修复后的验证

### 1. 查看 API 响应

```bash
# 获取所有商品
curl http://localhost:8000/api/products | python -m json.tool | head -50

# 查看返回的数据中是否有正确的 category_main 值
```

### 2. 在网页上验证

1. 访问 http://localhost:8000/
2. 刷新页面（Ctrl+F5 强制刷新）
3. 点击不同的分类按钮
4. 每个分类应该显示对应的商品

---

## 🐛 常见问题排查

### Q1: 修复后仍然不显示商品

**原因可能：**
- 前端代码缓存了旧数据
- 浏览器缓存导致 localStorage 仍然记录了旧的分类

**解决：**
```bash
# 1. 强制刷新浏览器（清除缓存）
# 按 Ctrl+Shift+Delete 打开浏览器清除缓存界面
# 或在网页按 Ctrl+F5

# 2. 清除 localStorage
# 在浏览器控制台运行：
localStorage.clear();
location.reload();

# 3. 检查 API 是否返回新数据
curl http://localhost:8000/api/products
```

### Q2: 某些分类永远是空的

**原因：**
- 那个分类在 Supabase 中真的没有商品
- 或者商品的 category_main 值拼写不对

**解决：**
```sql
-- 查看哪些分类有商品
SELECT DISTINCT category_main FROM products WHERE category_main IS NOT NULL;

-- 如果缺少某个分类，手动添加几个商品或用 UPDATE 批量修改
UPDATE products 
SET category_main = 'beverages' 
WHERE id IN ('product_id_1', 'product_id_2');
```

### Q3: 所有商品都消失了

**原因：**
- SQL 中 WHERE 子句出错，把所有商品都更新成了错误的值

**恢复：**
```sql
-- 检查 category_main 中是否有奇怪的值
SELECT DISTINCT category_main FROM products;

-- 如果有问题的值，恢复它们
UPDATE products 
SET category_main = 'snacks' 
WHERE category_main IS NULL OR category_main = '';
```

---

## 📋 检查清单

修复前：
- [ ] 备份数据库（可选，但推荐）
- [ ] 停止运行中的服务器
- [ ] 检查 .env 文件是否正确配置

修复中：
- [ ] 运行诊断脚本查看当前状态
- [ ] 根据诊断结果选择合适的修复方案
- [ ] 在 SQL 编辑器中运行修复语句

修复后：
- [ ] 在 Supabase 中验证数据（运行查询语句）
- [ ] 重启应用服务器（如果有本地运行）
- [ ] 在浏览器中强制刷新页面
- [ ] 清除浏览器缓存和 localStorage
- [ ] 测试所有分类是否都显示商品

---

## 🚀 推荐的完整流程

```bash
# 1. 配置环境
cp .env.example .env
# 编辑 .env，填入你的 Supabase 凭证

# 2. 诊断问题
python diagnose_categories.py
# 这会显示每个分类的商品数量和问题

# 3. 根据诊断结果修复
# 选项 A：自动修复（推荐）
python quick_fix.py

# 选项 B：手动 SQL 修复
# 登录 Supabase 控制台 → SQL 编辑器 → 运行上面的 SQL

# 4. 验证修复
python diagnose_categories.py
# 应该显示所有分类都有商品了

# 5. 刷新网页
# Ctrl+F5 强制刷新浏览器

# 6. 验证（可选）
curl http://localhost:8000/api/products | python -m json.tool
```

---

## 📊 数据库架构参考

理想的商品表结构应该包含：

```sql
CREATE TABLE products (
    id VARCHAR PRIMARY KEY,
    name_zh VARCHAR NOT NULL,           -- 中文名称
    name_en VARCHAR,                     -- 英文名称
    price FLOAT NOT NULL,                -- 价格
    image TEXT,                          -- 图片URL
    category_main VARCHAR NOT NULL,      -- 主分类（重要！）
    category_sub VARCHAR,                -- 子分类（可选）
    source VARCHAR,                      -- 来源（JD、PDD等）
    created_at TIMESTAMP DEFAULT NOW()
);
```

⚠️ **category_main 是关键字段，必须设置，值必须是以下之一：**
- `snacks`
- `grocery`
- `beverages`
- `personal-care`
- `household`

---

## 💬 需要帮助？

如果修复后仍有问题，请提供：
1. 诊断脚本的输出结果
2. SQL 查询的结果
3. API 返回的 JSON 样本（前 3 个商品）

这样可以快速定位问题！
