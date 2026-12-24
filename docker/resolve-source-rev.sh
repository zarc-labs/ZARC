#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Resolve the build revision for the lab image, from inside the image.
#
# Usage: docker/resolve-source-rev.sh <repo-dir> <output-file>
#
# The lab image commits the repository so its "clean tracked tree" precondition is
# real inside the container. That assumed the build context carries a repository
# directory. In a linked git worktree the checkout holds a `.git` pointer file whose
# `gitdir:` target lives in the parent clone, which BuildKit does not copy, so the
# copied tree is not a repository and `git -C <repo> rev-parse HEAD` exits 128. The
# revision therefore comes from SOURCE_REV when the tree cannot answer for itself.
#
# Exit status: 0 on success, 1 when no revision could be resolved. Nothing is
# written to the output file unless a revision was resolved.
set -euo pipefail

repo_dir="${1:?usage: resolve-source-rev.sh <repo-dir> <output-file>}"
output_file="${2:?usage: resolve-source-rev.sh <repo-dir> <output-file>}"
revision="${SOURCE_REV:-}"

if [ -z "$revision" ] && git -C "$repo_dir" rev-parse HEAD >/dev/null 2>&1; then
    revision="$(git -C "$repo_dir" rev-parse HEAD)"
fi

case "$revision" in
    "" | *[!0-9a-fA-F]*)
        echo "ERROR: no git revision could be resolved for $repo_dir." >&2
        echo "  SOURCE_REV is unset and the copied tree is not a repository, which is what a" >&2
        echo "  linked git worktree looks like inside an image: .git is a pointer file and the" >&2
        echo "  directory it points at was never copied." >&2
        echo "  Rebuild with --build-arg SOURCE_REV=\$(git rev-parse HEAD), or run" >&2
        echo "  docker/build-lab-image.sh, which supplies it from the host checkout." >&2
        exit 1
        ;;
esac

printf '%s\n' "$revision" > "$output_file"
echo "source revision $revision recorded in $output_file"

# The working-tree settings below are a convenience, never a build requirement: they
# only mean something when the context really carries a repository directory.
if [ -d "$repo_dir/.git" ]; then
    git -C "$repo_dir" config core.fileMode false
    git -C "$repo_dir" config core.autocrlf false
    git -C "$repo_dir" update-index --refresh >/dev/null 2>&1 || true
    echo "context is a repository: the lab's clean tracked tree precondition is checked in-image"
else
    echo "context has no .git directory: the clean tracked tree precondition belongs to the" \
        "host checkout the context was copied from"
fi
