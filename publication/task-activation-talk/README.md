# Outcome-phase activation: talk figures

- **[Win > loss](win-minus-loss.png)** ([PDF](win-minus-loss.pdf)): average of the social and monetary win-minus-loss contrasts within participant, followed by the group intercept test. The strongest peak in each hemisphere is in the ventral striatal region. The p-values refer to the extensive clusters, not to individual voxels.
- **[Social win > monetary win](social-minus-monetary-win.png)** ([PDF](social-minus-monetary-win.pdf)): paired difference between winning outcomes. This is not the social-by-valence interaction and does not establish preferential ventral striatal recruitment by social wins.

Both slides use the same four axial slice levels and the stricter of the two published cluster-forming thresholds. Each retains its own original signed-t scale. See the [full montages and intercept tests](../../results/review/katie-evidence-v1/README.md), [cluster coordinates](../../results/review/katie-review-v1/clusters.tsv) and [descriptive VS ROI summaries](../../results/validation/activation-connectivity-v1/vs_roi_descriptive.tsv).

To reproduce: `python render.py` from this directory (Matplotlib and Pillow). This lays out slices from the hash-verified corrected figures; it does not re-estimate, threshold or run an imaging model.

**Single coronal slice:** From the synchronized Linux2 checkout, run
`bash publication/task-activation-talk/publish_coronal.sh`. It reads the original
group t statistic, cluster-corrected 1-p map and mask, checks their frozen
hashes, and publishes only the corrected group volume and
`win-minus-loss-coronal-y12.png` in this folder. The PNG has no text, axes,
or color bar. The plane is MNI y = +12 mm with left on the left. The anatomy
is skull-stripped MNI152 T1; red through yellow indicates increasing positive t.
