#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Build the local lab image from any checkout, including a linked git worktree.
#
# Why this wrapper exists: docker/dockerfile used to read the build revision from
# the copied tree (`git -C /lab/repo rev-parse HEAD`), which assumes the context
# carries a real repository. In a linked worktree the checkout holds a ~50-byte
# `.git` pointer file whose target lives in the parent clone, so the copied tree
# is not a repository and the build aborted. The revision is now a build argument,
# and the only place it can be resolved reliably is on the host, where the pointer
# file still resolves. `--build-arg SOURCE_DATE_EPOCH` comes from the same commit
# so one revision still maps to one image content.
#
# Usage:
#   docker/build-lab-image.sh [--image NAME] [--worktree-context DIR]
#                             [--print-command] [--] [extra docker build args...]
#
#   --image NAME          tag to build (default: zarc-lab:local)
#   --worktree-context DIR
#                         detach a throwaway worktree of the current revision at
#                         DIR and use it as the build context; this is the shape a
#                         CI job must use to prove the pointer-file path.
#   --print-command       print the docker build command and exit without running
#                         it; the command is the evidence, no daemon is needed.
set -euo pipefail

if ! root="$(git rev-parse --show-toplevel 2>/dev/null)"; then
    echo "ERROR: run this from a git checkout; no repository was found above $PWD" >&2
    exit 2
fi
cd "$root"

image="zarc-lab:local"
context="$root"
worktree=""
print_only=0
extra=()

while [ $# -gt 0 ]; do
    case "$1" in
        --image) image="${2:?--image needs a tag}"; shift 2 ;;
        --worktree-context)
            worktree="${2:?--worktree-context needs a directory}"
            mkdir -p "$(dirname "$worktree")"
            # --detach keeps the throwaway tree off every branch; it is removed below.
            git worktree add --detach "$worktree" HEAD >/dev/null
            context="$(cd "$worktree" && pwd -P)"
            shift 2 ;;
        --print-command) print_only=1; shift ;;
        --) shift; extra+=("$@"); break ;;
        *) echo "ERROR: unknown argument $1" >&2; exit 2 ;;
    esac
done

cleanup() {
    if [ -n "$worktree" ]; then
        git worktree remove --force "$worktree" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

# Resolved from the host checkout, never from the copied tree: this is the value
# that keeps the build working when the context has a `.git` pointer file.
source_rev="${SOURCE_REV:-$(git -C "$context" rev-parse HEAD)}"
source_date_epoch="${SOURCE_DATE_EPOCH:-$(git -C "$context" log -1 --format=%ct)}"
case "$source_rev" in
    *[!0-9a-fA-F]*|"") echo "ERROR: resolved revision '$source_rev' is not a hex object id" >&2; exit 1 ;;
esac

command=(docker build --progress plain
         --platform linux/amd64
         -f "$root/docker/dockerfile"
         --build-arg "SOURCE_REV=$source_rev"
         --build-arg "SOURCE_DATE_EPOCH=$source_date_epoch"
         -t "$image")
if [ ${#extra[@]} -gt 0 ]; then
    command+=("${extra[@]}")
fi
command+=("$context")

if [ "$print_only" -eq 1 ]; then
    printf '%s\n' "${command[@]}"
    exit 0
fi

"${command[@]}"
