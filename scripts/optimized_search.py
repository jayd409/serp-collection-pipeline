#!/usr/bin/env python3
"""
Google Search Collection Script - Production Version
- Saves CSV, JSON, and raw HTML
- Batch saving every N queries
- Automatic resume from last completed
- WebSearcher-compatible SERP storage
"""

import pandas as pd
import json
import time
from pathlib import Path
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import glob
import hashlib

def setup_chrome(headless=True):
    """Setup Chrome with stealth settings"""
    chrome_options = Options()
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.page_load_strategy = 'normal'
    
    if headless:
        chrome_options.add_argument('--headless=new')
    
    service = Service('/usr/local/bin/chromedriver')
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    driver.execute_cdp_cmd('Network.setUserAgentOverride', {
        "userAgent": 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    })
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    
    return driver

def save_html(html, output_dir, query_index):
    """Save individual HTML file"""
    if not html:
        return None
    
    html_dir = output_dir / 'html'
    html_dir.mkdir(exist_ok=True)
    
    html_file = html_dir / f'query_{query_index:06d}.html'
    with open(html_file, 'w', encoding='utf-8') as f:
        f.write(html)
    
    return html_file

def save_serp_jsonl(html, query, search_url, output_dir, query_index):
    """Save SERP in WebSearcher-compatible JSONL format"""
    if not html:
        return None
    
    serp_data = {
        'query': query,
        'rank': query_index,
        'page': 0,
        'timestamp': int(time.time()),
        'date': datetime.now().isoformat(),
        'url': search_url,
        'html': html,
        'serp_id': hashlib.md5(f"{query}_{query_index}".encode()).hexdigest()[:16]
    }
    
    serps_file = output_dir / 'serps.jsonl'
    with open(serps_file, 'a', encoding='utf-8') as f:
        f.write(json.dumps(serp_data, ensure_ascii=False) + '\n')
    
    return serps_file

def extract_result(container, rank):
    """Extract structured data from result container"""
    result = {
        'rank': rank,
        'title': None,
        'url': None,
        'displayed_url': None,
        'domain': None,
        'snippet': None,
        'full_text': None,
        'result_type': 'organic',
        'has_snippet': False,
        'snippet_length': 0,
    }
    
    try:
        result['full_text'] = container.text.strip() if container.text else None
        
        # Extract title - try multiple approaches
        try:
            h3 = container.find_element(By.TAG_NAME, 'h3')
            result['title'] = h3.text.strip() if h3.text else None
        except:
            # Try alternative title selectors
            try:
                title_elem = container.find_element(By.CSS_SELECTOR, '[role="heading"]')
                result['title'] = title_elem.text.strip() if title_elem.text else None
            except:
                pass
        
        # Extract URL
        try:
            link = container.find_element(By.TAG_NAME, 'a')
            url = link.get_attribute('href')
            if url and url.startswith('http'):
                result['url'] = url
                try:
                    from urllib.parse import urlparse
                    result['domain'] = urlparse(url).netloc
                except:
                    pass
        except:
            pass
        
        # Extract displayed URL/cite
        try:
            cite = container.find_element(By.TAG_NAME, 'cite')
            result['displayed_url'] = cite.text.strip() if cite.text else None
        except:
            try:
                cite = container.find_element(By.CSS_SELECTOR, 'span[style*="green"]')
                result['displayed_url'] = cite.text.strip() if cite.text else None
            except:
                pass
        
        # Extract snippet - comprehensive search
        snippet_selectors = [
            'div.VwiC3b',
            'div.lyLwlc', 
            'span.aCOpRe',
            'div.s',
            'div.BNeawe.s3v9rd',
            'div[data-content-feature="1"]',
            'div.lEBKkf',
            'span.st',
            'div.IsZvec',
            'div[data-sncf]',
            'div.kb0PBd',
            'span[jsname]',
        ]
        
        snippets = []
        for selector in snippet_selectors:
            try:
                elements = container.find_elements(By.CSS_SELECTOR, selector)
                for elem in elements:
                    text = elem.text.strip()
                    # Must be meaningful text (not just whitespace)
                    if text and len(text) > 20 and not text.startswith('http'):
                        snippets.append(text)
            except:
                continue
        
        if snippets:
            # Use the longest meaningful snippet
            result['snippet'] = max(snippets, key=len)
            result['has_snippet'] = True
            result['snippet_length'] = len(result['snippet'])
        
        # Fallback: use full_text if no snippet found
        if not result['snippet'] and result['full_text']:
            text_lines = [line.strip() for line in result['full_text'].split('\n') if line.strip()]
            # Remove title from full text to get snippet
            if len(text_lines) > 1:
                snippet_parts = []
                for line in text_lines[1:]:  # Skip first line (title)
                    if line and len(line) > 10 and not line.startswith('http'):
                        snippet_parts.append(line)
                    if len(' '.join(snippet_parts)) > 200:  # Enough text
                        break
                
                if snippet_parts:
                    result['snippet'] = ' '.join(snippet_parts)[:500]
                    result['snippet_length'] = len(result['snippet'])
    
    except Exception:
        pass
    
    return result

