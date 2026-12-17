#!/bin/sh
# Rebuild dataset/materials/raw from public sources at the pinned revisions used on 2026-11-28.
# Needs: gh (authenticated), curl, pdftotext, git. Run from dataset/.
set -eu
mkdir -p materials/raw && cd materials/raw
pr() { n=$(echo "$1" | tr / _)_$2
  gh pr view "$2" -R "$1" --json number,title,body,author,mergedAt,mergeCommit,baseRefName,headRefOid,files,url > "$n.json"
  gh pr diff "$2" -R "$1" --color never > "$n.diff"; }
pr astral-sh/uv 23394
pr astral-sh/uv 23392
pr modelcontextprotocol/python-sdk 3627
pr anthropics/claude-agent-sdk-python 1279
for id in 2611.33943v1 2611.30932v1; do
  curl -sL -o "$id.pdf" "https://arxiv.org/pdf/$id" && pdftotext -layout "$id.pdf" "$id.txt"; done
git clone -q https://github.com/anthropics/claude-agent-sdk-python.git cas-repo
git -C cas-repo checkout -q 6c1b03f920981a5e93efae884a31fadbfabb9418
git clone -q --filter=blob:none --sparse https://github.com/anthropics/skills.git ant-skills
git -C ant-skills checkout -q e4bb5d960d87126ff3b3a8af1a104b7db67560ba
git -C ant-skills sparse-checkout set skills/webapp-testing skills/mcp-builder
curl -sL -o pep-0852.rst https://raw.githubusercontent.com/python/peps/5595f77d7d9cdddae99d4510b145df2496a9c891/peps/pep-0852.rst
# Live pages (no revision pin; compare checksums.txt to see whether they changed):
curl -sL -o cc-skills.md https://code.claude.com/docs/en/skills.md
curl -sL -o agents-md.html https://agents.md/

# Lay out the files that are not committed (arXiv texts and the Claude Code docs page; no open licence stated):
cd ..  # now in dataset/materials
mkdir -p d3/papers h7/papers h8/papers
cp raw/2611.33943v1.txt d3/papers/
cp raw/2611.30932v1.txt h7/papers/
cp raw/2611.30932v1.txt h8/papers/
mkdir -p h5/docs h6/docs
cp raw/cc-skills.md h5/docs/claude-code-skills.md
cp raw/cc-skills.md h6/docs/claude-code-skills.md
# The repository cases are not committed either. Both are the pinned checkout without .git:
for c in h3 h10; do
  mkdir -p "$c/claude-agent-sdk-python"
  git -C raw/cas-repo archive HEAD | tar -xf - -C "$c/claude-agent-sdk-python"
done
# Every other case folder is committed as the agents saw it. Check all of them:
#   cd materials && shasum -a 256 -c ../checksums.txt
# The Claude Code docs page (h5, h6) has no revision pin and fails once the page changes.
