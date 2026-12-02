import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import nibabel as nib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"publication/task-activation-talk"))
import voxel_fwe as vf


class TestVoxelFWE(unittest.TestCase):
    def test_fwe_cutoff_positive_only_and_null_slice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            affine = np.eye(4)
            affine[1, 3] = 10
            t = np.array([8, 6, -4, 3], dtype="float32").reshape(1, 4, 1)
            def save(name, arr):
                p=root/name
                nib.save(nib.Nifti1Image(arr, affine), p)
                return p
            reference = save("ref.nii.gz", t)
            mask = save("mask.nii.gz", np.ones_like(t))
            save(vf.FILES[0], t)
            save(vf.FILES[1], np.array([.96, .95, .99, .4], dtype="float32").reshape(t.shape))
            np.savetxt(root/vf.FILES[2], [1., 2.])
            paths = {"reference":reference,"mask":mask}
            im, count = vf.corrected(root, paths, 2)
            self.assertEqual(count, 1)
            self.assertEqual(im.get_fdata().ravel().tolist(), [8,0,0,0])
            vf.report(root, nib.load(mask), im, count)
            self.assertFalse(json.loads((root/"report/summary.json").read_text())["overlay_at_y12"])
            save(vf.FILES[0], t*2)
            with self.assertRaises(ValueError):
                vf.corrected(root, paths, 2)
            with self.assertRaises(ValueError):
                vf.corrected(root, paths, 10000)

    @unittest.skipUnless(shutil.which("randomise"), "FSL randomise not available")
    def test_native_sign_flips_validation_render_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, FSLOUTPUTTYPE="NIFTI_GZ"):
            root = Path(tmp)
            act = root/"derivatives/fsl/randomise/katie-remaining-v1/activation"
            cohort = root/"data/derived/katie-cohort-v1"
            base = root/"derivatives/fsl/randomise/katie-v1"
            design = act/"designs/average/design.mat"
            for p in (cohort, base, design.parent):
                p.mkdir(parents=True)
            roster = "subject\n" + "".join(f"{10000+i}\n" for i in range(97))
            for p in (cohort, act, base):
                (p/"subjects.tsv").write_text(roster)
            rng = np.random.default_rng(7)
            nuisance = rng.normal(size=(97,6))
            x = np.column_stack((np.ones(97),nuisance-nuisance.mean(axis=0)))
            np.savetxt(design, x, header="/NumWaves 7\n/NumPoints 97\n/Matrix", comments="")
            with design.with_suffix(".tsv").open("w") as stream:
                writer = csv.writer(stream, delimiter="\t")
                writer.writerow(["subject", "ones", *list("abcdef")])
                writer.writerows([10000+i, *r] for i,r in enumerate(x))
            contrast = design.with_suffix(".con")
            positive = np.eye(7)[0]
            np.savetxt(contrast, [positive,-positive], header="/NumWaves 7\n/NumContrasts 2\n/Matrix",comments="")
            affine = np.eye(4)
            affine[1,3] = 10
            data = rng.normal(size=(4,4,4,97)).astype("float32")
            data[1,2,2] += 3
            mask, image = base/"mask.nii.gz",base/"average.nii.gz"
            nib.save(nib.Nifti1Image(np.ones((4,4,4),"uint8"), affine), mask)
            nib.save(nib.Nifti1Image(data, affine), image)
            exe = shutil.which("randomise")
            subprocess.run([exe, "-i",image,"-d", design,"-t",contrast,"-m",mask,"-o",base/"old",
                            "-n","2","-c","3.193881","--seed=20261101"], check=True,stdout=subprocess.DEVNULL)
            ref = base/"old_tstat1.nii.gz"
            job=dict(key="average/group_mean/z-3p1",contrast=str(contrast),design=str(design),
                     seed=vf.SEED,permutations=vf.PERMS)
            vf.write_json(act/"plan.json",dict(jobs=[job],n=97,sign_flipping_required=True,mask=str(mask),
                          randomise=exe,images={"average":str(image)}))
            files = [*act.glob("*.tsv"),*base.glob("*.tsv"),cohort/"subjects.tsv",act/"plan.json",
                     *design.parent.iterdir(),mask,image,ref,exe]
            vf.write_json(root/"audit.json",dict(fingerprint_records=[dict(path=str(p),sha256=vf.sha(p)) for p in files]))
            row=dict(job=job["key"],family="activation",term="ones",direction="positive",n=97,
                     tstat=str(ref),design=str(design),mask=str(mask),image=str(image))
            with (root/"maps.tsv").open("w") as stream:
                w=csv.DictWriter(stream,fieldnames=list(row),delimiter="\t");w.writeheader();w.writerow(row)
            with patch.object(vf.coronal,"REVIEW",root):
                paths, inputs = vf.inputs(root)
            stat,count = vf.native(root,paths,inputs)
            self.assertGreater(count,0)
            vf.report(root,nib.load(mask),stat,count)
            self.assertTrue(json.loads((root/"report/summary.json").read_text())["overlay_at_y12"])
            with patch.object(vf,"execute",side_effect=AssertionError("must reuse")):
                self.assertEqual(vf.native(root,paths,inputs)[1],count)
            (base/"subjects.tsv").write_text(roster[::-1])
            with patch.object(vf.coronal,"REVIEW",root), self.assertRaises(ValueError):
                vf.inputs(root)