def search_query(driver, query, max_results=15):
    """Execute search and return HTML + parsed results"""
    results = []
    metadata = {
        'query': query,
        'search_url': None,
        'featured_snippet_present': False,
        'knowledge_panel_present': False,
        'timestamp': datetime.now().isoformat()
    }
    
    try:
        driver.get('https://www.google.com')
        search_box = WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.NAME, 'q'))
        )
        search_box.clear()
        search_box.send_keys(query)
        search_box.submit()
        time.sleep(3)
        
        # Capture raw HTML
        raw_html = driver.page_source
        
        if '/sorry/' in driver.current_url:
            return None, None, 'blocked', metadata
        
        metadata['search_url'] = driver.current_url
        
        # Check for featured snippet
        try:
            featured = driver.find_elements(By.CSS_SELECTOR, 'div.kp-blk, div[data-attrid="FeaturedSnippet"]')
            if featured:
                metadata['featured_snippet_present'] = True
                featured_result = {
                    'rank': 0,
                    'title': 'Featured Snippet',
                    'result_type': 'featured_snippet',
                    'full_text': featured[0].text,
                    'snippet': featured[0].text,
                    'snippet_length': len(featured[0].text),
                    'has_snippet': True,
                    'query': query,
                    'timestamp': metadata['timestamp']
                }
                results.append(featured_result)
        except:
            pass
        
        # Check for knowledge panel
        try:
            knowledge = driver.find_elements(By.CSS_SELECTOR, 'div.kp-wholepage')
            if knowledge:
                metadata['knowledge_panel_present'] = True
        except:
            pass
        
        # Find result containers - try ALL possible selectors
        result_containers = []
        selectors_to_try = [
            'div.g',
            'div.MjjYud', 
            'div[data-sokoban-container]',
            'div.Gx5Zad',
            'div.kvH3mc',
            'div[jscontroller]',
            '#search div.g',
            '#rso > div',
            'div[data-hveid]',
        ]
        
        for selector in selectors_to_try:
            try:
                containers = driver.find_elements(By.CSS_SELECTOR, selector)
                # Filter to only containers that have both h3 and a link
                valid_containers = []
                for container in containers:
                    try:
                        has_h3 = len(container.find_elements(By.TAG_NAME, 'h3')) > 0
                        has_link = len(container.find_elements(By.TAG_NAME, 'a')) > 0
                        if has_h3 and has_link:
                            valid_containers.append(container)
                    except:
                        continue
                
                if len(valid_containers) >= 3:  # Need at least 3 valid results
                    result_containers = valid_containers
                    break
            except:
                continue
        
        if not result_containers:
            return raw_html, [], 'no_results', metadata
        
        # Parse results
        rank_offset = 1 if metadata['featured_snippet_present'] else 0
        
        for idx, container in enumerate(result_containers[:max_results]):
            try:
                result_data = extract_result(container, idx + rank_offset + 1)
                result_data['query'] = query
                result_data['timestamp'] = metadata['timestamp']
                
                if result_data['title'] or result_data['url'] or \
                   (result_data['full_text'] and len(result_data['full_text']) > 30):
                    results.append(result_data)
            except:
                continue
        
        return raw_html, results, 'success', metadata
        
    except TimeoutException:
        return None, None, 'timeout', metadata
    except Exception as e:
        return None, None, str(e), metadata

