#!/usr/bin/env bash
# GitHub Actions supplies BASE and HEAD. For PRs compare the head with its merge base.
set -euo pipefail

docs=false python=false docker=false full=false
if [[ $GITHUB_EVENT_NAME == push && $BASE == 0000000000000000000000000000000000000000 &&
      $GITHUB_REF_TYPE == branch && $GITHUB_REF_NAME != "$DEFAULT_BRANCH" ]]; then
  # First push of a feature branch: compare its own commits with the default branch.
  BASE=$(git merge-base "refs/remotes/origin/$DEFAULT_BRANCH" "$HEAD" || true)
fi
if [[ $GITHUB_EVENT_NAME == workflow_dispatch || $GITHUB_REF_TYPE == tag ]]; then
  full=true
elif [[ ! $BASE =~ ^[0-9a-f]{40}$ ]] || ! git cat-file -e "$BASE^{commit}" 2>/dev/null; then
  # Missing history must never silently turn into an empty check suite.
  full=true
else
  if [[ $GITHUB_EVENT_NAME == pull_request ]]; then
    BASE=$(git merge-base "$BASE" "$HEAD")
  fi
  files=$(mktemp)
  trap 'rm -f "$files"' EXIT
  # Count both sides of a rename. Never parse filenames as lines or shell code.
  git diff --name-only --no-renames -z "$BASE" "$HEAD" -- > "$files"
  while IFS= read -r -d '' file; do
    case "$file" in
      docs/*|*.md|zensical.toml) docs=true ;;
      nonebot/*|examples/*.py) python=true; docker=true ;;
      tests/*.py) python=true ;;
      Dockerfile|.dockerignore|compose*.yaml|.env.example|.env.docker.example) docker=true ;;
      .gitignore|.github/dependabot.yml|LICENSE) ;;
      *) full=true ;;
    esac
  done < "$files"
fi

# Unrecognised changes (including packaging and workflows) fail closed.
jobs=()
if $full; then
  docs=true python=true docker=true
fi
if $docs; then jobs+=(site); fi
if $python; then jobs+=(static sdist wheel test noneload); fi
if $docker; then jobs+=(docker); fi
if [[ $GITHUB_EVENT_NAME == workflow_dispatch && ${LIVE:-false} == true ]]; then
  jobs+=(integration)
fi
jq -cnr --args '"jobs=" + ($ARGS.positional | tojson)' "${jobs[@]}"
