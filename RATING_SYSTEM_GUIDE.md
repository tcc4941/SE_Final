# 評價系統使用指南

## 系統已成功啟動！ 🎉

Uvicorn 伺服器正在 `http://127.0.0.1:8000` 運行。

---

## 📋 評價系統概述

此評價系統允許平台上的委託人(甲方)和接案人(乙方)互相評價，促進透明的合作生態。

### 核心功能

1. **接案人(乙方)被評價的三個維度**
   - 產出品質 (1-5星)
   - 執行效率 (1-5星)
   - 合作態度 (1-5星)

2. **委託人(甲方)被評價的三個維度**
   - 需求合理性 (1-5星)
   - 驗收難度 (1-5星)
   - 合作態度 (1-5星)

3. **評價時機**
   - 專案狀態必須為 `completed`（已結案）
   - 雙方可在結案後評價對方

---

## 🔄 工作流程

### 場景 1: 委託人(甲方)查看接案人(乙方)的評價

1. 在「接案大廳」查看專案時
2. 可以看到每個接案人的平均評分
3. 評分包括：
   - 平均評分（整體 1-5 星）
   - 三維度詳細評分
   - 過去評論摘要

### 場景 2: 委託人評價接案人

1. 專案結案後，「我發布的專案」頁面會出現評價表單
2. 填寫三個維度的評分（1-5 星）
3. 添加質性評論
4. 提交評價

### 場景 3: 接案人評價委託人

1. 專案結案後，「我的工作與提案」頁面會出現評價表單
2. 填寫三個維度的評分（1-5 星）
3. 添加質性評論
4. 提交評價

---

## 🛠️ API 端點

### 評價提交

#### 委託人評價接案人
```
POST /projects/{project_id}/rate-freelancer
```

**必要條件：**
- 用戶必須是該專案的委託人
- 專案狀態必須為 `completed`

**請求體：**
```json
{
  "quality_rating": 5,
  "efficiency_rating": 4,
  "attitude_rating": 5,
  "comment": "非常滿意，工作品質優秀！"
}
```

#### 接案人評價委託人
```
POST /projects/{project_id}/rate-client
```

**必要條件：**
- 用戶必須是該專案的被接受的接案人
- 專案狀態必須為 `completed`

**請求體：**
```json
{
  "requirement_clarity_rating": 4,
  "acceptance_difficulty_rating": 3,
  "attitude_rating": 5,
  "comment": "需求清晰，合作愉快！"
}
```

### 評價查詢

#### 查看接案人的評價
```
GET /freelancers/{freelancer_id}/rating
```

**回應示例：**
```json
{
  "freelancer_id": 2,
  "username": "john_freelancer",
  "total_ratings": 3,
  "average_quality": 4.67,
  "average_efficiency": 4.33,
  "average_attitude": 4.67,
  "average_overall": 4.56,
  "comments": [
    {
      "comment": "非常滿意，工作品質優秀！",
      "created_at": "2025-12-02T10:30:00"
    }
  ]
}
```

#### 查看委託人的評價
```
GET /clients/{client_id}/rating
```

**回應示例：**
```json
{
  "client_id": 1,
  "username": "alice_client",
  "total_ratings": 2,
  "average_requirement_clarity": 4.5,
  "average_acceptance_difficulty": 3.5,
  "average_attitude": 4.5,
  "average_overall": 4.17,
  "comments": [
    {
      "comment": "需求清晰，合作愉快！",
      "created_at": "2025-12-02T11:20:00"
    }
  ]
}
```

---

## 📊 前端功能

### 委託人(甲方)視圖

**接案大廳**
- 顯示每個接案人的平均評分
- 顯示三維度評分詳情
- 摘要顯示最新評論

**我發布的專案 > 結案後**
- 出現「評價接案人」表單
- 三個星級評分輸入框
- 質性評論文本區域

### 接案人(乙方)視圖

**我的工作與提案 > 結案後**
- 顯示委託人的評價概要
  - 平均評分
  - 三維度詳細評分
  - 最新評論摘要
- 出現「評價委託人」表單
- 三個星級評分輸入框
- 質性評論文本區域

---

## ✅ 資料驗證

所有評分必須在 **1 到 5 之間（包含）**，系統會自動驗證：
- 如果評分不在範圍內，會返回 400 錯誤
- 不允許重複評價同一個專案
- 只有完成的專案才能被評價

---

## 🔒 安全性考慮

- 每個評價只能提交一次（防止重複評價）
- 只有相關人士才能評價（確保權限檢查）
- 所有評價操作都需要認證

---

## 📝 資料庫表結構

### freelancer_ratings 表
```
id (主鍵)
freelancer_id (外鍵 -> users.id)
rated_by_id (外鍵 -> users.id)
project_id (外鍵 -> projects.id)
quality_rating (1-5)
efficiency_rating (1-5)
attitude_rating (1-5)
comment (文本)
created_at (時間戳)
```

### client_ratings 表
```
id (主鍵)
client_id (外鍵 -> users.id)
rated_by_id (外鍵 -> users.id)
project_id (外鍵 -> projects.id)
requirement_clarity_rating (1-5)
acceptance_difficulty_rating (1-5)
attitude_rating (1-5)
comment (文本)
created_at (時間戳)
```

---

## 🧪 測試評價系統

### 測試步驟

1. **創建測試帳號**
   - 註冊委託人帳號 (如: alice)
   - 註冊接案人帳號 (如: bob)

2. **發布專案**
   - 以 alice 身份發布一個專案

3. **提交提案**
   - 以 bob 身份對該專案提交提案

4. **接受提案**
   - 以 alice 身份接受 bob 的提案

5. **提交結案檔案**
   - 以 bob 身份上傳結案檔案

6. **審核結案**
   - 以 alice 身份審核並接受檔案（專案狀態變為 completed）

7. **提交評價**
   - 以 alice 身份評價 bob（接案人評價）
   - 以 bob 身份評價 alice（委託人評價）

8. **查看評價**
   - 查看對方的評價信息

---

## 🚀 命令啟動 Uvicorn

```bash
# 在專案目錄下
python -m uvicorn main:app --reload

# 或使用虛擬環境
.venv/Scripts/python.exe -m uvicorn main:app --reload
```

**訪問位置：** `http://127.0.0.1:8000`

**API 文檔：** `http://127.0.0.1:8000/docs`

---

## 📌 注意事項

1. **評價必須在專案完成後提交** - 系統會檢查專案狀態
2. **每個提案關係只能評價一次** - 防止重複評價
3. **評論是可選的** - 但建議提供有意義的反饋
4. **平均評分計算** - 系統自動計算所有評價的平均值
5. **評論保留時間** - 所有評論都會永久保存在系統中

---

祝您使用愉快！🎊
