"""Discord announcement for a server. This is the only place the text is defined."""

DISCORD_TEMPLATE = (
    "@everyone IP: `connect {address}`\n"
    "\n"
    "Por favor, entrem nas seguintes equipas:\n"
    "{team1} - CT\n"
    "{team2} - T"
)


def build_discord_message(server, team_names):
    return DISCORD_TEMPLATE.format(
        address=f"{server['host']}:{server['port']}",
        team1=team_names["team1"],
        team2=team_names["team2"],
    )
