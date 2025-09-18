#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import asyncio
import aiohttp
import pandas as pd
import time
import logging
from urllib.parse import urlparse
import re
import sys
import argparse
from typing import Optional, Tuple, List
import html
from concurrent.futures import ThreadPoolExecutor
import gc
try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('url_processing.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class URLTitleFetcher:
    def __init__(self, max_concurrent=20, timeout=15, max_retries=2):
        # Windows限制，降低并发数
        self.max_concurrent = min(max_concurrent, 20)
        self.timeout = aiohttp.ClientTimeout(total=timeout, connect=5)
        self.semaphore = asyncio.Semaphore(self.max_concurrent)
        self.session = None
        self.max_retries = max_retries
        self.title_regex = re.compile(r'<title[^>]*>(.*?)</title>', re.IGNORECASE | re.DOTALL)

    async def __aenter__(self):
        # Windows优化的连接器设置（兼容性配置）
        connector = aiohttp.TCPConnector(
            limit=50,
            limit_per_host=10,
            enable_cleanup_closed=True,
            ttl_dns_cache=300,
            use_dns_cache=True
        )
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=self.timeout,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def clean_title(self, title: str) -> str:
        if not title:
            return ""
        title = html.unescape(title)
        title = re.sub(r'\s+', ' ', title.strip())
        title = title.replace('\n', ' ').replace('\r', ' ').replace('\t', ' ')
        return title[:500]

    def is_valid_url(self, url: str) -> bool:
        if not url or pd.isna(url) or str(url).strip() == '':
            return False
        try:
            result = urlparse(str(url).strip())
            return all([result.scheme, result.netloc])
        except:
            return False

    async def fetch_title_with_retry(self, url: str, row_index: int) -> Tuple[int, str, str]:
        for attempt in range(self.max_retries + 1):
            try:
                result = await self.fetch_title(url, row_index, attempt)
                return result
            except (asyncio.TimeoutError, aiohttp.ClientError) as e:
                if attempt == self.max_retries:
                    logger.error(f"Row {row_index}: Final attempt failed for {url}: {str(e)}")
                    return row_index, url, f"FAILED_AFTER_{self.max_retries}_RETRIES"
                await asyncio.sleep(0.1 * (2 ** attempt))
        return row_index, url, "UNEXPECTED_ERROR"

    async def fetch_title(self, url: str, row_index: int, attempt: int = 0) -> Tuple[int, str, str]:
        async with self.semaphore:
            if not self.is_valid_url(url):
                return row_index, url, ""

            if attempt == 0:
                logger.info(f"Row {row_index}: Processing URL: {url}")

            async with self.session.get(url, allow_redirects=True, max_redirects=5) as response:
                if response.status != 200:
                    logger.warning(f"Row {row_index}: HTTP {response.status} for {url}")
                    return row_index, url, f"HTTP_{response.status}"

                content_type = response.headers.get('content-type', '').lower()
                if 'text/html' not in content_type:
                    return row_index, url, "NON_HTML"

                content_length = response.headers.get('content-length')
                if content_length and int(content_length) > 10 * 1024 * 1024:
                    return row_index, url, "FILE_TOO_LARGE"

                html = await response.text(errors='ignore')

                if BeautifulSoup is None:
                    title_match = self.title_regex.search(html)
                    if title_match:
                        title = self.clean_title(title_match.group(1))
                        if title and len(title.strip()) > 0:
                            logger.info(f"Row {row_index}: SUCCESS - Title: {title[:100]}...")
                            return row_index, url, title

                title_start = html.find('<title')
                if title_start != -1:
                    title_end = html.find('</title>', title_start)
                    if title_end != -1:
                        title_tag_start = html.find('>', title_start) + 1
                        if title_tag_start > title_start:
                            title_content = html[title_tag_start:title_end]
                            title = self.clean_title(title_content)
                            if title and len(title.strip()) > 0:
                                logger.info(f"Row {row_index}: SUCCESS - Title: {title[:100]}...")
                                return row_index, url, title

                return row_index, url, "NO_TITLE_TAG"

async def process_csv_async(input_file: str, output_file: str, url_column: str = '网址', max_concurrent: int = 100, chunk_size: int = 1000, save_interval: int = 100):
    start_time = time.time()
    logger.info(f"Starting to process {input_file}")

    for encoding in ['utf-8', 'gbk', 'utf-8-sig']:
        try:
            df = pd.read_csv(input_file, encoding=encoding)
            logger.info(f"Successfully loaded CSV with {encoding} encoding")
            break
        except UnicodeDecodeError:
            continue
    else:
        df = pd.read_csv(input_file, encoding='utf-8', errors='ignore')
        logger.warning("Using fallback encoding with error ignoring")

    logger.info(f"Loaded CSV with {len(df)} rows")

    if url_column not in df.columns:
        logger.error(f"Column '{url_column}' not found. Available columns: {list(df.columns)}")
        if len(df.columns) >= 2:
            url_column = df.columns[1]
            logger.info(f"Using column '{url_column}' as URL column")
        else:
            raise ValueError("Could not identify URL column")

    df['网页标题'] = ""

    # 创建备份文件名
    backup_file = output_file.replace('.csv', '_backup.csv')
    temp_file = output_file.replace('.csv', '_temp.csv')

    # 初始保存
    try:
        df.to_csv(temp_file, index=False, encoding='utf-8-sig')
        logger.info(f"Initial save to {temp_file}")
    except:
        df.to_csv(temp_file, index=False, encoding='gbk')
        logger.info(f"Initial save to {temp_file} (GBK encoding)")

    # Windows系统限制并发数
    safe_concurrent = min(max_concurrent, 20)
    async with URLTitleFetcher(max_concurrent=safe_concurrent, timeout=20, max_retries=1) as fetcher:
        completed_count = 0
        batch_size = min(50, safe_concurrent * 2)
        last_save_count = 0

        for chunk_start in range(0, len(df), chunk_size):
            chunk_end = min(chunk_start + chunk_size, len(df))
            chunk_df = df.iloc[chunk_start:chunk_end]

            tasks = []
            for index, row in chunk_df.iterrows():
                url = row[url_column]
                if pd.notna(url) and str(url).strip():
                    task = fetcher.fetch_title_with_retry(url, index + 1)
                    tasks.append((index, task))

            logger.info(f"Processing chunk {chunk_start}-{chunk_end}: {len(tasks)} valid URLs")

            for i in range(0, len(tasks), batch_size):
                batch = tasks[i:i + batch_size]
                batch_tasks = [task for _, task in batch]
                batch_indices = [idx for idx, _ in batch]

                results = await asyncio.gather(*batch_tasks, return_exceptions=True)

                for idx, result in zip(batch_indices, results):
                    if isinstance(result, Exception):
                        logger.error(f"Task failed with exception: {result}")
                        df.loc[idx, '网页标题'] = "ERROR"
                    else:
                        row_index, url, title = result
                        df.loc[idx, '网页标题'] = title

                    completed_count += 1

                    # 定期保存进度
                    if completed_count - last_save_count >= save_interval:
                        try:
                            df.to_csv(temp_file, index=False, encoding='utf-8-sig')
                            # 创建备份
                            df.to_csv(backup_file, index=False, encoding='utf-8-sig')
                            last_save_count = completed_count
                            logger.info(f"Progress saved: {completed_count}/{len(df)} completed")
                        except Exception as save_error:
                            try:
                                df.to_csv(temp_file, index=False, encoding='gbk')
                                df.to_csv(backup_file, index=False, encoding='gbk')
                                last_save_count = completed_count
                                logger.info(f"Progress saved (GBK): {completed_count}/{len(df)} completed")
                            except Exception as fallback_error:
                                logger.warning(f"Failed to save progress: {fallback_error}")

                    if completed_count % 20 == 0:
                        elapsed = time.time() - start_time
                        rate = completed_count / elapsed
                        eta = (len(df) - completed_count) / rate if rate > 0 else 0
                        logger.info(f"Progress: {completed_count}/{len(df)} ({completed_count/len(df)*100:.1f}%) - Rate: {rate:.1f}/s - ETA: {eta:.0f}s")

                # 强制垃圾回收和等待
                gc.collect()
                await asyncio.sleep(0.1)

            if chunk_end < len(df):
                await asyncio.sleep(0.5)  # 延长等待时间

    # 最终保存
    try:
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        logger.info(f"Final results saved to {output_file}")

        # 删除临时文件
        import os
        try:
            if os.path.exists(temp_file):
                os.remove(temp_file)
            logger.info(f"Temporary file {temp_file} removed")
        except:
            logger.warning(f"Could not remove temporary file {temp_file}")

    except Exception as e:
        logger.warning(f"Failed to save final results with UTF-8, trying GBK: {e}")
        try:
            df.to_csv(output_file, index=False, encoding='gbk')
            logger.info(f"Final results saved to {output_file} (GBK encoding)")
        except Exception as final_error:
            logger.error(f"Failed to save final results: {final_error}")
            logger.info(f"Data is still available in backup file: {backup_file}")
            raise

    elapsed_time = time.time() - start_time
    valid_titles = df['网页标题'].notna() & (df['网页标题'] != "") & (~df['网页标题'].str.startswith(('HTTP_', 'ERROR', 'TIMEOUT', 'NO_TITLE')))
    success_count = valid_titles.sum()

    logger.info(f"Processing completed in {elapsed_time:.2f} seconds")
    logger.info(f"Total URLs processed: {len(df)}")
    logger.info(f"Successful title extractions: {success_count}")
    logger.info(f"Success rate: {success_count/len(df)*100:.1f}%")
    logger.info(f"Average rate: {len(df)/elapsed_time:.1f} URLs/second")

def main():
    parser = argparse.ArgumentParser(description='Fetch titles from URLs in CSV file')
    parser.add_argument('input_file', help='Inp'
                                           'ut CSV file path')
    parser.add_argument('-o', '--output', help='Output CSV file path (default: input_file_with_titles.csv)')
    parser.add_argument('-c', '--concurrent', type=int, default=20, help='Max concurrent connections (default: 20, Windows限制)')
    parser.add_argument('--url-column', default='网址', help='URL column name (default: 网址)')
    parser.add_argument('--chunk-size', type=int, default=1000, help='Chunk size for processing (default: 1000)')
    parser.add_argument('--save-interval', type=int, default=100, help='Save progress every N completed URLs (default: 100)')
    parser.add_argument('--timeout', type=int, default=20, help='Request timeout in seconds (default: 20)')

    args = parser.parse_args()

    if not args.output:
        base_name = args.input_file.rsplit('.', 1)[0]
        args.output = f"{base_name}_with_titles.csv"

    logger.info(f"Input: {args.input_file}")
    logger.info(f"Output: {args.output}")
    logger.info(f"Concurrent connections: {args.concurrent}")
    logger.info(f"Chunk size: {args.chunk_size}")

    try:
        # Python 3.7+ compatibility
        if hasattr(asyncio, 'run'):
            asyncio.run(process_csv_async(
                input_file=args.input_file,
                output_file=args.output,
                url_column=args.url_column,
                max_concurrent=args.concurrent,
                chunk_size=args.chunk_size,
                save_interval=args.save_interval
            ))
        else:
            # Python 3.6 fallback
            loop = asyncio.get_event_loop()
            loop.run_until_complete(process_csv_async(
                input_file=args.input_file,
                output_file=args.output,
                url_column=args.url_column,
                max_concurrent=args.concurrent,
                chunk_size=args.chunk_size,
                save_interval=args.save_interval
            ))
    except KeyboardInterrupt:
        logger.info("Process interrupted by user")
        logger.info(f"Progress has been saved to backup files. Check {args.output.replace('.csv', '_backup.csv')}")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.info(f"Progress may be available in backup files: {args.output.replace('.csv', '_backup.csv')}")
        raise

if __name__ == "__main__":
    main()