#!/usr/bin/env bash
set -euo pipefail
umask 0000
cd "$(git rev-parse --show-toplevel)"
dst=publication/task-activation-talk
url=https://github.com/DVS-Lab/rf1-sra-environment-SD.git
[[ $(git branch --show-current) == main ]] || { echo "Expected the analysis main branch."; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "Stopped; existing tracked edits were left untouched."; exit 1; }
req=$(sha256sum code/requirements-review.txt | cut -c1-12)
py="$PWD/work/venv-katie-review-$req/bin/python"
[[ -x "$py" ]] || { echo "Expected the existing review environment at $py"; exit 1; }
out=$(mktemp -d "$PWD/work/coronal-talk-XXXXXX")
"$py" "$dst/coronal.py" --output "$out"
paths=()
for name in win-minus-loss-coronal-y12.png win-minus-loss-positive-z3p1-clusterFWE-t.nii.gz; do
  path="$dst/$name"
  if [[ -e "$path" ]]; then
    cmp -s "$out/$name" "$path" || { echo "Preserving different existing $path; new copy in $out."; exit 1; }
  else
    cp -- "$out/$name" "$path"
  fi
  paths+=("$path")
done
git add -- "${paths[@]}"
if ! git diff --cached --quiet -- "${paths[@]}"; then
  git commit --only -m "Publish corrected win-loss coronal slice at MNI y=12" -- "${paths[@]}"
fi
git push "$url" HEAD:main
echo "Figure: $PWD/$dst/win-minus-loss-coronal-y12.png"
