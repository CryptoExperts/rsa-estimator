import logging

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from scipy.stats import genpareto

LOGGER = logging.getLogger(__name__)


def best_rolling_mean_and_std(vector):
    size = len(vector)
    width_window = min(10, size)
    start, stop = 0, width_window
    best_start, best_mean, best_variance = 0, float(np.mean(vector[:width_window])), np.inf
    while stop <= size:
        window = vector[start:stop]
        mean = sum(window) / width_window
        variance = sum([(x - mean) ** 2 for x in window])
        if variance < best_variance:
            best_variance = variance
            best_mean = mean
            best_start = start
        stop += 1
        start += 1
    best_idx = min(best_start + width_window // 2, size - 1)
    LOGGER.debug(
        f"Found a plateau in the GPD parameters: from idx {best_start} to idx {best_start + width_window}. The lowest variance obtained is {best_variance}"
    )
    return best_idx, best_mean, best_variance


class TooFewExceedancesError(Exception):
    pass


def fit_gpd(serie, tail_frac=0.1):
    """Fit a GPD distribution on the left tail of the serie. The limit of the tail is given by tail_frac"""
    # Extract the leaft tail
    u = float(serie.quantile(tail_frac))
    tail = serie[serie < u]
    y = (u - tail).to_numpy()  # positive excesses

    # Snity checks
    m = int(y.size)
    if m < 20:
        LOGGER.debug(f"Too few exceedances for frac = {tail_frac}: {m}")
        raise TooFewExceedancesError(f"Too few exceedances ({m})")

    # Fit GPD with loc fixed at 0 (recommended for threshold excess modeling)
    shape, loc, scale = genpareto.fit(y, floc=0.0)
    if shape >= -0.05:
        raise TooFewExceedancesError(f"Non-Weibull tail shape ({shape:.3f})")
    return {
        "threshold": u,
        "n_total": serie.size,
        "n_exceedances": m,
        "shape": shape,
        "scale": scale,
        "loc": loc,  # should be 0.0
    }


def plot_distrib_and_hist_gpd(serie, model):
    """Plotting function to compare the histogram of the serie with the pdf of the model"""
    threshold = model["threshold"]
    tail = serie[serie < threshold]
    y = (threshold - tail).to_numpy()  # positive excesses
    sns.histplot(y, stat="density")

    x = np.linspace(y.min(), y.max(), 500)
    y_pdf = [genpareto(model["shape"], scale=model["scale"]).pdf(xi) for xi in x]
    sns.lineplot(x=x, y=y_pdf, color="red")
    plt.show()


def meta_fit_gpd(
    serie, fracs=[i / 100 for i in range(20, 0, -1)], plotting=False, path_plotting=None
):
    """Fit GPD on the left tail for several tail sizes. Find a plateau in the parameters computed to determine the best tail size, and return the corresponding model"""
    # Fit the GPD for each tail frac
    models = []
    for frac in fracs:
        try:
            model = fit_gpd(serie, frac)
            models.append(model)
        except TooFewExceedancesError:
            models.append(None)

    # Filter the models that couldn't have been fitted
    valid = [(f, m) for f, m in zip(fracs, models) if m is not None]
    fracs, models = [x[0] for x in valid], [x[1] for x in valid]

    # Sanity check, in case the regression fail too often
    if len(models) < 3:
        LOGGER.error(f"Not enough GPD model could have been fitted: {len(models)}")
        raise ValueError

    # collect the model parameters, and compute a plateeau
    shapes = [m["shape"] for m in models]
    scales = [m["scale"] for m in models]
    locs = [m["loc"] for m in models]
    thresholds = [m["threshold"] for m in models]

    idx_best_frac, _, _ = best_rolling_mean_and_std(shapes)
    best_model = models[idx_best_frac]
    best_shape = float(best_model["shape"])
    best_loc = float(locs[idx_best_frac])
    best_scale = float(scales[idx_best_frac])
    best_n_tail = int(round(fracs[idx_best_frac] * serie.size))
    best_threshold = float(thresholds[idx_best_frac])

    # if toggle is on, plot the evolution of the parameters with respect to the tail frac
    if plotting:
        fig, axs = plt.subplots(3, 1, sharex=True, figsize=(8, 8))

        def add_top_threshold_axis(ax):
            ax2 = ax.twiny()
            ax2.set_xscale("log")
            ax2.set_xlim(ax.get_xlim())

            n_ticks = min(4, len(fracs))
            idx = np.linspace(0, len(fracs) - 1, n_ticks, dtype=int)
            sel_fracs = [fracs[i] for i in idx]
            sel_thresholds = [thresholds[i] for i in idx]

            ax2.set_xticks(sel_fracs)
            ax2.set_xticklabels(sel_thresholds)
            ax2.set_xlabel("Threshold (n_tail)")
            return ax2

        # --- Shape ---
        sns.lineplot(x=fracs, y=shapes, marker="o", ax=axs[0], color="blue")
        axs[0].set_ylabel("Shape")
        axs[0].axhline(best_shape, color="red")

        # --- Scale ---
        sns.lineplot(x=fracs, y=scales, marker="o", ax=axs[1], color="green")
        axs[1].set_ylabel("Scale")
        axs[1].axhline(best_scale, color="red")

        # --- Loc ---
        sns.lineplot(x=fracs, y=locs, marker="o", ax=axs[2], color="yellow")
        axs[2].set_ylabel("Loc")
        axs[2].axhline(best_loc, color="red")

        axs[2].set_xlabel("Fraction")
        axs[2].set_xscale("log")

        plt.tight_layout()

        # IMPORTANT: twiny needs final x-lims; add after layout/show setup
        for ax in axs:
            add_top_threshold_axis(ax)
        plt.savefig(path_plotting / "parameters_stability.png")

        # also plots the distribution along with the histogram for illustrative purpose
        plt.clf()
        y_tail = (best_threshold - serie[serie < best_threshold]).to_numpy()
        sns.histplot(y_tail, stat="density")
        xs = np.linspace(y_tail.min(), y_tail.max(), 500)
        sns.lineplot(
            x=xs,
            y=genpareto(best_shape, scale=best_scale).pdf(xs),
            color="red",
        )
        plt.savefig(path_plotting / "distribution.png")
        plt.close("all")
    # return the best model
    return {
        "shape": best_shape,
        "scale": best_scale,
        "loc": best_loc,
        "n_tail": best_n_tail,
        "threshold": best_threshold,
    }


def predict_minimum_gpd(serie, model, nth, alpha=0.5):
    """Assuming the input model, predict the minimum of a distribution of size nth, extrapolating from the data of the input serie. alpha represents the probability that the minimum is below the result (so fixing alpha=0.5 gives a median on the distributions of the estimator of the minimum). Tking alpha closer than 1 is conservative, taking alpha closer to zero is risky"""
    nemp = serie.size
    u = model["threshold"]
    tail = serie[serie < u]
    k = tail.size
    # cf notes Obisdian pour l'origine de cette formule
    return u - genpareto.ppf(
        1 - (1 - (1 - alpha) ** (1 / nth)) / (k / nemp),
        model["shape"],
        scale=model["scale"],
    )


def gpd_wrapper(config, serie, nth, alpha=0.5):
    LOGGER.debug(f"Attempting to fit GPD from a sample of {len(serie)} polynomials.")
    model = meta_fit_gpd(
        serie,
        plotting=True,
        path_plotting=config.path_folder_figures_estimation_lognorm,
    )
    return predict_minimum_gpd(serie, model, nth, alpha=alpha)
