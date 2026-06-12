import sys
sys.stdout.reconfigure(encoding="utf-8")

path = r"d:\claude\yinziwajue\tests\test_news_factors.py"
with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# Fix test data: use Chinese keywords
content = content.replace(
    '"002749: shareholder reduction plan", "300001: contract award"',
    '"002749:关于股东减持计划公告", "300001:关于中标公告"'
)
content = content.replace(
    '"300001: contract award"',
    '"300001:关于中标公告"'
)
content = content.replace(
    '"002749: shareholder reduction plan"',
    '"002749:关于股东减持计划公告"'
)
content = content.replace(
    '"300001: performance pre-increase"',
    '"300001:2026年半年度业绩预增公告"'
)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)
print("Test data fixed with Chinese keywords")
