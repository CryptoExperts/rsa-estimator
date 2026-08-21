import seaborn as sns
import matplotlib.pyplot as plt



PALETTE = [
    "#fd961e",
    "#95989b",
    "#59f8e8",
    "#941c2f",
    "#03191e",
]

def set_plot_style():
    sns.set_theme(
        context="notebook",
        style="whitegrid",
        palette=PALETTE,
        font="sans-serif",
        font_scale=1.1,
        rc={
            "figure.figsize": (8, 5),
            "figure.dpi": 120,
            "axes.spines.top": False,
            "axes.spines.right": False,
            # "axes.titleweight": "bold",
            "axes.titlesize": 14,
            "axes.labelsize": 11,
            "legend.frameon": False,
        },
    )
