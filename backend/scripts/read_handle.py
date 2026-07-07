import requests
import re

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def inspect_handle(handle_id):
    url = f"https://www.indiacode.nic.in/handle/123456789/{handle_id}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        return
        
    title_match = re.search(r"<title>India Code:\s*(.*?)</title>", response.text, re.IGNORECASE)
    title = title_match.group(1).strip() if title_match else 'No title'
    print(f"Handle {handle_id}: {title}")
    
    if any(term in title.upper() for term in ["SAKSHYA", "EVIDENCE"]):
        print("  Links:")
        links = re.findall(r'href="([^"]+)"', response.text)
        for link in links:
            if "bitstream" in link or "pdf" in link.lower():
                print(f"    - {link}")

def main():
    print("Sweeping handles 21410 to 21435...")
    for hid in range(21410, 21435):
        inspect_handle(hid)

if __name__ == "__main__":
    main()
