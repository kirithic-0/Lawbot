import os
import requests
import fitz  # PyMuPDF

# Define files, URLs, and basic expected text to check correctness
LAW_DOCUMENTS = {
    "Constitution.pdf": {
        "url": "https://legislative.gov.in/sites/default/files/COI.pdf",
        "expected_keywords": ["CONSTITUTION", "INDIA", "WE, THE PEOPLE"]
    },
    "BNS_2023.pdf": {
        "url": "https://www.mha.gov.in/sites/default/files/2024-05/BharatiyaNyayaSanhita2023_251223.pdf",
        "expected_keywords": ["BHARATIYA NYAYA SANHITA", "ACT"]
    },
    "BNSS_2023.pdf": {
        "url": "https://www.mha.gov.in/sites/default/files/2024-05/BharatiyaNagarikSurakshaSanhita2023_251223.pdf",
        "expected_keywords": ["BHARATIYA NAGARIK SURAKSHA SANHITA", "CODE"]
    },
    "BSA_2023.pdf": {
        "url": "https://www.mha.gov.in/sites/default/files/2024-05/BharatiyaSakshyaAdhiniyam2023_251223.pdf",
        "expected_keywords": ["BHARATIYA SAKSHYA ADHINIYAM", "EVIDENCE"]
    }
}

# Target directory path (root/data/raw)
TARGET_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "raw"))

def download_file(url, dest_path):
    """Download a file streaming it to save memory."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    response = requests.get(url, headers=headers, stream=True, timeout=60)
    response.raise_for_status()
    
    with open(dest_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

def verify_pdf(file_path, expected_keywords):
    """Verify PDF using PyMuPDF (fitz) to check pages and text content."""
    try:
        doc = fitz.open(file_path)
        page_count = doc.page_count
        if page_count == 0:
            return False, "File has 0 pages (possibly corrupted)"
        
        # Extract text from first 2 pages
        sample_text = ""
        for i in range(min(2, page_count)):
            sample_text += doc[i].get_text()
            
        sample_text_upper = sample_text.upper()
        
        # Check if any keyword matches
        matched_keywords = [kw for kw in expected_keywords if kw in sample_text_upper]
        
        if not matched_keywords:
            return False, f"PDF text does not contain expected terms (matched: {matched_keywords}). Sample: {sample_text[:150]}"
        
        return True, f"Verified. Pages: {page_count}, Matched Keywords: {matched_keywords}"
    except Exception as e:
        return False, f"PDF check failed: {str(e)}"

def main():
    os.makedirs(TARGET_DIR, exist_ok=True)
    print(f"Target directory for downloads: {TARGET_DIR}\n")
    
    for filename, info in LAW_DOCUMENTS.items():
        dest_path = os.path.join(TARGET_DIR, filename)
        url = info["url"]
        
        # Download
        print(f"[{filename}] Downloading from {url}...")
        try:
            download_file(url, dest_path)
            size_mb = os.path.getsize(dest_path) / (1024 * 1024)
            print(f"[{filename}] Saved ({size_mb:.2f} MB).")
        except Exception as e:
            print(f"[{filename}] Download FAILED: {e}\n")
            continue
            
        # Verify
        print(f"[{filename}] Verifying contents...")
        is_ok, msg = verify_pdf(dest_path, info["expected_keywords"])
        if is_ok:
            print(f"[{filename}] SUCCESS: {msg}\n")
        else:
            print(f"[{filename}] ERROR: {msg}\n")

if __name__ == "__main__":
    main()
