using CounterStrikeSharp.API;
using CounterStrikeSharp.API.Core;
using CounterStrikeSharp.API.Core.Attributes.Registration;
using CounterStrikeSharp.API.Modules.Commands;
using CounterStrikeSharp.API.Modules.Utils;

namespace RoundWin;

/// <summary>
/// Adds the server command <c>css_roundwin ct|t</c>: the chosen side wins the
/// current round. The MatchZy panel sends it over RCON from the Controls tab.
/// Server console / RCON only: players cannot run it.
///
/// How: every living player of the losing side is killed, so the game ends the
/// round by elimination with its own logic. Forcing the result with
/// TerminateRound and editing the team scores does not work in CS2: the game
/// rebuilds the score at the next round end and the forced point is lost.
/// </summary>
public class RoundWinPlugin : BasePlugin
{
    public override string ModuleName => "RoundWin";
    public override string ModuleVersion => "2.0.0";
    public override string ModuleAuthor => "matchzy-admin";
    public override string ModuleDescription => "css_roundwin ct|t makes that side win the current round.";

    [ConsoleCommand("css_roundwin", "Make a side win the current round: css_roundwin ct|t")]
    [CommandHelper(minArgs: 1, usage: "ct|t", whoCanExecute: CommandUsage.SERVER_ONLY)]
    public void OnRoundWin(CCSPlayerController? caller, CommandInfo command)
    {
        var side = command.GetArg(1).Trim().ToLowerInvariant();
        CsTeam winner, loser;
        string label;
        switch (side)
        {
            case "ct":
                winner = CsTeam.CounterTerrorist;
                loser = CsTeam.Terrorist;
                label = "CT";
                break;
            case "t":
                winner = CsTeam.Terrorist;
                loser = CsTeam.CounterTerrorist;
                label = "T";
                break;
            default:
                command.ReplyToCommand("[RoundWin] Usage: css_roundwin ct|t");
                return;
        }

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
            command.ReplyToCommand($"[RoundWin] No living players on the losing side: the round is already decided.");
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

        command.ReplyToCommand($"[RoundWin] Round ended: {label} win ({losers.Count} {(losers.Count == 1 ? "player" : "players")} on the other side eliminated).");
    }
}