def save_batch(results, output_dir, batch_num):
    """Save batch results as JSON and CSV"""
    if not results:
        return None, None
    
    # Save JSON
    json_file = output_dir / f'batch_{batch_num:03d}.json'
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    # Save CSV
    df = pd.DataFrame(results)
    csv_file = output_dir / f'batch_{batch_num:03d}.csv'
    df.to_csv(csv_file, index=False, encoding='utf-8')
    
    return json_file, csv_file

def save_final_results(all_results, output_dir):
    """Save combined final results as JSON and CSV"""
    if not all_results:
        return None, None
    
    # Save JSON
    json_file = output_dir / 'final_results.json'
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    
    # Save CSV
    df = pd.DataFrame(all_results)
    csv_file = output_dir / 'final_results.csv'
    df.to_csv(csv_file, index=False, encoding='utf-8')
    
    return json_file, csv_file

def get_last_completed_index(output_dir):
    """Get last completed query index for resume"""
    serps_file = output_dir / 'serps.jsonl'
    if not serps_file.exists():
        return 0
    
    last_index = 0
    with open(serps_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                data = json.loads(line)
                last_index = max(last_index, data.get('rank', 0))
            except:
                continue
    
    return last_index

def load_existing_results(output_dir):
    """Load existing results from batch files for resume"""
    all_results = []
    batch_files = sorted(output_dir.glob('batch_*.json'))
    
    for batch_file in batch_files:
        try:
            with open(batch_file, 'r', encoding='utf-8') as f:
                batch_data = json.load(f)
                if isinstance(batch_data, list):
                    all_results.extend(batch_data)
        except:
            continue
    
    return all_results

def main():
    # ===== CONFIGURATION =====
    INPUT_CSV = "data/search_arena_user_messages_filtered_20251123_1617.csv"
    OUTPUT_DIR = Path("data/search_results")
    MAX_QUERIES = None  # None = all queries, or set number for testing
    DELAY = 3  # Seconds between searches
    HEADLESS = True  # Run browser in background
    SAVE_INTERVAL = 100  # Save batch every N queries
    
    # ===== SETUP =====
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / 'html').mkdir(exist_ok=True)
    
    print(f"{'='*70}")
    print("Google Search Collection Script")
    print(f"{'='*70}\n")
    
    # Load queries
    print("Loading queries...")
    df = pd.read_csv(INPUT_CSV)
    queries = df['query'].tolist()
    if MAX_QUERIES:
        queries = queries[:MAX_QUERIES]
    
    total_queries = len(queries)
    print(f"Total queries to process: {total_queries}")
    
    # Check for resume
    last_completed = get_last_completed_index(OUTPUT_DIR)
    if last_completed > 0:
        print(f"⚠️  Resuming from query {last_completed + 1}")
        all_results = load_existing_results(OUTPUT_DIR)
        print(f"Loaded {len(all_results)} existing results")
    else:
        print("Starting fresh collection")
        all_results = []
    
    print()
    
    # Initialize Chrome
    print("Starting Chrome...")
    driver = setup_chrome(headless=HEADLESS)
    print("Chrome ready!\n")
    
    # ===== TRACKING =====
    batch_results = []
    current_batch_num = (last_completed // SAVE_INTERVAL) + 1
    stats = {
        'successful': 0,
        'failed': 0,
        'blocked': 0,
        'no_results': 0,
        'featured_snippets': 0,
        'knowledge_panels': 0,
        'htmls_saved': 0
    }
    start_time = time.time()
    
    print(f"{'='*70}")
    print("Starting collection...")
    print(f"{'='*70}\n")
    
    # ===== MAIN COLLECTION LOOP =====
    try:
        for i in range(last_completed, total_queries):
            query_index = i + 1
            query = queries[i]
            
            print(f"[{query_index}/{total_queries}] {query[:55]}...", end=' ')
            
            # Execute search
            raw_html, results, status, metadata = search_query(driver, query, max_results=15)
            
            if status == 'success':
                # Save HTML in multiple formats
                if raw_html:
                    save_html(raw_html, OUTPUT_DIR, query_index)
                    save_serp_jsonl(raw_html, query, metadata['search_url'], OUTPUT_DIR, query_index)
                    stats['htmls_saved'] += 1
                
                num_results = len(results)
                avg_snippet = sum(r.get('snippet_length', 0) for r in results) / num_results if num_results > 0 else 0
                print(f"✓ {num_results} results ({avg_snippet:.0f} chars) + HTML")
                
                all_results.extend(results)
                batch_results.extend(results)
                stats['successful'] += 1
                
                if metadata['featured_snippet_present']:
                    stats['featured_snippets'] += 1
                if metadata['knowledge_panel_present']:
                    stats['knowledge_panels'] += 1
            
            elif status == 'blocked':
                print("✗ BLOCKED - Pausing 30s")
                stats['blocked'] += 1
                time.sleep(30)
            
            elif status == 'no_results':
                if raw_html:
                    save_html(raw_html, OUTPUT_DIR, query_index)
                    save_serp_jsonl(raw_html, query, metadata.get('search_url', ''), OUTPUT_DIR, query_index)
                    stats['htmls_saved'] += 1
                print("⚠ No results + HTML")
                stats['no_results'] += 1
            
            else:
                print(f"✗ Error: {status}")
                stats['failed'] += 1
            
            # Save batch at intervals
            if (query_index % SAVE_INTERVAL == 0) and batch_results:
                save_batch(batch_results, OUTPUT_DIR, current_batch_num)
                print(f"  💾 Batch {current_batch_num} saved ({len(batch_results)} results)\n")
                batch_results = []
                current_batch_num += 1
            
            # Progress report
            if query_index % 25 == 0:
                elapsed = time.time() - start_time
                processed = query_index - last_completed
                rate = processed / elapsed * 60 if elapsed > 0 else 0
                remaining = total_queries - query_index
                eta = remaining / rate if rate > 0 else 0
                
                print(f"\n  📊 Progress: {query_index}/{total_queries} ({query_index/total_queries*100:.1f}%)")
                print(f"      Success: {stats['successful']} | Blocked: {stats['blocked']} | Failed: {stats['failed']}")
                print(f"      Rate: {rate:.1f} q/min | ETA: {eta:.1f} min\n")
            
            time.sleep(DELAY)
    
    except KeyboardInterrupt:
        print("\n\n⚠️  INTERRUPTED - Saving progress...")
    except Exception as e:
        print(f"\n\n❌ ERROR: {e} - Saving progress...")
    
    # ===== CLEANUP & SAVE =====
    # Save final batch
    if batch_results:
        save_batch(batch_results, OUTPUT_DIR, current_batch_num)
        print(f"💾 Final batch {current_batch_num} saved")
    
    driver.quit()
    print("Browser closed.\n")
    
    # Save combined results
    if all_results:
        json_file, csv_file = save_final_results(all_results, OUTPUT_DIR)
        
        elapsed = time.time() - start_time
        total_snippets = sum(1 for r in all_results if r.get('snippet'))
        avg_snippet = sum(r.get('snippet_length', 0) for r in all_results) / len(all_results) if all_results else 0
        
        print(f"{'='*70}")
        print("✅ COLLECTION COMPLETE!")
        print(f"{'='*70}")
        print(f"Processed: {len(all_results)} results from {stats['successful']} queries")
        print(f"Blocked: {stats['blocked']} | Failed: {stats['failed']}")
        print(f"\nQuality:")
        print(f"  Results with snippets: {total_snippets} ({total_snippets/len(all_results)*100:.1f}%)")
        print(f"  Avg snippet length: {avg_snippet:.0f} chars")
        print(f"  Featured snippets: {stats['featured_snippets']}")
        print(f"  HTML files saved: {stats['htmls_saved']}")
        print(f"\nPerformance:")
        print(f"  Time: {elapsed/60:.1f} min ({elapsed/3600:.2f} hours)")
        print(f"  Rate: {stats['successful']/elapsed*60:.1f} q/min" if elapsed > 0 else "")
        print(f"\n📁 Output:")
        print(f"  CSV: {csv_file}")
        print(f"  JSON: {json_file}")
        print(f"  HTMLs: {OUTPUT_DIR}/html/")
        print(f"  SERPs (JSONL): {OUTPUT_DIR}/serps.jsonl")
        print(f"\n💡 To resume: Just run this script again!")
        print(f"{'='*70}\n")
    else:
        print("⚠️  No results to save")

if __name__ == '__main__':
    main()