
# Fix run_all.py
with open('run_all.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix deprecated inplace usage
old_code = '    df.replace([np.inf, -np.inf], np.nan, inplace=True)'
new_code = '    df = df.replace([np.inf, -np.inf], np.nan)'
content = content.replace(old_code, new_code)

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed run_all.py')
