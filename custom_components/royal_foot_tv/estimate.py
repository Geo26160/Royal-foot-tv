"""Estimation de secours des probabilités, à partir des résultats déjà en mémoire.

Modèle de Poisson simple sur les buts : ni cotes, ni blessures, ni compositions.
"""
from math import exp, factorial

from .sources import standings

EUROPE = ("uefa_cl", "uefa_el", "uefa_conf")
DOMESTIC = ("ligue1", "ligue2", "premier_league", "laliga", "bundesliga", "bundesliga2", "liga3", "serie_a",
            "liga_portugal", "jupiler_pro")

DIVISION = {"ligue2": 0.7, "bundesliga2": 0.7, "liga3": 0.5}  # correction grossière pour comparer Ligue 2 et Ligue 1 en coupe
MIN_GAMES = 3
# Coupe de France : (attaque, défense) selon la division ; une défense élevée encaisse plus
LEVELS = {1: (1.0, 1.0), 2: (0.65, 1.4), 3: (0.4, 2.2)}


def _results(events: list[dict]):
    for e in events:
        sides = e["competitions"][0]["competitors"]
        if e["status"]["type"]["completed"] and all("score" in c for c in sides):
            yield sides[0]["team"]["id"], sides[1]["team"]["id"], int(sides[0]["score"]), int(sides[1]["score"])


def _strength(events: list[dict], team: str):
    """(attaque, défense, nombre de matchs) relatifs à la moyenne de la compétition."""
    goals = games = scored = conceded = played = 0
    for home, away, hg, ag in _results(events):
        goals += hg + ag
        games += 1
        if team in (home, away):
            played += 1
            scored += hg if team == home else ag
            conceded += ag if team == home else hg
    if played < MIN_GAMES or not goals:
        return None
    mean = goals / (2 * games)
    shrink = lambda total: (total + 5 * mean) / ((played + 5) * mean)  # prudence en début de saison
    return shrink(scored), shrink(conceded), played


def rank_factor(events: list[dict], team: str) -> float:
    """De 1,10 (premier) à 0,90 (dernier) ; neutre avant 3 matchs joués."""
    table = standings(events).get("children")
    if not table:
        return 1.0
    entries = table[0]["standings"]["entries"]
    for position, entry in enumerate(entries):
        stats = {s["name"]: s["value"] for s in entry["stats"]}
        if entry["team"]["id"] == team and stats.get("gamesPlayed", 0) >= MIN_GAMES and len(entries) > 1:
            return 1 + 0.10 * (1 - 2 * position / (len(entries) - 1))
    return 1.0


def _boost(side: tuple[float, float], factor: float) -> tuple[float, float]:
    return side[0] * factor, side[1] / factor


def level(leagues: dict[str, list[dict]], team: str) -> int:
    """1 = Ligue 1, 2 = Ligue 2, 3 = niveau inférieur."""
    for number, key in ((1, "ligue1"), (2, "ligue2")):
        for e in leagues.get(key) or []:
            if team in (c["team"]["id"] for c in e["competitions"][0]["competitors"]):
                return number
    return 3


def estimate(leagues: dict[str, list[dict]], league_id: str, home: str, away: str) -> dict | None:
    """Pourcentages domicile / nul / extérieur, ou None si les données manquent."""
    def find(team):
        # Europe : le championnat du club d'abord ; sinon la compétition du match d'abord
        order = list(DOMESTIC) + [league_id] if league_id in EUROPE else [league_id, *DOMESTIC]
        side = None
        for key in order:
            found = _strength(leagues.get(key) or [], team)
            if found:
                factor = DIVISION.get(key, 1.0)
                side = _boost((found[0] * factor, found[1] / factor),
                              rank_factor(leagues[key], team))
                break
        if side and league_id in EUROPE:
            # classement actuel dans la compétition européenne, en plus du championnat
            side = _boost(side, rank_factor(leagues.get(league_id) or [], team))
        return side

    if league_id == "coupe_de_france":
        # La division prime : les scores des premiers tours, contre des amateurs, trompent
        if not leagues.get("ligue1"):
            return None
        sides = []
        for team, key in ((home, level(leagues, home)), (away, level(leagues, away))):
            form = _strength(leagues.get(f"ligue{key}") or [], team) if key < 3 else None
            nudge = lambda v: min(1.1, max(0.95, v))  # la forme ne fait que nuancer
            att, dfn = LEVELS[key]
            side = (att * nudge(form[0]), dfn * nudge(form[1])) if form else (att, dfn)
            if key < 3:
                side = _boost(side, rank_factor(leagues.get(f"ligue{key}") or [], team))
            sides.append(side)
        if level(leagues, home) == level(leagues, away) == 3:
            return None  # impossible de départager deux clubs hors Ligue 1 et Ligue 2
        a, b = sides
    else:
        a, b = find(home), find(away)
    if not a or not b:
        return None
    lam_h, lam_a = 1.5 * a[0] * b[1], 1.15 * b[0] * a[1]  # avantage du terrain
    law = lambda lam: [exp(-lam) * lam ** k / factorial(k) for k in range(11)]
    ph, pa = law(lam_h), law(lam_a)
    win = sum(ph[i] * pa[j] for i in range(11) for j in range(i))
    draw = sum(ph[i] * pa[i] for i in range(11))
    total = sum(ph) * sum(pa)
    h, d = round(100 * win / total), round(100 * draw / total)
    return {"home": h, "draw": d, "away": 100 - h - d, "estimated": True}
