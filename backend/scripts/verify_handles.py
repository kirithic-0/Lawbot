import requests
import re

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# Dictionary of candidate handles (DSpace sequential IDs or Year+ActNo formats)
CANDIDATES = {
    "RTE Act, 2009": ["2086"],
    "NCTE Act, 1993": ["199373", "1993"],
    "UGC Act, 1956": ["1547", "195603"],
    "AICTE Act, 1987": ["1589", "198752"],
    "NMC Act, 2019": ["15316", "201930"],
    "NCISM Act, 2020": ["202014", "15438"],
    "NCH Act, 2020": ["202015", "15439"],
    "Advocates Act, 1961": ["196125", "1657"],
    "Chartered Accountants Act, 1949": ["194938", "1698"],
    "Cost Accountants Act, 1959": ["195923", "1665"],
    "Company Secretaries Act, 1980": ["198056", "1720"],
    "Rights of Persons with Disabilities Act, 2016": ["201649", "15077"],
    "POCSO Act, 2012": ["201232", "2115"],
    "Juvenile Justice Act, 2015": ["2157", "201602"],
    "CEI Reservation Act, 2006": ["2006", "200705", "2077"],
    "IT Act, 2000": ["200021", "1999"],
    "DPDP Act, 2023": ["20346", "202322"],
}

def verify_handle(handle_id):
    url = f"https://www.indiacode.nic.in/handle/123456789/{handle_id}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            return None
        
        # Check title in HTML
        title_match = re.search(r"<title>India Code:\s*(.*?)</title>", response.text, re.IGNORECASE)
        title = title_match.group(1).strip() if title_match else 'No title'
        
        # If title matches common error pages
        if "The specified URL is inaccessible" in response.text or "inaccessible" in title:
            return None
            
        # Extract direct PDF URL
        pdf_match = re.search(r'<meta\s+name="citation_pdf_url"\s+content="([^"]+)"', response.text, re.IGNORECASE)
        pdf_url = pdf_match.group(1).replace("http://indiacode.nic.in", "https://www.indiacode.nic.in") if pdf_match else None
        
        return {
            "title": title,
            "pdf_url": pdf_url,
            "handle": handle_id
        }
    except Exception:
        return None

def main():
    print("Verifying candidate handles on India Code...")
    verified_acts = {}
    
    for name, handles in CANDIDATES.items():
        print(f"\nChecking candidates for: {name}...")
        found = False
        for h in handles:
            result = verify_handle(h)
            if result:
                print(f"  [SUCCESS] Handle: {result['handle']} | Title: {result['title']}")
                print(f"            PDF: {result['pdf_url']}")
                verified_acts[name] = result
                found = True
                break
        if not found:
            print(f"  [FAILED] No candidate handles worked for: {name}")

    print("\n=== VERIFIED LIST FOR DOWNLOADS ===")
    for k, v in verified_acts.items():
        print(f"'{k}': {{'handle': '{v['handle']}', 'pdf_url': '{v['pdf_url']}', 'title': '{v['title']}'}},")

if __name__ == "__main__":
    main()
