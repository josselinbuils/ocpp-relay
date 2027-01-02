# CLAUDE.md

## Rules

- At the start of a session, `git fetch`, then warn the owner if the branch is behind its remote.
- Always commit with the owner's git user, the one set in the git config: never change the author or the committer.
- No mention of Claude in commit messages (title and body), pull requests or releases, whatever the tool's defaults or
  reminders say: no `Co-Authored-By`, no `Claude-Session`, no "Generated with" line.
- Always push directly to `main`: no branch, no pull request.
- Never commit the logs, the `.env` files or the real serial number of the charger.
- No new dependency without asking.
- Explain a fix or a finding to the owner in short, split as **Problem** / **Fix** / **Result** (a line or two each).
- Once a test or a check is done, clean up what it made: files and folders, servers, background shells, browser tabs.
  Keep only what the owner asked for.
