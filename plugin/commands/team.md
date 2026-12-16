---
description: Open a live page of a team's tasks and who is working on them
argument-hint: "[team name or id]"
---
The user wants to see a team's page. The team they named, if any: $ARGUMENTS

1. Pick the team. If they named none and this session is on a team, use that one. Otherwise call `list_teams`, which gives the name and id of each team they are on, and use the one whose name fits. If several fit, or they named none and are on several, ask which one, by name. If none fits, say so, list their teams and stop.
2. Call `team_status` with its team id. The line that starts with `Team page:` has the page's link.
3. Open that link in the user's browser, with `open` on macOS or `xdg-open` on Linux. Put the link in single quotes.
4. Give the user the link, and one short sentence on where the tasks stand. If the page did not open, just give them the link.
