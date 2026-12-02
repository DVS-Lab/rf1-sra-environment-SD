"""Lay out the frozen activation panels for slides; no image inference or reslicing."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

OUT = Path(__file__).resolve().parent
REVIEW = OUT.parents[1] / "results/review"
MAPS = REVIEW / "katie-evidence-v1"
DARK, GRAY = "#18262e", "#405662"


def table(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def verified(path, manifest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest[path.name]:
        raise ValueError(f"Unexpected published input: {path.name}")
    return path


def main():
    manifest = json.loads((MAPS / "review_manifest.json").read_text())["outputs"]
    summary = json.loads(verified(MAPS / "summary.json", manifest).read_text())
    rows = table(REVIEW / "katie-review-v1/clusters.tsv")
    bilateral = [r for r in rows if r["job"] == "average/group_mean/z-3p1"
                 and r["family"] == "activation" and r["direction"] == "positive"]
    peaks = [max((r for r in bilateral if float(r["peak_x_mm"]) * side > 0),
                 key=lambda r: float(r["peak_contrast_t"])) for side in (-1, 1)]
    for r, expected in zip(peaks, [(-13, 6, -10), (14, 9, -10)]):
        assert tuple(round(float(r[f"peak_{axis}_mm"])) for axis in "xyz") == expected
        assert float(r["cluster_fwe_p_min"]) < .001
    assert summary["n"] == 97
    for key, title, subtitle, filename in [
        ("average", "Winning engages bilateral ventral striatum",
         "Win > loss, averaged across the social and monetary tasks", "win-minus-loss"),
        ("social_win", "Social versus monetary winning",
         "Social win > monetary win, without subtracting losses", "social-minus-monetary-win"),
    ]:
        image = Image.open(verified(MAPS / f"group-{key}.png", manifest))
        assert image.size == (2167, 1037)  # Coordinates below refer to this exact hashed montage.
        fig = plt.figure(figsize=(12.8, 7.2), facecolor="white")
        def label(x, y, text, size, *, color=DARK, weight="normal"):
            fig.text(x, y, text, fontsize=size, color=color, weight=weight, va="center")
        label(.055, .925, title, 29, weight="bold")
        label(.056, .847, subtitle, 18, color=GRAY)
        # Original L/R and z labels, anatomy and statistic colors are carried with each panel.
        for i, left in enumerate([492, 721, 950, 1179]):
            ax = fig.add_axes([.054 + .211*i, .315, .197, .418])
            ax.imshow(image.crop((left, 721, left + 193, 955)), interpolation="nearest")
            ax.set_axis_off()
        ax = fig.add_axes([.899, .32, .048, .41])
        ax.imshow(image.crop((2073, 721, 2153, 951)), interpolation="nearest")
        ax.set_axis_off()
        label(.925, .746, "t", 14)
        maps = {r["direction"]: r for r in summary["group_means"] if r["z"] == 3.1 and r["outcome"] == key}
        if key == "average":
            left, right = (float(r["peak_contrast_t"]) for r in peaks)
            label(.056, .237, f"Left peak  t = {left:.2f}     |     Right peak  t = {right:.2f}", 19, weight="bold")
            label(.056, .169, "MNI (−13, 6, −10) and (14, 9, −10) mm; both clusters p < .001, whole-brain corrected.", 15)
        else:
            pos, neg = maps["positive"], maps["negative"]
            label(.056, .237, f'{pos["significant_clusters"]} clusters: social > monetary     |     {neg["significant_clusters"]} clusters: monetary > social',
                  18, weight="bold")
            label(.056, .169, "Red indicates greater activation for social wins; blue indicates greater activation for monetary wins.", 14.5)
        label(.056, .069, "N = 97   •   Outcome-phase activation   •   Cluster-forming Z-equivalent = 3.1   •   Cluster FWE p < .05", 12, color=GRAY)
        for ext in ["png", "pdf"]:
            fig.savefig(OUT / f"{filename}.{ext}", dpi=160)
        plt.close(fig)


if __name__ == "__main__":
    main()
