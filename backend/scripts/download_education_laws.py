"""
Download Education Laws from India Code

This script searches for 18 specific Acts on the India Code website (https://www.indiacode.nic.in/),
extracts the official English PDF download URL using Playwright (Firefox), and downloads each file.
Downloaded PDFs are saved in the 'education_laws' folder with sanitized filenames.
Metadata (Act title, year, filename, URL, timestamp) is recorded in 'metadata.json'.
"""

import os
import re
import sys
import json
import time
import asyncio
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple

import fitz  # PyMuPDF
import requests
from tqdm import tqdm
from playwright.async_api import async_playwright, Page, Browser, Playwright

# Configuration
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
TARGET_DIR = WORKSPACE_ROOT / "education_laws"
METADATA_FILE = TARGET_DIR / "metadata.json"

ACTS = [
    "Right of Children to Free and Compulsory Education Act, 2009",
    "University Grants Commission Act, 1956",
    "All India Council for Technical Education Act, 1987",
    "National Council for Teacher Education Act, 1993",
    "National Medical Commission Act, 2019",
    "National Commission for Indian System of Medicine Act, 2020",
    "National Commission for Homoeopathy Act, 2020",
    "Rights of Persons with Disabilities Act, 2016",
    "Protection of Children from Sexual Offences Act, 2012",
    "Juvenile Justice (Care and Protection of Children) Act, 2015",
    "Central Educational Institutions (Reservation in Admission) Act, 2006",
    "Central Educational Institutions (Reservation in Teachers' Cadre) Act, 2019",
    "Advocates Act, 1961",
    "Chartered Accountants Act, 1949",
    "Cost and Works Accountants Act, 1959",
    "Company Secretaries Act, 1980",
    "Information Technology Act, 2000",
    "Digital Personal Data Protection Act, 2023"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0"
}


def sanitize_filename(title: str) -> str:
    """Sanitize the Act title to create a clean, safe filename."""
    # Remove special characters except alphanumeric, spaces, and hyphens
    clean = re.sub(r'[^a-zA-Z0-9\s-]', '', title)
    # Replace spaces with underscores
    clean = clean.replace(' ', '_')
    # Replace multiple underscores with a single one
    clean = re.sub(r'_+', '_', clean)
    return clean.strip('_') + ".pdf"


def extract_year(title: str) -> str:
    """Extract a 4-digit year from the Act title."""
    match = re.search(r'\b(19\d\d|20\d\d)\b', title)
    return match.group(1) if match else ""


def verify_pdf(file_path: Path) -> Tuple[bool, str]:
    """Verify that the file is a valid PDF and not corrupted using PyMuPDF (fitz)."""
    if not file_path.exists():
        return False, "File does not exist"
    if file_path.stat().st_size == 0:
        return False, "File size is 0 bytes"
    try:
        doc = fitz.open(file_path)
        page_count = doc.page_count
        doc.close()
        if page_count > 0:
            return True, f"Verified ({page_count} pages)"
        return False, "PDF has 0 pages"
    except Exception as e:
        return False, f"Corrupted or invalid PDF: {str(e)}"


def get_clean_words(text: str) -> List[str]:
    """Extract clean search words from the Act title, ignoring common stop words."""
    stop_words = {"AND", "OF", "THE", "FOR", "IN", "TO", "FREE", "WITH", "FROM", "CARE", "ACT"}
    words = []
    for w in re.split(r'\s+', text):
        clean = re.sub(r'[^A-Z0-9]', '', w.upper())
        if clean and clean not in stop_words and len(clean) > 2:
            words.append(clean)
    return words


async def search_act(page: Page, title: str) -> None:
    """Navigate to India Code homepage and search for the Act by title."""
    await page.goto("https://www.indiacode.nic.in/", timeout=60000)
    await page.wait_for_load_state("networkidle")
    
    # Fill in the main search field
    await page.wait_for_selector("#tequery", timeout=20000)
    await page.fill("#tequery", title)
    await page.wait_for_timeout(500)
    
    # Submit search by pressing Enter
    await page.keyboard.press("Enter")
    await page.wait_for_url("**/simple-search*", timeout=30000)
    await page.wait_for_load_state("networkidle")


