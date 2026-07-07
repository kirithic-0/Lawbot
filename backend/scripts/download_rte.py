import os
import re
import requests
import fitz  # PyMuPDF

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# The target page URL provided by the user
PAGE_URL = "https://www.indiacode.nic.in/handle/123456789/2086?view_type=search&col=123456789/1362"
TARGET_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "raw"))
OUTPUT_FILENAME = "RTE_Act_2009.pdf"

def main():
    os.makedirs(TARGET_DIR, exist_ok=True)
    print(f"1. Fetching act page metadata: {PAGE_URL}")
    
    try:
        response = requests.get(PAGE_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
    except Exception as e:
        print(f"Error fetching page: {e}")
        return

    # Extract the citation_pdf_url meta tag content
    pdf_match = re.search(r'<meta\s+name="citation_pdf_url"\s+content="([^"]+)"', response.text, re.IGNORECASE)
    if not pdf_match:
        print("Could not find citation_pdf_url meta tag on the page.")
        return

    raw_pdf_url = pdf_match.group(1)
    # Standardize HTTP to HTTPS and point to www.indiacode.nic.in
    pdf_url = raw_pdf_url.replace("http://indiacode.nic.in", "https://www.indiacode.nic.in")
    
    print(f"2. Extracted direct PDF URL: {pdf_url}")
    dest_path = os.path.join(TARGET_DIR, OUTPUT_FILENAME)
    
    print(f"3. Downloading PDF to: {dest_path}")
    try:
        # Download streaming chunks
        with requests.get(pdf_url, headers=HEADERS, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(dest_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
        size_mb = os.path.getsize(dest_path) / (1024 * 1024)
        print(f"Download complete ({size_mb:.2f} MB).")
    except Exception as e:
        print(f"Error downloading PDF: {e}")
        return

    # Verification
    print("4. Verifying PDF integrity with PyMuPDF...")
    try:
        doc = fitz.open(dest_path)
        print(f"SUCCESS: Valid PDF verified.")
        print(f"  - Document Title: {doc.metadata.get('title') or 'N/A'}")
        print(f"  - Page Count: {doc.page_count}")
        
        # Print a snippet of the first page to verify contents
        first_page_text = doc[0].get_text()
        print("\n=== First Page Sample Text ===")
        print(first_page_text[:400].strip())
        print("==============================\n")
        doc.close()
    except Exception as e:
        print(f"Verification FAILED: {e}")

if __name__ == "__main__":
    main()
