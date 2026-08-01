import re

with open(r"d:\Data\inflation\data\dashboard.html", "r", encoding="utf-8") as f:
    content = f.read()

# Extract script blocks
scripts = re.findall(r"<script>(.*?)</script>", content, re.DOTALL)
print(f"Found {len(scripts)} script blocks.")

# Check for nested backticks or obvious JS syntax issues in script blocks
for i, script in enumerate(scripts):
    lines = script.split('\n')
    # Try basic python exec/ast or node check if node available, or simple regex checks
    print(f"Script block {i+1}: {len(lines)} lines.")

print("HTML file loaded successfully without encoding issues.")
