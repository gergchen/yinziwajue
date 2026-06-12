import sys
sys.stdout.reconfigure(encoding="utf-8")

path = r"d:\claude\yinziwajue\download_news_data.py"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

content = content.replace('symbol="all"', 'symbol="\u5168\u90e8"')

# Also fix column names to match actual API output
content = content.replace(
    'df.columns = ["code", "name", "title", "type", "date", "url"]',
    'df.columns = ["code", "name", "title", "type", "date", "url"]'
)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)
print("Fixed: symbol='all' -> symbol='\u5168\u90e8'")
