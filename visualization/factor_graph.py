import pandas as pd
import numpy as np
import networkx as nx
import matplotlib.pyplot as plt


class FactorGraph:

    def __init__(self, factor_df: pd.DataFrame):
        self.factor_df = factor_df
        self.corr_matrix = factor_df.corr()
        self.G = None

    def build_graph(self, ic_dict=None, corr_threshold=0.5):
        G = nx.Graph()
        for f in self.factor_df.columns:
            size = ic_dict[f] * 100 if ic_dict else 50
            G.add_node(f, size=size)
        for i, f1 in enumerate(self.factor_df.columns):
            for j, f2 in enumerate(self.factor_df.columns):
                if j <= i:
                    continue
                corr = self.corr_matrix.loc[f1, f2]
                if abs(corr) >= corr_threshold:
                    G.add_edge(f1, f2, weight=corr)
        self.G = G

    def plot_graph(self, save_path=None):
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
            return None
