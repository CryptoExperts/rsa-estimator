import matplotlib.pyplot as plt
import seaborn as sns


def plot_accuracy_alpha(df, target_df, config, savefig=False):
    target = target_df.loc[config.num_digits]["alpha"]
    df = df.loc[config.num_digits]
    diff = df["alpha"] - target

    fig, ax = plt.subplots()
    sns.histplot(diff, ax=ax)

    ax.set_title(f"Difference between the alpha of each candidates and the target alpha , {config.num_digits} digits, {df.shape[0]} datapoints")

    if savefig:
        path_savefig_folder = config.path_figures / f"{config.num_digits}"
        path_savefig_folder.mkdir(exist_ok=True)
        plt.savefig(path_savefig_folder / "accuracy_prediction.png")
        plt.close(fig)
    else:
        plt.show()
