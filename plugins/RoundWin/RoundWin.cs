using CounterStrikeSharp.API;
using CounterStrikeSharp.API.Core;
using CounterStrikeSharp.API.Core.Attributes.Registration;
using CounterStrikeSharp.API.Modules.Commands;
using CounterStrikeSharp.API.Modules.Entities.Constants;

namespace RoundWin;

/// <summary>
/// Adds the server command <c>css_roundwin ct|t</c>, which ends the current round
/// with that side as the winner. The MatchZy panel sends it over RCON from the
/// Controls tab. Server console / RCON only: players cannot run it.
/// </summary>
public class RoundWinPlugin : BasePlugin
{
    public override string ModuleName => "RoundWin";
    public override string ModuleVersion => "1.1.0";
    public override string ModuleAuthor => "matchzy-admin";
    public override string ModuleDescription => "css_roundwin ct|t ends the current round with that side as the winner.";

    // Seconds before the next round starts, like a normal round end.
    private const float NextRoundDelay = 5.0f;

    [ConsoleCommand("css_roundwin", "End the current round with a winner: css_roundwin ct|t")]
    [CommandHelper(minArgs: 1, usage: "ct|t", whoCanExecute: CommandUsage.SERVER_ONLY)]
    public void OnRoundWin(CCSPlayerController? caller, CommandInfo command)
    {
        var side = command.GetArg(1).Trim().ToLowerInvariant();
        RoundEndReason reason;
        string label;
        int teamNum;
        switch (side)
        {
            case "ct":
                reason = RoundEndReason.CTsWin;
                label = "CT";
                teamNum = 3;
                break;
            case "t":
                reason = RoundEndReason.TerroristsWin;
                label = "T";
                teamNum = 2;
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

        // TerminateRound ends the round but does not add the point to the team, so
        // add it first: MatchZy reads the team scores on round_end, which
        // TerminateRound fires.
        var team = Utilities
            .FindAllEntitiesByDesignerName<CCSTeam>("cs_team_manager")
            .FirstOrDefault(t => t.TeamNum == teamNum);
        if (team == null)
        {
            command.ReplyToCommand($"[RoundWin] Could not find the {label} team.");
            return;
        }
        team.Score += 1;
        Utilities.SetStateChanged(team, "CTeam", "m_iScore");

        rules.TerminateRound(NextRoundDelay, reason);
        command.ReplyToCommand($"[RoundWin] Round ended: {label} win ({label} score {team.Score}).");
    }
}
