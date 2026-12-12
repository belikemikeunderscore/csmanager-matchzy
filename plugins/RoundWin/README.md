# RoundWin plugin

Adds two server commands (console / RCON only):

- `css_roundwin ct|t|"team name"`: that side, or the side the named team is on right now, wins
  the current round. With a team name it follows the teams when they swap sides at halftime.
- `css_teamsides`: prints `[RoundWin] CT=<name> | T=<name>`, used by the panel to show each team on
  its current side.

For `css_roundwin`:
It eliminates the living players of the other side, so the game counts the round
with its own rules (score, money, round history). Each of those players gets a
suicide in the stats. With the bomb planted, CT can't be given the round. The "Win round" buttons next to the team names on the server page send it over RCON.
It needs CounterStrikeSharp, which is already installed for MatchZy. It only runs
from the server console / RCON, never from player chat, and does nothing in warmup.

## Get RoundWin.dll

**Without .NET (GitHub builds it):** push this folder to GitHub, open the
repository's **Actions** tab, open the latest *Build RoundWin plugin* run and
download the **RoundWin** artifact (a zip with `RoundWin.dll`). You can also start
a build by hand there with **Run workflow**.

**With the .NET 10 SDK** (CounterStrikeSharp.API targets .NET 10):

```bash
cd plugins/RoundWin
dotnet publish -c Release -o out
# the plugin is out/RoundWin.dll
```

## Install on the game server

The dll is built against the newest CounterStrikeSharp (.NET 10). If the server runs an
older CounterStrikeSharp that won't load it, update CounterStrikeSharp (the "with runtime"
release) or pin the matching `CounterStrikeSharp.API` version in `RoundWin.csproj`.

```text
game/csgo/addons/counterstrikesharp/plugins/RoundWin/RoundWin.dll
```

Create the `RoundWin` folder, copy the dll into it, then restart the server or run
`css_plugins load RoundWin` in the server console. Check with `css_plugins list`
and try `css_roundwin ct` during a live round.