async def open_act(page: Page, title: str) -> Optional[str]:
    """
    Locate the first matching result in the search results table, click it,
    and return the page URL.
    """
    await page.wait_for_selector("table tr", timeout=30000)
    url = page.url
    pg_title = await page.title()
    print(f"  [DEBUG] Results Page URL: {url} | Title: {pg_title}")
    rows = await page.query_selector_all("table tr")
    print(f"  [DEBUG] Found {len(rows)} table rows.")
    if not rows or len(rows) <= 1:
        return None

    # Search for matching row using clean words checklist
    act_words = get_clean_words(title)
    target_link = None
    fallback_link = None

    # Row 0 is the table header (Enactment Date, Act Number, Short Title, View)
    for idx in range(1, len(rows)):
        cells = await rows[idx].query_selector_all("td")
        if len(cells) < 4:
            continue
        
        short_title = (await cells[2].inner_text()).strip()
        view_link = await cells[3].query_selector("a")
        if not view_link:
            continue
            
        href = await view_link.get_attribute("href")
        if not href:
            continue

        # Check match quality
        title_clean = re.sub(r'[^A-Z0-9]', '', short_title.upper())
        word_match = all(w in title_clean for w in act_words)
        
        if idx == 1:
            fallback_link = view_link  # Keep first row as fallback
            
        if word_match:
            target_link = view_link
            print(f"  [MATCH] Found matching result: '{short_title}' (Row {idx})")
            break

    # If no strict match, fallback to first row
    if not target_link and fallback_link:
        target_link = fallback_link
        print("  [FALLBACK] No strict word match. Using first search result.")

    if target_link:
        # Click the link and wait for navigation
        await target_link.click()
        await page.wait_for_url("**/handle/**", timeout=30000)
        await page.wait_for_load_state("networkidle")
        return page.url

    return None


async def get_pdf_url(page: Page) -> Optional[str]:
    """Extract the PDF download URL from the Act's detail page."""
    # Option 1: Search in meta tags (DSpace citation_pdf_url)
    meta_pdf = await page.query_selector("meta[name='citation_pdf_url']")
    if meta_pdf:
        raw_url = await meta_pdf.get_attribute("content")
        if raw_url:
            pdf_url = raw_url.replace("http://indiacode.nic.in", "https://www.indiacode.nic.in")
            return pdf_url

    # Option 2: Search page links for bitstream PDFs
    links = await page.query_selector_all("a")
    fallback_pdf = None
    for lnk in links:
        href = await lnk.get_attribute("href")
        if href and (".pdf" in href.lower() or "bitstream" in href.lower()):
            absolute_url = f"https://www.indiacode.nic.in{href}" if href.startswith('/') else href
            
            # Extract filename to identify language version
            filename = href.split('/')[-1]
            if filename.startswith('H'):  # Skip Hindi version if possible
                fallback_pdf = absolute_url
                continue
                
            return absolute_url

    return fallback_pdf


def download_pdf(session: requests.Session, url: str, dest_path: Path) -> bool:
    """Download the PDF using requests streaming and print a tqdm progress bar."""
    try:
        response = session.get(url, stream=True, timeout=60)
        response.raise_for_status()
        
        total_size = int(response.headers.get('content-length', 0))
        
        with open(dest_path, "wb") as f, tqdm(
            desc=f"  Downloading {dest_path.name}",
            total=total_size,
            unit='B',
            unit_scale=True,
            unit_divisor=1024,
            leave=False
        ) as bar:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    bar.update(len(chunk))
        return True
    except Exception as e:
        print(f"  [DOWNLOAD ERROR] {e}")
        if dest_path.exists():
            dest_path.unlink()
        return False


