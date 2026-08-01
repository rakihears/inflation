import re

with open(r"d:\Data\inflation\data\dashboard.html", "r", encoding="utf-8") as f:
    content = f.read()

m = re.search(r"<script>(.*?)</script>", content, re.DOTALL)
if m:
    js = m.group(1)
    # Check for unescaped backticks inside string templates
    # Simple check for odd number of backticks or template literal mismatch
    bt_count = js.count('`')
    print(f"Total backticks: {bt_count}")
    if bt_count % 2 != 0:
        print("WARNING: Odd number of backticks found!")
    else:
        print("Backtick parity check passed!")
