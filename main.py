from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException
import requests
from bs4 import BeautifulSoup
import lxml
import json
from time import sleep
from logging import getLogger, FileHandler, StreamHandler, Formatter
from datetime import datetime
import markdownify
import yaml
import os
import shutil


TARGET = "unclestocknotes"
PAID = True


def setup_logging():
    """設置 logging 配置，記錄到文件並同時輸出到控制台"""
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # 使用時間戳作為 log 文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(log_dir, f"scrape_{timestamp}.log")
    
    # 創建格式器
    formatter = Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    # 創建文件處理器
    file_handler = FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel("INFO")
    file_handler.setFormatter(formatter)
    
    # 創建控制台處理器
    console_handler = StreamHandler()
    console_handler.setLevel("INFO")
    console_handler.setFormatter(formatter)
    
    # 配置 root logger
    root_logger = getLogger()
    root_logger.setLevel("DEBUG")
    root_logger.handlers = []  # 清除現有處理器
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    
    logger = getLogger(__name__)
    logger.info(f"Logging initialized. Log file: {log_file}")
    return logger, log_file


logger = getLogger(__name__)


def selenium_login():
    driver = webdriver.Chrome()
    driver.get("https://substack.com/sign-in")
    input("After you have logged in and see your account, press Enter here to continue...")
    logger.info("Continuing with scraping...")
    return driver


def pagination_scrape(url):
    offset = 0
    batch_size = 12
    result = []
    logger.info("開始獲取文章 url 列表")
    while True:
        request_url = f"{url}?sort=new&search=&limit={batch_size}&offset={offset}"
        resp = requests.get(request_url)
        resp.encoding = 'utf-8'
        resp_json = resp.json()
        result.extend(resp_json)
        for post in resp_json:
            logger.debug(f"  {post['title']} (ID: {post['id']}, Slug: {post['slug']})")
        sleep(1)
        if len(resp_json) < batch_size:
            break
        offset += batch_size

    return result


def get_page_content(page, driver=None, max_retries=3, retry_delay=2):
    """
    獲取頁面內容，帶重試機制
    
    Args:
        page: 文章數據字典
        driver: Selenium driver（可選）
        max_retries: 最大重試次數
        retry_delay: 重試間隔（秒）
    
    Returns:
        包含 YAML front matter 和 Markdown 內容的字串
    """
    title = page["title"]
    url = page["canonical_url"]
    post_date = page["post_date"]
    tags = [tag["name"] for tag in page["postTags"]]
    id = page["id"]

    metadata = {
        "title": title,
        "url": url,
        "post_date": post_date,
        "tags": tags
    }
    yaml_front_matter = f"---\n{yaml.dump(metadata, allow_unicode=True)}---\n"
    
    for attempt in range(1, max_retries + 1):
        try:
            if driver:
                logger.info(f"嘗試獲取內容 (第 {attempt}/{max_retries} 次): {title}")
                driver.get(url)
                
                # 等待頁面加載，使用 WebDriverWait 等待特定元素出現
                try:
                    # 等待 available-content div 出現，最多等待 10 秒
                    wait = WebDriverWait(driver, 10)
                    wait.until(EC.presence_of_element_located((By.CLASS_NAME, "available-content")))
                    logger.debug(f"頁面元素已加載: {title}")
                except TimeoutException:
                    logger.warning(f"等待頁面元素超時 (第 {attempt}/{max_retries} 次): {title}")
                    if attempt < max_retries:
                        sleep(retry_delay * attempt)  # 遞增等待時間
                        continue
                    else:
                        logger.error(f"無法獲取頁面元素: {title}")
                
                # 額外等待一下確保內容完全渲染
                sleep(2)
                soup = BeautifulSoup(driver.page_source, "lxml")
            else:
                resp = requests.get(url)
                resp.encoding = 'utf-8'
                soup = BeautifulSoup(resp.content, "lxml")

            body = soup.find("div", class_="available-content")
            
            # 檢查內容是否有效
            if body is None:
                logger.warning(f"未找到 available-content div (第 {attempt}/{max_retries} 次): {title}")
                if attempt < max_retries:
                    sleep(retry_delay * attempt)
                    continue
                else:
                    logger.error(f"無法找到文章內容: {title}, URL: {url}")
                    return yaml_front_matter + "**錯誤：無法獲取文章內容**\n"
            
            html_content = str(body)
            
            # 檢查內容是否為空或只有 "None"
            if not html_content or html_content.strip() in ["None", "null", ""]:
                logger.warning(f"文章內容為空 (第 {attempt}/{max_retries} 次): {title}")
                if attempt < max_retries:
                    sleep(retry_delay * attempt)
                    continue
                else:
                    logger.error(f"文章內容始終為空: {title}, URL: {url}")
                    return yaml_front_matter + "**錯誤：文章內容為空**\n"
            
            markdown_content = markdownify.markdownify(
                html_content, heading_style="ATX")
            
            # 檢查轉換後的 markdown 是否有效
            if not markdown_content or markdown_content.strip() in ["None", "null", ""]:
                logger.warning(f"Markdown 轉換結果為空 (第 {attempt}/{max_retries} 次): {title}")
                if attempt < max_retries:
                    sleep(retry_delay * attempt)
                    continue
                else:
                    logger.error(f"Markdown 轉換失敗: {title}, URL: {url}")
                    return yaml_front_matter + "**錯誤：Markdown 轉換失敗**\n"
            
            logger.info(f"成功獲取內容: {title}")
            return yaml_front_matter + markdown_content
            
        except Exception as e:
            logger.error(f"獲取內容時發生錯誤 (第 {attempt}/{max_retries} 次): {title}, 錯誤: {str(e)}")
            if attempt < max_retries:
                sleep(retry_delay * attempt)
                continue
            else:
                logger.error(f"重試 {max_retries} 次後仍失敗: {title}, URL: {url}")
                return yaml_front_matter + f"**錯誤：獲取內容失敗 - {str(e)}**\n"
    
    # 如果所有重試都失敗
    logger.error(f"所有重試都失敗: {title}, URL: {url}")
    return yaml_front_matter + "**錯誤：無法獲取文章內容（已重試所有次數）**\n"


