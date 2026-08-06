import matplotlib.pyplot as plt
import seaborn as sns


def plot_lognorm_loginf(config, df, savefig=False):
    fig, ax = plt.subplots()
    sns.scatterplot(df, x="opt_lognorm", y="opt_loginf", ax=ax)
    ax.set_title(f"True Loginf vs Lognorm, {config.num_digits} digits, {df.shape[0]} datapoints")
    if savefig:
        path_savefig_folder = config.path_figures / f"{config.num_digits}"
        print(path_savefig_folder.resolve())
        path_savefig_folder.mkdir(exist_ok=True)
        plt.savefig(path_savefig_folder / "plot_lognorm_loginf.png")
        plt.close(fig)
    else:
        plt.show()



def plot_prediction(config, df, savefig=False):
    fig, ax = plt.subplots()
    sns.scatterplot(df, x="predicted_alpha", y="opt_exp_alpha", color="green", ax=ax)
    xmin = min(df["predicted_alpha"].min(), df["opt_exp_alpha"].min())
    xmax = max(df["predicted_alpha"].max(), df["opt_exp_alpha"].max())
    ax.plot([xmin, xmax], [xmin, xmax], color="red", linestyle="-", linewidth=1)
    ax.set_title(f"Prediction alpha of Cado vs prediction of our estimator , {config.num_digits} digits, {df.shape[0]} datapoints")

    if savefig:
        path_savefig_folder = config.path_figures / f"{config.num_digits}"
        path_savefig_folder.mkdir(exist_ok=True)
        plt.savefig(path_savefig_folder / "accuracy_prediction.png")
        plt.close(fig)
    else:
        plt.show()
