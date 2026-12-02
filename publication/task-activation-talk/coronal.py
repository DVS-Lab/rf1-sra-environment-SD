"""Render only the corrected, positive N=97 domain-average win-minus-loss map."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parents[1] / "results/review/katie-review-v1"
STEM = "win-minus-loss"


def confirmed_stat():
    with (REVIEW / "maps.tsv").open() as src:
        row, = [r for r in csv.DictReader(src, delimiter="\t")
                if (r["job"], r["family"], r["term"], r["direction"], r["n"]) ==
                ("average/group_mean/z-3p1", "activation", "ones", "positive", "97")]
    records = {r["path"]: r["sha256"] for r in json.loads(
        (REVIEW / "audit.json").read_text())["fingerprint_records"]}
    images = []
    for field in ("tstat", "corrp", "mask"):
        path = Path(row[field])
        if hashlib.sha256(path.read_bytes()).hexdigest() != records[str(path)]:
            raise ValueError(f"Frozen {field} hash mismatch")
        images.append(nib.load(path))
    t, corr, mask = images
    if any(x.shape != t.shape or not np.allclose(x.affine, t.affine) for x in (corr, mask)):
        raise ValueError("Input geometry differs")
    select = (corr.get_fdata() > .95) & (mask.get_fdata() > 0)
    data = np.where(select, t.get_fdata(), 0).astype("float32")
    if (select.sum() != int(row["significant_voxels"]) or not np.isfinite(data).all()
            or np.any(data[select] <= 0) or not np.isclose(data.max(), float(row["max_contrast_t"]))):
        raise ValueError("Thresholded group activation does not match the published result")
    header = t.header.copy()
    header.set_data_dtype(np.float32)
    return nib.Nifti1Image(data, t.affine, header), float(row["t_cutoff"])


def sample(img, xyz, order):
    ijk = nib.affines.apply_affine(np.linalg.inv(img.affine), xyz)
    return map_coordinates(img.get_fdata(dtype=np.float32), np.moveaxis(ijk, -1, 0),
                           order=order, mode="constant", cval=0.0)


def coronal(anatomy, stat, cutoff, *, allow_empty=False):
    # A fixed plane in MNI world coordinates, not a voxel index. Left is on the left.
    step = .25
    x, z = np.meshgrid(np.arange(-100., 100. + step, step), np.arange(110., -90. - step, -step))
    xyz = np.stack([x, np.full_like(x, 12.), z], axis=-1)
    bg = sample(anatomy, xyz, 1)
    signal = sample(stat, xyz, 0)  # Never interpolate across the corrected cluster boundary.
    tissue, active = bg > 0, signal > 0
    if not tissue.any() or (not allow_empty and not active.any()):
        raise ValueError("Expected anatomy and corrected signal in the Y=12 mm plane")
    upper = np.percentile(bg[tissue], 99.5)
    gray = np.uint8(225 * np.clip(bg / upper, 0, 1))
    rgb = np.repeat(np.where(tissue, gray, 255)[:, :, None], 3, axis=2)
    palette = np.array([[185, 37, 17], [255, 119, 21], [255, 235, 99]])
    if active.any():
        limits = np.linspace(cutoff, float(np.max(np.asanyarray(stat.dataobj))), len(palette))
        rgb[active] = np.stack([np.interp(signal[active], limits, c) for c in palette.T], axis=-1)
    rr, cc = np.where(tissue | active)
    cut = rgb[rr.min():rr.max()+1, cc.min():cc.max()+1]
    return Image.fromarray(np.pad(cut, ((20, 20), (20, 20), (0, 0)), constant_values=255))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    stat, cutoff = confirmed_stat()
    template = Path(os.environ.get("FSLDIR", "/usr/local/fsl")) / "data/standard/MNI152_T1_2mm_brain.nii.gz"
    image = coronal(nib.load(template), stat, cutoff)
    args.output.mkdir(parents=True, exist_ok=True)
    image.save(args.output / f"{STEM}-coronal-y12.png", dpi=(300, 300))
    nib.save(stat, args.output / f"{STEM}-positive-z3p1-clusterFWE-t.nii.gz")
    print("Verified frozen inputs and corrected voxel count. Rendered MNI y=+12 mm; no models rerun.")


if __name__ == "__main__":
    main()