def load_page_resource(file_path):
    with open(file_path, "r") as file:
        return json.load(file)


def get_existing_post_ids(archived_dir, new_dir):
    """從 archived 和 new 資料夾中獲取已存在的文章 ID"""
    existing_ids = set()
    
    def extract_post_id(filename):
        """從檔案名稱中提取文章 ID，支援新格式 {slug}_{id}.md 和舊格式 {tag}_{slug}_{id}.md"""
        if not filename.endswith('.md'):
            return None
        try:
            # 移除 .md 副檔名
            name_without_ext = filename[:-3]
            parts = name_without_ext.split("_")
            # 新格式: {slug}_{id}，id 是最後一個部分
            # 舊格式: {tag}_{slug}_{id}，id 也是最後一個部分
            if len(parts) >= 2:
                post_id = int(parts[-1])  # 取最後一個部分作為 ID
                return post_id
        except (ValueError, IndexError):
            pass
        return None
    
    # 從 archived 資料夾讀取（遞迴搜尋年份子資料夾）
    if os.path.exists(archived_dir):
        for item in os.listdir(archived_dir):
            item_path = os.path.join(archived_dir, item)
            
            if os.path.isdir(item_path):
                # 如果是資料夾（年份資料夾），遞迴搜尋
                for f in os.listdir(item_path):
                    file_path = os.path.join(item_path, f)
                    if os.path.isfile(file_path):
                        post_id = extract_post_id(f)
                        if post_id is not None:
                            existing_ids.add(post_id)
            elif os.path.isfile(item_path):
                # 如果是檔案（舊格式，直接在 archived 根目錄）
                post_id = extract_post_id(item)
                if post_id is not None:
                    existing_ids.add(post_id)
    
    # 從 new 資料夾讀取
    if os.path.exists(new_dir):
        for f in os.listdir(new_dir):
            file_path = os.path.join(new_dir, f)
            if os.path.isfile(file_path):
                post_id = extract_post_id(f)
                if post_id is not None:
                    existing_ids.add(post_id)
    
    return existing_ids


def extract_year_from_file(filepath):
    """從檔案的 YAML front matter 中提取年份"""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
            
        # 檢查是否有 YAML front matter
        if not content.startswith("---"):
            return None
        
        # 提取 YAML front matter
        parts = content.split("---", 2)
        if len(parts) < 3:
            return None
        
        yaml_content = parts[1].strip()
        metadata = yaml.safe_load(yaml_content)
        
        if metadata and "post_date" in metadata:
            post_date = metadata["post_date"]
            # post_date 可能是字串格式，如 "2024-01-15" 或 datetime 物件
            if isinstance(post_date, str):
                # 嘗試解析日期字串
                try:
                    # 支援多種日期格式
                    date_obj = datetime.strptime(post_date.split()[0], "%Y-%m-%d")
                    return date_obj.year
                except (ValueError, AttributeError):
                    # 如果解析失敗，嘗試直接提取年份
                    if len(post_date) >= 4:
                        try:
                            return int(post_date[:4])
                        except ValueError:
                            pass
            elif isinstance(post_date, datetime):
                return post_date.year
        
    except Exception as e:
        logger.debug(f"無法從檔案提取年份: {filepath}, 錯誤: {str(e)}")
    
    return None


