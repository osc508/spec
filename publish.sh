#!/bin/sh
# Builds the page and commits it to the local gh-pages branch, without touching
# the checkout. Push it yourself: git push origin gh-pages
set -eu
cd "$(dirname "$0")"
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit your changes first, so the page matches a commit." >&2
  exit 1
fi
rm -rf dist
node build.mjs
index=$(mktemp -d)
trap 'rm -rf "$index"' EXIT
git_dir=$(git rev-parse --absolute-git-dir)
GIT_INDEX_FILE="$index/index" git --git-dir="$git_dir" --work-tree=dist add -A -f .
tree=$(GIT_INDEX_FILE="$index/index" git write-tree)
parent=$(git rev-parse -q --verify refs/heads/gh-pages || true)
if [ -n "$parent" ] && [ "$(git rev-parse "$parent^{tree}")" = "$tree" ]; then
  echo "gh-pages is already up to date"
  exit 0
fi
commit=$(git commit-tree "$tree" ${parent:+-p "$parent"} \
  -m "Build the page from $(git rev-parse --short HEAD)" \
  -m "$(git log -1 --format='%(trailers:key=Co-Authored-By)')")
git update-ref refs/heads/gh-pages "$commit"
echo "Committed to gh-pages: $(git rev-parse --short "$commit")"
