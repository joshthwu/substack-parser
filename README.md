# Substack Parser

一個用於爬取 Substack 文章並轉換為 Markdown 格式的 Python 工具。

## 功能特點

- 📰 自動爬取 Substack 文章列表
- 📝 將文章轉換為 Markdown 格式（包含 YAML front matter）
- 🔐 支持付費內容（需登入）和公開內容
- 🔄 智能重試機制，確保內容完整抓取
- 📊 詳細的日誌記錄，追蹤每次執行
- 🚫 自動跳過已存在的文章，避免重複下載

## 需求

- Python >= 3.12
- [uv](https://github.com/astral-sh/uv) (用於依賴管理)
- Chrome 瀏覽器（用於付費內容爬取）

## 安裝

1. 克隆此倉庫：
```bash
git clone <repository-url>
cd substack-parser
```

2. 使用 uv 安裝依賴：
```bash
uv sync
```

## 配置

### 1. 配置目標 Substack 出版物

編輯 `page_resource.json` 文件，添加你要爬取的 Substack 出版物信息：

```json
{
    "your-publication-name": {
        "title": "Your Publication",
        "base_url": "https://your-publication.substack.com/api/v1/archive",
        "tags": [
            {
                "name": "tag-name",
                "id": "tag-id"
            }
        ]
    }
}
```

### 2. 設置目標和模式

在 `main.py` 中修改以下變量：

```python
TARGET = "your-publication-name"  # 對應 page_resource.json 中的 key
PAID = True  # True: 使用 Selenium 登入（付費內容）
            # False: 使用 requests（僅公開內容）
```

## 使用方法

### 爬取付費內容（需要登入）

1. 確保 `PAID = True`
2. 運行程序：
```bash
uv run main.py
```
3. 程序會自動打開 Chrome 瀏覽器，請手動登入你的 Substack 帳號
4. 登入完成後，在終端按 Enter 繼續

### 爬取公開內容（無需登入）

1. 設置 `PAID = False`
2. 運行程序：
```bash
uv run main.py
```

## 輸出

- **文章文件**：保存在 `{TARGET}/` 目錄下，文件名格式為 `{tag-name}_{slug}_{id}.md`
- **日誌文件**：保存在 `logs/` 目錄下，文件名包含時間戳

## 文件結構

```
substack-parser/
├── main.py                 # 主程序
├── page_resource.json      # 配置文件
├── pyproject.toml          # 項目配置
├── logs/                   # 日誌目錄
└── {TARGET}/               # 輸出目錄（文章 Markdown 文件）
```

## 日誌

每次運行都會生成詳細的日誌，記錄：
- 執行時間
- 處理的標籤和文章數量
- 新增的文章列表
- 錯誤和重試信息

日誌文件保存在 `logs/` 目錄，文件名格式：`scrape_YYYYMMDD_HHMMSS.log`

## 注意事項

- 請遵守 Substack 的使用條款和 robots.txt
- 建議在爬取時適當設置延遲，避免對服務器造成壓力
- 付費內容需要有效的訂閱帳號
- 確保 Chrome 瀏覽器和 ChromeDriver 版本匹配

## 依賴

- `beautifulsoup4` - HTML 解析
- `lxml` - XML/HTML 解析器
- `markdownify` - HTML 轉 Markdown
- `pyyaml` - YAML 處理
- `requests` - HTTP 請求
- `selenium` - 瀏覽器自動化

## 授權

[在此添加授權信息]