def move_new_to_archived(new_dir, archived_dir, logger):
    """將 new 資料夾中的檔案移動到 archived 資料夾，並按年份分類"""
    if not os.path.exists(new_dir):
        logger.info(f"new 資料夾不存在，跳過移動步驟: {new_dir}")
        return 0
    
    # 確保 archived 資料夾存在
    if not os.path.exists(archived_dir):
        os.makedirs(archived_dir)
        logger.info(f"創建 archived 資料夾: {archived_dir}")
    
    moved_count = 0
    files = [f for f in os.listdir(new_dir) if os.path.isfile(os.path.join(new_dir, f)) and f.endswith('.md')]
    
    year_stats = {}  # 統計每個年份的檔案數量
    
    for filename in files:
        src = os.path.join(new_dir, filename)
        
        # 從檔案中提取年份
        year = extract_year_from_file(src)
        
        if year is None:
            # 如果無法提取年份，使用當前年份作為預設值
            year = datetime.now().year
            logger.warning(f"無法從檔案提取年份，使用預設年份 {year}: {filename}")
        
        # 建立年份子資料夾
        year_dir = os.path.join(archived_dir, str(year))
        if not os.path.exists(year_dir):
            os.makedirs(year_dir)
            logger.debug(f"創建年份資料夾: {year_dir}")
        
        dst = os.path.join(year_dir, filename)
        
        # 如果目標檔案已存在，先刪除（避免覆蓋問題）
        if os.path.exists(dst):
            os.remove(dst)
            logger.debug(f"刪除已存在的檔案: {dst}")
        
        shutil.move(src, dst)
        moved_count += 1
        
        # 統計年份
        if year not in year_stats:
            year_stats[year] = 0
        year_stats[year] += 1
    
    if moved_count > 0:
        logger.info(f"已將 {moved_count} 個檔案從 new 移動到 archived")
        for year, count in sorted(year_stats.items()):
            logger.info(f"  {year} 年: {count} 個檔案")
    else:
        logger.info("new 資料夾中沒有檔案需要移動")
    
    return moved_count


def main():
    # 設置 logging
    logger, log_file = setup_logging()
    
    # 記錄開始時間
    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"開始執行爬蟲任務 - {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"目標: {TARGET}")
    logger.info("=" * 60)
    
    # 設定輸出路徑
    output_base = "output"
    target_dir = os.path.join(output_base, TARGET)
    new_dir = os.path.join(target_dir, "new")
    archived_dir = os.path.join(target_dir, "archived")
    
    # 確保必要的資料夾存在
    if not os.path.exists(output_base):
        os.makedirs(output_base)
        logger.info(f"創建輸出根目錄: {output_base}")
    
    if not os.path.exists(target_dir):
        os.makedirs(target_dir)
        logger.info(f"創建目標目錄: {target_dir}")
    
    if not os.path.exists(new_dir):
        os.makedirs(new_dir)
        logger.info(f"創建 new 資料夾: {new_dir}")
    
    if not os.path.exists(archived_dir):
        os.makedirs(archived_dir)
        logger.info(f"創建 archived 資料夾: {archived_dir}")
    
    # 步驟 1: 將 new 資料夾中的檔案移動到 archived
    logger.info("-" * 60)
    logger.info("步驟 1: 移動上次執行結果到 archived...")
    moved_count = move_new_to_archived(new_dir, archived_dir, logger)
    logger.info("-" * 60)
    
    # 獲取已存在的文章 ID（從 archived 和 new 兩個資料夾）
    existing_post_ids = get_existing_post_ids(archived_dir, new_dir)
    logger.info(f"已存在的文章數量: {len(existing_post_ids)}")
    
    logger.info(f"付費內容模式: {PAID}")
    if PAID:
        logger.info("使用 Selenium 登入以獲取付費內容...")
        driver = selenium_login()
        logger.info("Selenium driver 初始化完成，已登入")
    else:
        logger.info("使用 requests 方式獲取公開內容（無需登入）")
        driver = None
        
    page_resource = load_page_resource("page_resource.json")
    base_url = page_resource[TARGET]["base_url"]
    new_posts = []
    
    logger.info("開始抓取所有文章...")
    resp = pagination_scrape(base_url)
    logger.info(f"共有 {len(resp)} 篇文章")
    
    new_count = 0
    for post in resp:
        id = post["id"]
        slug = post["slug"]
        
        if id in existing_post_ids:
            continue
        
        logger.info(f"新文章: {post['title']} (ID: {id}, Slug: {slug})")
        content = get_page_content(post, driver)
        new_posts.append({
            "title": post["title"],
            "id": id,
            "slug": slug,
            "url": post.get("canonical_url", "")
        })
        new_count += 1
        
        # 將新檔案寫入 new 資料夾
        filename = f"{slug}_{id}.md"
        filepath = os.path.join(new_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
    
    logger.info(f"本次新增 {new_count} 篇文章")
    
    # 記錄結束時間和總結
    end_time = datetime.now()
    duration = end_time - start_time
    
    logger.info("=" * 60)
    logger.info(f"任務完成 - {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"總執行時間: {duration}")
    logger.info(f"本次新增文章數量: {len(new_posts)}")
    logger.info("-" * 60)
    
    if new_posts:
        logger.info("新增文章列表:")
        for i, post in enumerate(new_posts, 1):
            logger.info(f"  {i}. {post['title']}")
            logger.info(f"     ID: {post['id']}, URL: {post['url']}")
    else:
        logger.info("本次沒有新增文章")
    
    logger.info("=" * 60)
    logger.info(f"Log 檔案位置: {log_file}")


if __name__ == "__main__":
    main()
