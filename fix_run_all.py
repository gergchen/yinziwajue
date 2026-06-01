import os

with open('run_all.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix encoding issues
content = content.replace('\u2713', '[Y]')

# Add matplotlib backend
if 'matplotlib.use' not in content:
    content = 'import matplotlib\nmatplotlib.use("Agg")\n' + content

# Save graph to file
old_plot_code = '            fg.plot_graph()'
new_plot_code = '            graph_path = os.path.join(REPORT_DIR, "factor_graph.png")\n            fg.plot_graph(save_path=graph_path)\n            print(f"  [Y] Graph saved: {graph_path}")'
content = content.replace(old_plot_code, new_plot_code)

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed run_all.py')
