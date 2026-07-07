import concurrent.futures
import requests
import re

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def check_handle(handle_id):
    url = f"https://www.indiacode.nic.in/handle/123456789/{handle_id}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        if response.status_code != 200:
            return None
        
        # Check title in HTML
        title_match = re.search(r"<title>India Code:\s*(.*?)</title>", response.text, re.IGNORECASE)
        if title_match:
            title = title_match.group(1).strip()
            # If it's one of the target acts, extract the PDF download link
            title_upper = title.upper()
            if any(term in title_upper for term in ["BHARATIYA NYAYA", "BHARATIYA NAGARIK", "BHARATIYA SAKSHYA", "CONSTITUTION OF INDIA"]):
                # Search for the PDF link in the HTML
                pdf_match = re.search(r'href="(/bitstream/123456789/\d+/\d+/.*?\.pdf)"', response.text, re.IGNORECASE)
                pdf_url = f"https://www.indiacode.nic.in{pdf_match.group(1)}" if pdf_match else "No PDF found"
                return {
                    "handle_id": handle_id,
                    "title": title,
                    "pdf_url": pdf_url
                }
        return None
    except Exception:
        return None

def main():
    print("Sweeping India Code handles to locate official criminal reform acts...")
    
    # We will search handles around 21000 to 22000 in chunks
    results = []
    # Let's search handles in the range 21100 to 21600 as they are most likely
    start_handle = 21100
    end_handle = 21600
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        futures = {executor.submit(check_handle, hid): hid for hid in range(start_handle, end_handle)}
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            if res:
                print(f"[FOUND] Handle: {res['handle_id']} | Title: {res['title']} | PDF: {res['pdf_url']}")
                results.append(res)
                
    print("\nSweep completed.")

if __name__ == "__main__":
    main()
