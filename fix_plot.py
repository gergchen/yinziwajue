# 1. Update visualization/factor_graph.py to save to file
with open('visualization/factor_graph.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add save_graph method
old_code = '''    def plot_graph(self):
        if self.G is None:
            raise ValueError('Graph not built. Run build_graph first.')
        pos = nx.spring_layout(self.G, k=0.5)
        sizes = [self.G.nodes[n]['size'] * 10 for n in self.G.nodes]
        weights = [abs(self.G.edges[e]['weight']) * 2 for e in self.G.edges]
        plt.figure(figsize=(12, 8))
        nx.draw_networkx_nodes(self.G, pos, node_size=sizes, node_color='skyblue')
        nx.draw_networkx_edges(self.G, pos, width=weights, alpha=0.7)
        nx.draw_networkx_labels(self.G, pos, font_size=10)
        plt.title('Factor Correlation Graph')
        plt.axis('off')
        plt.show()'''

new_code = '''    def plot_graph(self, save_path=None):
        if self.G is None:
            raise ValueError('Graph not built. Run build_graph first.')
        pos = nx.spring_layout(self.G, k=0.5)
        sizes = [self.G.nodes[n]['size'] * 10 for n in self.G.nodes]
        weights = [abs(self.G.edges[e]['weight']) * 2 for e in self.G.edges]
        plt.figure(figsize=(12, 8))
        nx.draw_networkx_nodes(self.G, pos, node_size=sizes, node_color='skyblue')
        nx.draw_networkx_edges(self.G, pos, width=weights, alpha=0.7)
        nx.draw_networkx_labels(self.G, pos, font_size=10)
        plt.title('Factor Correlation Graph')
        plt.axis('off')
        if save_path:
            plt.savefig(save_path, bbox_inches='tight')
            plt.close()
            return save_path
        else:
            plt.show()
            return None'''

content = content.replace(old_code, new_code)

with open('visualization/factor_graph.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Updated visualization/factor_graph.py')

# 2. Update run_all.py to save graph
with open('run_all.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for line in lines:
    if 'fg.plot_graph()' in line:
        new_lines.append('            graph_path = os.path.join(REPORT_DIR, "factor_graph.png")\n')
        new_lines.append('            fg.plot_graph(save_path=graph_path)\n')
        new_lines.append('            print(f"  \u2192 \u56e0\u5b50\u5173\u7cfb\u56fe\u5df2\u4fdd\u5b58: {graph_path}")\n')
    else:
        new_lines.append(line)

with open('run_all.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Updated run_all.py')
