"""One positive voxelwise max-t test of the frozen domain-average activation intercept."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile

import nibabel as nib
import numpy as np
from PIL import Image

import coronal


NAME = "win-minus-loss-voxelFWE-coronal-y12.png"
VERSION = "win-loss-voxel-fwe-v1"
SEED = 20261101
PERMS = 10000
FILES = ("randomise_tstat1.nii.gz", "randomise_vox_corrp_tstat1.nii.gz", "randomise_vox_corrp_tstat1.txt")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def shared_stage(root, prefix):
    folder = Path(tempfile.mkdtemp(dir=root, prefix=prefix))
    folder.chmod(0o777)
    return folder


def vest(path):
    return np.loadtxt(io.StringIO(path.read_text().split("/Matrix", 1)[1]), ndmin=2)


def inputs(project):
    review = coronal.REVIEW
    with (review / "maps.tsv").open() as stream:
        row, = [r for r in csv.DictReader(stream, delimiter="\t") if
                (r["job"], r["family"], r["term"], r["direction"], r["n"]) ==
                ("average/group_mean/z-3p1", "activation", "ones", "positive", "97")]
    audited = {r["path"]: r["sha256"] for r in json.loads((review/"audit.json").read_text())["fingerprint_records"]}
    used = {}
    def checked(path):
        p = Path(path)
        if sha(p) != audited[str(p)]:
            raise ValueError("Input no longer matches the frozen audit: " + str(p))
        used[str(p)] = audited[str(p)]
        return p
    folder = project/"derivatives/fsl/randomise/katie-remaining-v1/activation"
    plan = json.loads(checked(folder/"plan.json").read_text())
    job, = [j for j in plan["jobs"] if j["key"] == row["job"]]
    if not (plan["n"] == 97 and plan["sign_flipping_required"] and job["seed"] == SEED
            and job["permutations"] == PERMS and job["design"] == row["design"]
            and plan["images"]["average"] == row["image"] and plan["mask"] == row["mask"]):
        raise ValueError("Original group job does not match the audited analysis")
    design, original_con = checked(row["design"]), checked(job["contrast"])
    with checked(design.with_suffix(".tsv")).open() as f:
        labeled = list(csv.DictReader(f, delimiter="\t"))
    roster = checked(project/"data/derived/katie-cohort-v1/subjects.tsv")
    with roster.open() as f:
        ids = [r["subject"] for r in csv.DictReader(f, delimiter="\t")]
    for r in [folder/"subjects.tsv", project/"derivatives/fsl/randomise/katie-v1/subjects.tsv"]:
        if checked(r).read_bytes() != roster.read_bytes():
            raise ValueError("Frozen subject order mismatch")
    x, con = vest(design), vest(original_con)
    numbered = np.array([[float(v) for k, v in r.items() if k != "subject"] for r in labeled])
    positive = np.array([1, 0, 0, 0, 0, 0, 0])
    if not (len(set(ids)) == len(ids) == 97 and ids == [r["subject"] for r in labeled]
            and x.shape == (97, 7) and np.linalg.matrix_rank(x) == 7
            and np.allclose(x, numbered, rtol=0, atol=1e-10) and np.all(x[:, 0] == 1)
            and np.allclose(x[:, 1:].mean(0), 0, atol=1e-9)
            and np.array_equal(con, [positive, -positive])):
        raise ValueError("Group design, row order or positive intercept contrast changed")
    paths = dict(image=checked(row["image"]), mask=checked(row["mask"]), reference=checked(row["tstat"]),
                 design=design, randomise=checked(plan["randomise"]))
    stack, mask = nib.load(paths["image"]), nib.load(paths["mask"])
    if stack.shape != mask.shape+(97,) or not np.allclose(stack.affine, mask.affine):
        raise ValueError("Frozen 4D stack and mask geometry mismatch")
    return paths, used


def execute(folder, paths, n):
    con = folder/"positive.con"
    con.write_text("/NumWaves 7\n/NumContrasts 1\n/Matrix\n1 0 0 0 0 0 0\n")
    cmd = [paths["randomise"], "-i", paths["image"], "-m", paths["mask"], "-d", paths["design"],
           "-t", con, "-o", folder/"randomise", "-x", "-N", "-n", str(n), f"--seed={SEED}"]
    log = folder/"randomise.log"
    print(f"START {n} sign flips; native progress: {log}", flush=True)
    with log.open("w") as f:
        subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=True)
    if "sign-flipping" not in log.read_text().lower().replace("sign flipping", "sign-flipping"):
        raise ValueError("Native randomise did not confirm sign flipping")


def corrected(folder, paths, n):
    null = np.loadtxt(folder/FILES[2], ndmin=1)
    if null.shape != (n,) or not np.isfinite(null).all():
        raise ValueError("Missing/incomplete max-t null distribution")
    t, prob, mask, reference = [nib.load(p) for p in (folder/FILES[0], folder/FILES[1],
                                                      paths["mask"], paths["reference"])]
    if any(m.shape != mask.shape or not np.allclose(m.affine, mask.affine) for m in (t, prob, reference)):
        raise ValueError("Native outputs differ from the frozen grid")
    data, one_minus_p = (im.get_fdata() for im in (t, prob))
    inside = mask.get_fdata() > 0
    if (not inside.any() or not np.isfinite(one_minus_p[inside]).all()
            or np.any((one_minus_p[inside] < 0) | (one_minus_p[inside] > 1))
            or not np.allclose(data[inside], reference.get_fdata()[inside], atol=1e-5, rtol=1e-5)):
        raise ValueError("Invalid voxelwise corrected p values or t map differs from the original fit")
    keep = inside & (one_minus_p > .95) & (data > 0)
    thresholded = nib.Nifti1Image(np.where(keep, data, 0).astype("float32"), t.affine)
    return thresholded, int(keep.sum())


def native(root, paths, fingerprints):
    receipt = root/"native.json"
    spec = dict(inputs=fingerprints, method="positive-intercept-voxel-max-t-v1", permutations=PERMS, seed=SEED)
    if receipt.exists():
        rec = json.loads(receipt.read_text())
        folder = root/rec["attempt"]
        if rec["spec"] != spec or rec["outputs"] != {p:sha(folder/p) for p in FILES}:
            raise ValueError("Completed voxelwise receipt changed; existing results preserved")
        print("Reusing validated native voxelwise result; no permutations repeated.", flush=True)
    else:
        folder = shared_stage(root, "attempt-")
        smoke = folder/"smoke"
        smoke.mkdir()
        execute(smoke, paths, 2)
        corrected(smoke, paths, 2)
        execute(folder, paths, PERMS)
        corrected(folder, paths, PERMS)
        tmp = receipt.with_suffix(".tmp")
        write_json(tmp, dict(spec=spec, attempt=folder.name, outputs={p:sha(folder/p) for p in FILES}))
        tmp.replace(receipt)
    return corrected(folder, paths, PERMS)


def report(root, anatomy, stat, count):
    report_dir = root/"report"
    stage = shared_stage(root, "figure-")
    image = coronal.coronal(anatomy, stat, 0, allow_empty=True)
    png = stage/NAME
    image.save(png, dpi=(300, 300))
    with Image.open(png) as im:
        rgb = np.asarray(im.convert("RGB"))
    overlay = bool(np.any(rgb[:,:,0] != rgb[:,:,2]))
    if not np.all(rgb[0] == 255) or not np.any(rgb != 255) or (not count and overlay):
        raise ValueError("Invalid coronal rendering")
    info = dict(n=97, df=90, permutations=PERMS, seed=SEED, mni_y_mm=12,
                inference="one-sided positive voxelwise max-t FWE p < .05",
                significant_positive_voxels=count, overlay_at_y12=overlay, exclusions_changed=False)
    write_json(stage/"summary.json", info)
    note = ("A positive corrected overlay is present at y = +12 mm." if overlay else
            "No positive voxel survives at y = +12 mm; the slice intentionally shows anatomy alone.")
    (stage/"README.md").write_text("# Win > loss: voxelwise-corrected activation\n\n"
        "N=97; outcome contrast averaged over social and monetary tasks. One positive group intercept, "
        "six centered nuisance covariates, 10,000 sign flips. Color shows t for voxels with one-sided "
        "whole-brain max-t FWE p < .05, with no cluster-forming threshold or TFCE. "
        f"Surviving positive voxels across the mask: {count}. {note}\n\n![Coronal slice]({NAME})\n")
    names = [NAME, "summary.json", "README.md"]
    write_json(stage/"review_manifest.json", dict(outputs={k:sha(stage/k) for k in names}))
    if report_dir.exists():
        if any(sha(report_dir/p) != sha(stage/p) for p in names+["review_manifest.json"]):
            raise ValueError("Existing report differs; both preserved")
    else:
        stage.rename(report_dir)
    print(f"CHECK PASSED: positive voxels surviving across the mask: {count}. {note}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    project = parser.parse_args().project.resolve()
    paths, fingerprints = inputs(project)
    root = project/"work"/VERSION
    root.mkdir(parents=True, exist_ok=True)
    anatomy = nib.load(Path(os.environ.get("FSLDIR", "/usr/local/fsl"))/"data/standard/MNI152_T1_2mm_brain.nii.gz")
    print("Verified cohort, row order, stack, design, mask, prior t map and positive contrast.", flush=True)
    report(root, anatomy, *native(root, paths, fingerprints))
