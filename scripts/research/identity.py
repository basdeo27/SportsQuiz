"""Resolve a player from a qualified provider ID, independently of benchmark inputs."""
import re
from dataclasses import dataclass

from .common import normalize
from .nba import espn
from .nhl import collector


@dataclass(frozen=True)
class PlayerIdentity:
    league: str
    stable_id: str
    canonical_name: str
    aliases: tuple[str, ...]
    source_ids: dict[str, str]


class IdentityGap(ValueError):
    """The caller needs to correct or supply identity evidence."""


def resolve_player(sources, league, name, stable_id):
    """Require nba:<ESPN ID> or nhl:<NHL ID>. Never guess from a name alone."""
    league = league.strip().lower() if isinstance(league, str) else ""
    if league not in ("nba", "nhl"):
        raise IdentityGap("Unsupported league. Choose NBA or NHL.")
    if not isinstance(name, str) or not normalize(name):
        raise IdentityGap("Supply the player's full name or a known alias.")
    prefix = league + ":"
    digits = r"[1-9][0-9]*" if league == "nba" else r"[1-9][0-9]{6}"
    if not isinstance(stable_id, str) or not re.fullmatch(prefix + digits, stable_id):
        expected = "nba:<numeric ESPN ID>" if league == "nba" else "nhl:<seven-digit NHL ID>"
        raise IdentityGap(f"Supply {expected} to distinguish players with the same name.")

    player_id = stable_id.removeprefix(prefix)
    provider, adapter = ("espn", espn) if league == "nba" else ("nhl", collector)
    try:
        actual_id, canonical, alternatives = adapter.identity_profile(sources, player_id)
    except (KeyError, TypeError, AttributeError, FileNotFoundError) as exc:
        raise IdentityGap(f"Check the ID and supply a complete profile for {stable_id}.") from exc
    if str(actual_id) != player_id:
        raise IdentityGap(f"Profile ID conflicts with {stable_id}. Check the provider record.")
    if not isinstance(canonical, str) or not normalize(canonical):
        raise IdentityGap(f"Supply a canonical profile name for {stable_id}.")
    aliases = tuple(dict.fromkeys(a for a in alternatives
                                 if isinstance(a, str) and normalize(a) and a != canonical))
    if normalize(name) not in {normalize(n) for n in (canonical, *aliases)}:
        raise IdentityGap(f"Name mismatch for {stable_id}. Check the full name and provider ID.")
    return PlayerIdentity(league, stable_id, canonical, aliases, {provider: player_id})
