#!/usr/bin/env bash
# Linux2: detach one versioned voxelwise group test and publish only its sealed figure/report.
set -euo pipefail
umask 0000
project=$(git rev-parse --show-toplevel)
cd "$project"
dst=publication/task-activation-talk
version=win-loss-voxel-fwe-v1
upstream=/ZPOOL/data/projects/rf1-sra-linux2
req=$(sha256sum code/requirements-review.txt | cut -c1-12)
py="$project/work/venv-katie-review-$req/bin/python"
[[ -x "$py" ]] || { echo "Missing existing review environment: $py"; exit 1; }
if [[ $# -eq 0 ]]; then
  mkdir -p work logs/runs
  stamp="katie-voxel-fwe-$(date +%Y%m%d-%H%M%S)-$$"
  release=$(mktemp -d "$project/work/voxel-fwe-release-XXXXXX")
  chmod 0777 "$release"
  git archive HEAD -- code "$dst" results/review/katie-review-v1/maps.tsv results/review/katie-review-v1/audit.json | tar -x -C "$release"
  log="$project/logs/runs/$stamp.nohup.out"
  nohup setsid -f -w bash "$release/$dst/launch_voxel_fwe.sh" worker "$release" "$stamp" \
    </dev/null >"$log" 2>&1 &
  echo "Detached launch requested. Log: $log"
  sleep 2
  if ! kill -0 "$!" 2>/dev/null; then tail -20 "$log"; wait "$!"; fi
  exit 0
fi
[[ $# == 3 && $1 == worker ]] || { echo "Usage: bash $dst/launch_voxel_fwe.sh"; exit 2; }
release=$2
stamp=$3
exec 9>"$project/work/.$version.lock"
flock -n 9 || { echo 'Already running; no duplicate started.'; exit 1; }
export GIT_TERMINAL_PROMPT=0 PYTHONUNBUFFERED=1 MPLBACKEND=Agg
export MPLCONFIGDIR="$project/work/katie-review-cache/matplotlib"
export FSLDIR=${FSLDIR:-/usr/local/fsl}
if [[ -r "$FSLDIR/etc/fslconf/fsl.sh" ]]; then
  set +u
  source "$FSLDIR/etc/fslconf/fsl.sh"
  set -u
fi
umask 0000
export PATH="$FSLDIR/share/fsl/bin:$FSLDIR/bin:$PATH" FSLOUTPUTTYPE=NIFTI_GZ
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
trap 'status=$?; if ! python3 "$upstream/code/publish_run_logs.py" --project "$upstream"; then echo "Log publication failed; the local records are preserved."; exit 1; fi; exit "$status"' EXIT
bash "$upstream/code/run_logged.sh" --label "$stamp" --include-full-log -- \
  "$py" "$release/$dst/voxel_fwe.py" --project "$project" \
  --check "$py" "$release/code/publish_katie_review.py" --project "$project" \
    --report "$project/work/$version/report" --destination "results/review/$version"
echo "Figure published: https://github.com/DVS-Lab/rf1-sra-environment-SD/blob/main/results/review/$version/win-minus-loss-voxelFWE-coronal-y12.png"