async def process_act(
    page: Page,
    session: requests.Session,
    act_title: str
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Search, locate, extract URL and download the PDF for a single Act.
    Returns: (Success status, PDF URL, Downloaded filename)
    """
    print(f"\nProcessing Act: {act_title}")
    
    # 1. Search for the Act
    try:
        await search_act(page, act_title)
    except Exception as e:
        print(f"  [ERROR] Failed during search: {e}")
        return False, None, None

    # 2. Open the matching result page
    try:
        act_url = await open_act(page, act_title)
        if not act_url:
            print("  [FAIL] No results found on search page.")
            return False, None, None
        print(f"  Opened detail page: {act_url}")
    except Exception as e:
        print(f"  [ERROR] Failed to open search result: {e}")
        return False, None, None

    # 3. Extract the PDF URL
    try:
        pdf_url = await get_pdf_url(page)
        if not pdf_url:
            print("  [FAIL] Could not find PDF download link on detail page.")
            return False, None, None
        print(f"  Found PDF Link: {pdf_url}")
    except Exception as e:
        print(f"  [ERROR] Failed to extract PDF URL: {e}")
        return False, None, None

    # 4. Download and Verify the PDF
    filename = sanitize_filename(act_title)
    dest_path = TARGET_DIR / filename
    
    # Download retry loop (up to 3 attempts)
    success = False
    for attempt in range(1, 4):
        print(f"  Download Attempt {attempt}/3...")
        if download_pdf(session, pdf_url, dest_path):
            is_ok, msg = verify_pdf(dest_path)
            if is_ok:
                print(f"  [SUCCESS] {msg}")
                success = True
                break
            else:
                print(f"  [FAIL] Verification failed: {msg}")
                if dest_path.exists():
                    dest_path.unlink()
        time.sleep(2)
        
    if success:
        return True, pdf_url, filename
    else:
        return False, pdf_url, None


def load_metadata() -> Dict[str, Dict]:
    """Load existing metadata.json if it exists."""
    if METADATA_FILE.exists():
        try:
            with open(METADATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_metadata(metadata: Dict[str, Dict]) -> None:
    """Save the metadata to metadata.json."""
    try:
        with open(METADATA_FILE, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[METADATA ERROR] Failed to write metadata.json: {e}")


async def main_flow():
    # Make sure target directory exists
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    
    metadata = load_metadata()
    downloaded_acts = []
    failed_acts = []
    
    session = requests.Session()
    session.headers.update(HEADERS)
    
    async with async_playwright() as p:
        print("Launching Firefox browser...")
        browser = await p.firefox.launch(headless=True)
        # Bypassing generic headless browser restrictions
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0",
            viewport={"width": 1280, "height": 800}
        )
        page = await context.new_page()
        
        # Iterating over the list of Acts
        for act in ACTS:
            filename = sanitize_filename(act)
            dest_path = TARGET_DIR / filename
            
            # Skip if file already exists and is verified
            if dest_path.exists():
                is_valid, msg = verify_pdf(dest_path)
                if is_valid:
                    print(f"\nSkipping '{act}' - already downloaded and verified ({msg}).")
                    downloaded_acts.append(act)
                    # Add back to metadata if missing
                    if act not in metadata:
                        metadata[act] = {
                            "act_name": act,
                            "year": extract_year(act),
                            "filename": filename,
                            "download_url": metadata.get(act, {}).get("download_url", "Unknown (Existing)"),
                            "timestamp": datetime.now().isoformat()
                        }
                    continue
            
            # Process download
            success, pdf_url, saved_filename = await process_act(page, session, act)
            
            if success:
                downloaded_acts.append(act)
                metadata[act] = {
                    "act_name": act,
                    "year": extract_year(act),
                    "filename": saved_filename,
                    "download_url": pdf_url,
                    "timestamp": datetime.now().isoformat()
                }
                # Progressively save metadata
                save_metadata(metadata)
            else:
                failed_acts.append(act)
                
        await browser.close()
        
    # Print Summary Table
    print("\n" + "=" * 50)
    print("DOWNLOAD SUMMARY")
    print("=" * 50)
    print(f"Total Acts Processed: {len(ACTS)}")
    print(f"Successfully Downloaded/Verified: {len(downloaded_acts)}")
    print(f"Failed: {len(failed_acts)}")
    print("=" * 50)
    
    if downloaded_acts:
        print("\nDownloaded Files:")
        for idx, act in enumerate(downloaded_acts, 1):
            fn = metadata.get(act, {}).get("filename", "")
            print(f"  {idx}. {act} -> {fn}")
            
    if failed_acts:
        print("\nFailures:")
        for idx, act in enumerate(failed_acts, 1):
            print(f"  {idx}. {act}")
    print("=" * 50)


def main():
    # Force output encoding to UTF-8 to prevent console print errors on Windows
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    
    asyncio.run(main_flow())


if __name__ == "__main__":
    main()
