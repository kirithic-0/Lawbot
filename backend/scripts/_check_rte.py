import sys, sqlite3
sys.stdout.reconfigure(encoding='utf-8')
conn = sqlite3.connect('rag_storage.db')
c = conn.cursor()

print("=== RTE Sections in DB ===")
c.execute("SELECT section, section_title, LENGTH(text) as tlen FROM rag_parent_nodes WHERE act LIKE '%FREE%COMPULSORY%' ORDER BY section")
for r in c.fetchall():
    print(f"  Sec {r[0]:4s} | len={r[2]:5d} | {r[1][:70]}")

print()
print("=== RTE Section 16 full text ===")
c.execute("SELECT section_title, text FROM rag_parent_nodes WHERE act LIKE '%FREE%COMPULSORY%' AND section='16'")
row = c.fetchone()
if row:
    print("Title:", row[0])
    print("Text:", row[1])
else:
    print("SECTION 16 NOT FOUND IN DB")

conn.close()
