import sys
sys.path.insert(0, r'd:\claude\yinziwajue')
sys.stdout.reconfigure(encoding='utf-8')

# 查找RegimeDetector
import os
for root, dirs, files in os.walk(r'd:\claude\yinziwajue'):
    for f in files:
        if f.endswith('.py'):
            path = os.path.join(root, f)
            with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                content = fh.read()
                if 'class RegimeDetector' in content or 'def detect_regime' in content:
                    print(f"Found in: {path}")
                    # 打印类定义
                    lines = content.split('\n')
                    in_class = False
                    for i, line in enumerate(lines):
                        if 'class RegimeDetector' in line or 'def detect_regime' in line:
                            in_class = True
                            start = i
                        if in_class and i > start + 50:
                            break
                        if in_class:
                            print(f"  {i+1}: {line}")
