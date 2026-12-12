#!/bin/sh
# Install this repo's git hooks. Run once per clone (worktrees share them).
#
#   pre-commit, pre-merge-commit, commit-msg  -> pre-commit framework
#                                                (.pre-commit-config.yaml)
#   pre-push                                  -> scripts/git-hooks/pre-push
#                                                (main is PR-only)
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"

if command -v pre-commit >/dev/null 2>&1; then
  pre_commit=pre-commit
else
  pre_commit="uv run pre-commit"
fi
$pre_commit install --hook-type pre-commit --hook-type pre-merge-commit --hook-type commit-msg

hooks_dir=$(git rev-parse --git-path hooks)
target="$hooks_dir/pre-push"
if [ -e "$target" ] && ! grep -q "check_branch_policy.py" "$target" 2>/dev/null; then
  echo "install_hooks: $target exists and is not ours; moved to $target.legacy" >&2
  mv "$target" "$target.legacy"
fi
cp scripts/git-hooks/pre-push "$target"
chmod +x "$target"
echo "install_hooks: pre-push installed at $target"
