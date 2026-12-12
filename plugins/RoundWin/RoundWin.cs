using CounterStrikeSharp.API;
using CounterStrikeSharp.API.Core;
using CounterStrikeSharp.API.Core.Attributes.Registration;
using CounterStrikeSharp.API.Modules.Commands;
using CounterStrikeSharp.API.Modules.Utils;

namespace RoundWin;

/// <summary>
/// Server commands for the MatchZy panel (console / RCON only, never player chat):
///
///   css_roundwin ct|t|"team name"  the chosen side, or the side the named team is on
///                                  right now, wins the current round.
///   css_teamsides                  prints which team is on which side:
///                                  "[RoundWin] CT=<name> | T=<name>".
///
/// Team names are matched against each side's clan name (set by MatchZy's
/// .team1/.team2 through mp_teamname_1/2), which follows the teams when they
/// swap sides at halftime.
///
/// How a round is won: every living player of the losing side is killed, so the
/// game ends the round by elimination with its own logic. Forcing the result
/// with TerminateRound and editing the team scores does not work in CS2: the
/// game rebuilds the score at the next round end and the forced point is lost.
/// </summary>
public class RoundWinPlugin : BasePlugin
{
    public override string ModuleName => "RoundWin";
    public override string ModuleVersion => "2.1.0";
    public override string ModuleAuthor => "matchzy-admin";
    public override string ModuleDescription => "css_roundwin ct|t|<team> makes that side or team win the current round.";

    private static CCSTeam? SideTeam(CsTeam side) => Utilities
        .FindAllEntitiesByDesignerName<CCSTeam>("cs_team_manager")
        .FirstOrDefault(t => t.TeamNum == (int)side);

    private static string ClanName(CsTeam side) => SideTeam(side)?.ClanTeamname?.Trim() ?? "";

    [ConsoleCommand("css_teamsides", "Print which team is on which side")]
    [CommandHelper(whoCanExecute: CommandUsage.SERVER_ONLY)]
    public void OnTeamSides(CCSPlayerController? caller, CommandInfo command)
    {
        command.ReplyToCommand($"[RoundWin] CT={ClanName(CsTeam.CounterTerrorist)} | T={ClanName(CsTeam.Terrorist)}");
    }

    [ConsoleCommand("css_roundwin", "Make a side or team win the current round: css_roundwin ct|t|\"team name\"")]
    [CommandHelper(minArgs: 1, usage: "ct|t|\"team name\"", whoCanExecute: CommandUsage.SERVER_ONLY)]
    public void OnRoundWin(CCSPlayerController? caller, CommandInfo command)
    {
        var arg = command.ArgString.Trim().Trim('"').Trim();
        CsTeam winner;
        switch (arg.ToLowerInvariant())
        {
            case "ct":
                winner = CsTeam.CounterTerrorist;
                break;
            case "t":
                winner = CsTeam.Terrorist;
                break;
            default:
                // A team name: find the side that team is on now.
                var ct = ClanName(CsTeam.CounterTerrorist);
                var t = ClanName(CsTeam.Terrorist);
                if (string.Equals(arg, ct, StringComparison.OrdinalIgnoreCase))
                    winner = CsTeam.CounterTerrorist;
                else if (string.Equals(arg, t, StringComparison.OrdinalIgnoreCase))
                    winner = CsTeam.Terrorist;
                else
                {
                    command.ReplyToCommand($"[RoundWin] No side has the team name \"{arg}\" (CT={ct} | T={t}). Set the team names first.");
                    return;
                }
                break;
        }
        var loser = winner == CsTeam.CounterTerrorist ? CsTeam.Terrorist : CsTeam.CounterTerrorist;
        var label = winner == CsTeam.CounterTerrorist ? "CT" : "T";

        var rules = Utilities
            .FindAllEntitiesByDesignerName<CCSGameRulesProxy>("cs_gamerules")
            .FirstOrDefault()?.GameRules;
        if (rules == null)
        {
            command.ReplyToCommand("[RoundWin] No game rules found. Is a map loaded?");
            return;
        }
        if (rules.WarmupPeriod)
        {
            command.ReplyToCommand("[RoundWin] Warmup is running: there is no round to end.");
            return;
        }

        // With the bomb planted, killing every T does not end the round: the
        // bomb still has to explode or be defused.
        var bombPlanted = Utilities.FindAllEntitiesByDesignerName<CPlantedC4>("planted_c4").Any();
        if (winner == CsTeam.CounterTerrorist && bombPlanted)
        {
            command.ReplyToCommand("[RoundWin] The bomb is planted: CT can't be given the round until it is defused or explodes.");
            return;
        }

        var losers = Utilities.GetPlayers()
            .Where(p => p.IsValid && p.Team == loser && p.PawnIsAlive)
            .ToList();
        if (losers.Count == 0)
        {
            command.ReplyToCommand("[RoundWin] No living players on the losing side: the round is already decided.");
            return;
        }

        foreach (var player in losers)
        {
            var pawn = player.PlayerPawn.Value;
            if (pawn != null && pawn.IsValid)
            {
                pawn.CommitSuicide(false, true);
            }
        }

        var team = ClanName(winner);
        var who = string.IsNullOrEmpty(team) ? label : $"{team} ({label})";
        command.ReplyToCommand($"[RoundWin] Round ended: {who} win ({losers.Count} {(losers.Count == 1 ? "player" : "players")} on the other side eliminated).");
    }
}
