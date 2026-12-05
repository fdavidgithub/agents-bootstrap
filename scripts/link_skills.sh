#!/usr/bin/env bash
#
# Exposes the skills distributed to .agents-bootstrap/skills to the agent tools
# by symlinking each tool's skills folder to it.
#
# Usage: link_skills.sh   (run from the project root)
#
# Each tool gets its own link to the shared skills (a copy of shared/skills);
# no tool depends on another tool's folder:
#
#   .claude/skills  -> ../.agents-bootstrap/skills   (Claude Code)
#   .agents/skills  -> ../.agents-bootstrap/skills   (Codex, opencode)
#   .grok/skills    -> ../.agents-bootstrap/skills   (Grok Build)
#   .kilo/skills    -> ../.agents-bootstrap/skills   (Kilo Code)
#
# opencode uses .agents/skills because a .opencode/ folder makes it run
# `bun install` on every startup (see sync_config.sh).
# A real (non-symlink) skills folder is never replaced: it is skipped with a
# warning.

set -euo pipefail

DIR='.agents-bootstrap'
TARGET="../${DIR}/skills"

[ -d "${DIR}/skills" ] || exit 0

touch .gitignore

for tool in .claude .agents .grok .kilo; do
    mkdir -p "$tool"
    link="$tool/skills"

    if [ -e "$link" ] && [ ! -L "$link" ]; then
        echo "Skipping $link: exists and is not a symlink" >&2
        continue
    fi

    ln -sfn "$TARGET" "$link"
    grep -qxF "$tool" .gitignore || echo "$tool" >> .gitignore
done
