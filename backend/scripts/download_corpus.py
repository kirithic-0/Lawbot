import os
import re
import requests
from urllib.parse import quote_plus
import fitz  # PyMuPDF

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

GROUPS = {
    "1_School_Education": [
        "Right of Children to Free and Compulsory Education Act, 2009",
        "National Council for Teacher Education Act, 1993",
        "National Council of Educational Research and Training Act, 2025"
    ],
    "2_Higher_Education": [
        "University Grants Commission Act, 1956",
        "All India Council for Technical Education Act, 1987",
        "National Medical Commission Act, 2019",
        "National Commission for Indian System of Medicine Act, 2020",
        "National Commission for Homoeopathy Act, 2020"
    ],
    "3_Professional_Education": [
        "Advocates Act, 1961",
        "Chartered Accountants Act, 1949",
        "Cost and Works Accountants Act, 1959",
        "Company Secretaries Act, 1980"
    ],
    "4_Inclusion_Student_Rights": [
        "Rights of Persons with Disabilities Act, 2016",
        "Protection of Children from Sexual Offences Act, 2012",
        "Juvenile Justice (Care and Protection of Children) Act, 2015"
    ],
    "5_Reservation_Equality": [
        "Central Educational Institutions (Reservation in Admission) Act, 2006"
    ],
    "6_Digital_Education": [
        "Information Technology Act, 2000",
        "Digital Personal Data Protection Act, 2023"
    ]
}

TARGET_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "raw"))

def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).replace(" ", "_")

def search_india_code(query):
    search_url = f"https://www.indiacode.nic.in/simple-search?query={quote_plus(query)}"
    try:
        response = requests.get(search_url, headers=HEADERS, timeout=20)
        if response.status_code != 200:
            print(f"    [DEBUG] Search page returned status {response.status_code}")
            return []
        handles = re.findall(r'/handle/123456789/(\d+)', response.text)
        seen = set()
        unique_handles = [h for h in handles if not (h in seen or seen.add(h))]
        print(f"    [DEBUG] Found raw handles in search HTML: {unique_handles[:10]}")
        return unique_handles
    except Exception as e:
        print(f"    [DEBUG] Search request failed: {e}")
        return []

def get_act_details(handle_id):
    url = f"https://www.indiacode.nic.in/handle/123456789/{handle_id}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=20)
        if response.status_code != 200:
            return None
        
        title_match = re.search(r"<title>India Code:\s*(.*?)</title>", response.text, re.IGNORECASE)
        title = title_match.group(1).strip() if title_match else 'No Title'
        
        if "The specified URL is inaccessible" in response.text or "inaccessible" in title.lower():
            return None
            
        pdf_match = re.search(r'<meta\s+name="citation_pdf_url"\s+content="([^"]+)"', response.text, re.IGNORECASE)
        pdf_url = None
        if pdf_match:
            pdf_url = pdf_match.group(1).replace("http://indiacode.nic.in", "https://www.indiacode.nic.in")
            
        return {
            "title": title,
            "pdf_url": pdf_url,
            "handle": handle_id
        }
    except Exception:
        return None

def verify_pdf(file_path):
    try:
        doc = fitz.open(file_path)
        page_count = doc.page_count
        doc.close()
        return page_count > 0
    except Exception:
        return False

def main():
    print("Initializing Core Education Law Corpus Downloader...")
    
    for group_name, acts in GROUPS.items():
        group_dir = os.path.join(TARGET_ROOT, group_name)
        os.makedirs(group_dir, exist_ok=True)
        print(f"\n==========================================")
        print(f"Processing Group: {group_name}")
        print(f"==========================================")
        
        for act in acts:
            print(f"\nAct: {act}")
            search_query = act.replace(",", "")
            
            print(f"  Searching India Code for '{search_query}'...")
            handles = search_india_code(search_query)
            if not handles:
                print("  [FAIL] No handles returned in search results.")
                continue
                
            print(f"  Found {len(handles)} search result handles. Resolving...")
            
            success = False
            # Check top 8 handles to see if they match
            for handle_id in handles[:8]:
                details = get_act_details(handle_id)
                if not details:
                    print(f"    [DEBUG] Handle {handle_id} returned no details (or 404/inaccessible).")
                    continue
                
                title = details["title"]
                pdf_url = details["pdf_url"]
                
                # Check matching criteria
                match_words = [w.upper() for w in search_query.split() if len(w) > 3 and w.upper() not in ["COUNCIL", "NATIONAL", "CENTRAL", "RIGHTS", "RIGHT", "COMMISSION", "OF", "THE", "AND", "FOR"]]
                title_upper = title.upper()
                
                word_matches = [w in title_upper for w in match_words]
                is_match = all(word_matches) or (act.split(",")[0].upper() in title_upper)
                
                print(f"    [DEBUG] Handle {handle_id} title: '{title}'")
                print(f"            Match words check: {list(zip(match_words, word_matches))}")
                print(f"            is_match: {is_match} | pdf_url: {pdf_url}")
                
                if is_match and pdf_url:
                    print(f"  [MATCH] Found: '{title}' on handle {handle_id}")
                    print(f"          PDF Link: {pdf_url}")
                    
                    filename = sanitize_filename(act) + ".pdf"
                    dest_path = os.path.join(group_dir, filename)
                    
                    print(f"          Downloading PDF to {dest_path}...")
                    try:
                        with requests.get(pdf_url, headers=HEADERS, stream=True, timeout=60) as r:
                            r.raise_for_status()
                            with open(dest_path, "wb") as f:
                                for chunk in r.iter_content(chunk_size=8192):
                                    if chunk:
                                        f.write(chunk)
                        
                        if verify_pdf(dest_path):
                            size_mb = os.path.getsize(dest_path) / (1024 * 1024)
                            print(f"          [SUCCESS] PDF downloaded and verified successfully ({size_mb:.2f} MB).")
                            success = True
                            break
                        else:
                            print("          [FAIL] Downloaded file is corrupted or not a valid PDF.")
                            os.remove(dest_path)
                    except Exception as e:
                        print(f"          [ERROR] Download failed: {e}")
                        if os.path.exists(dest_path):
                            os.remove(dest_path)
                else:
                    if not pdf_url:
                        print(f"    [DEBUG] Handle {handle_id} matched but has NO PDF URL.")
            
            if not success:
                print(f"  [FAIL] Could not download/verify PDF for: {act}")

if __name__ == "__main__":
    main()
