import json
import io
from datetime import datetime, timezone, timedelta
import requests
import pandas as pd
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
}


def fetch_laliga():
    """Descarga datos reales de LaLiga desde football-data.co.uk (goles, tiros, córners, faltas, tarjetas)."""
    urls = [
        ("2026-27", "https://www.football-data.co.uk/mmz4281/2627/SP1.csv"),
        ("2025-26", "https://www.football-data.co.uk/mmz4281/2526/SP1.csv"),
        ("2024-25", "https://www.football-data.co.uk/mmz4281/2425/SP1.csv"),
    ]
    df = None
    season_used = ""
    for season, url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code == 200 and "HomeTeam" in r.text:
                df = pd.read_csv(io.StringIO(r.text))
                season_used = season
                break
        except Exception as e:
            print(f"LaLiga {season} error: {e}")

    if df is None or df.empty:
        return {"season": "No disponible", "teams": [], "matches": [], "error": "No se pudo descargar el CSV."}

    df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
    teams = sorted(set(df["HomeTeam"].unique()) | set(df["AwayTeam"].unique()))

    team_stats = []
    for t in teams:
        home = df[df["HomeTeam"] == t]
        away = df[df["AwayTeam"] == t]
        pj = len(home) + len(away)
        if pj == 0:
            continue

        gf = (home["FTHG"].sum() + away["FTAG"].sum()) / pj
        gc = (home["FTAG"].sum() + away["FTHG"].sum()) / pj
        corners_f = (home.get("HC", pd.Series(0)).fillna(0).sum() + away.get("AC", pd.Series(0)).fillna(0).sum()) / pj
        corners_c = (home.get("AC", pd.Series(0)).fillna(0).sum() + away.get("HC", pd.Series(0)).fillna(0).sum()) / pj
        fouls_f = (home.get("HF", pd.Series(0)).fillna(0).sum() + away.get("AF", pd.Series(0)).fillna(0).sum()) / pj
        fouls_c = (home.get("AF", pd.Series(0)).fillna(0).sum() + away.get("HF", pd.Series(0)).fillna(0).sum()) / pj
        shots = (home.get("HS", pd.Series(0)).fillna(0).sum() + away.get("AS", pd.Series(0)).fillna(0).sum()) / pj
        sot = (home.get("HST", pd.Series(0)).fillna(0).sum() + away.get("AST", pd.Series(0)).fillna(0).sum()) / pj
        yellows = (home.get("HY", pd.Series(0)).fillna(0).sum() + away.get("AY", pd.Series(0)).fillna(0).sum()) / pj

        # Porcentaje Over 2.5 goles y Over 9.5 córners
        total_goals = list(home["FTHG"] + home["FTAG"]) + list(away["FTHG"] + away["FTAG"])
        over25 = sum(1 for g in total_goals if g > 2.5) / pj * 100
        total_corners = list(home.get("HC", 0).fillna(0) + home.get("AC", 0).fillna(0)) + list(away.get("HC", 0).fillna(0) + away.get("AC", 0).fillna(0))
        over95_c = sum(1 for c in total_corners if c > 9.5) / pj * 100

        team_stats.append({
            "team": t,
            "pj": int(pj),
            "gf": round(float(gf), 2),
            "gc": round(float(gc), 2),
            "corners_f": round(float(corners_f), 2),
            "corners_c": round(float(corners_c), 2),
            "fouls_f": round(float(fouls_f), 2),
            "fouls_c": round(float(fouls_c), 2),
            "shots": round(float(shots), 2),
            "sot": round(float(sot), 2),
            "yellows": round(float(yellows), 2),
            "over25": round(float(over25), 1),
            "over95_c": round(float(over95_c), 1),
        })

    # Últimos 10 partidos registrados
    recent = df.tail(10).iloc[::-1]
    matches = []
    for _, row in recent.iterrows():
        matches.append({
            "date": str(row.get("Date", "")),
            "home": str(row["HomeTeam"]),
            "away": str(row["AwayTeam"]),
            "score": f"{int(row['FTHG'])} - {int(row['FTAG'])}",
            "corners": f"{int(row.get('HC', 0) or 0)} - {int(row.get('AC', 0) or 0)}",
            "fouls": f"{int(row.get('HF', 0) or 0)} - {int(row.get('AF', 0) or 0)}",
            "sot": f"{int(row.get('HST', 0) or 0)} - {int(row.get('AST', 0) or 0)}",
            "yellows": f"{int(row.get('HY', 0) or 0)} - {int(row.get('AY', 0) or 0)}",
        })

    team_stats.sort(key=lambda x: x["gf"], reverse=True)
    return {
        "season": season_used,
        "teams": team_stats,
        "matches": matches,
    }


def fetch_nba():
    """Descarga clasificación y medias reales de la NBA desde la API pública de ESPN."""
    standings_url = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
    scoreboard_url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
    teams = []
    matches = []

    try:
        r = requests.get(standings_url, headers=HEADERS, timeout=20)
        if r.status_code == 200:
            data = r.json()
            for conf in data.get("children", []):
                for entry in conf.get("standings", {}).get("entries", []):
                    t_name = entry.get("team", {}).get("displayName", "N/A")
                    stats_map = {s["name"]: s.get("value", 0) for s in entry.get("stats", [])}
                    wins = int(stats_map.get("wins", 0))
                    losses = int(stats_map.get("losses", 0))
                    pj = wins + losses
                    ppg = float(stats_map.get("avgPointsFor", 0))
                    oppg = float(stats_map.get("avgPointsAgainst", 0))
                    win_pct = float(stats_map.get("winPercent", 0)) * 100
                    if pj > 0:
                        teams.append({
                            "team": t_name,
                            "pj": pj,
                            "w": wins,
                            "l": losses,
                            "win_pct": round(win_pct, 1),
                            "ppg": round(ppg, 1),
                            "oppg": round(oppg, 1),
                            "total_avg": round(ppg + oppg, 1),
                            "diff": round(ppg - oppg, 1),
                        })
    except Exception as e:
        print(f"NBA standings error: {e}")

    try:
        r = requests.get(scoreboard_url, headers=HEADERS, timeout=20)
        if r.status_code == 200:
            data = r.json()
            for ev in data.get("events", []):
                comp = ev.get("competitions", [{}])[0]
                competitors = comp.get("competitors", [])
                if len(competitors) == 2:
                    home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
                    away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
                    status = ev.get("status", {}).get("type", {}).get("shortDetail", "")
                    matches.append({
                        "date": ev.get("date", "")[:10],
                        "status": status,
                        "home": home.get("team", {}).get("shortDisplayName", ""),
                        "away": away.get("team", {}).get("shortDisplayName", ""),
                        "score": f"{home.get('score', '-')} - {away.get('score', '-')}",
                    })
    except Exception as e:
        print(f"NBA scoreboard error: {e}")

    teams.sort(key=lambda x: x["total_avg"], reverse=True)
    return {
        "season": "Actual (ESPN)",
        "teams": teams,
        "matches": matches,
    }


def fetch_nba_players_recent(days_back=7):
    """Promedia puntos, triples y tiros de campo de los últimos partidos NBA via ESPN."""
    stats_acc = {}
    today = datetime.now(timezone.utc)

    for d in range(1, days_back + 1):
        date_str = (today - timedelta(days=d)).strftime("%Y%m%d")
        sb_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={date_str}"
        try:
            sb = requests.get(sb_url, headers=HEADERS, timeout=15).json()
            for ev in sb.get("events", []):
                status = ev.get("status", {}).get("type", {}).get("name", "")
                if "FINAL" not in status.upper():
                    continue
                ev_id = ev.get("id")
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={ev_id}"
                data = requests.get(sum_url, headers=HEADERS, timeout=15).json()
                for team_box in data.get("boxscore", {}).get("players", []):
                    team_name = team_box.get("team", {}).get("shortDisplayName", "")
                    stat_blocks = team_box.get("statistics", [])
                    if not stat_blocks:
                        continue
                    labels = stat_blocks[0].get("labels", [])
                    idx_pts = labels.index("PTS") if "PTS" in labels else -1
                    idx_fg = labels.index("FG") if "FG" in labels else -1
                    idx_3pt = labels.index("3PT") if "3PT" in labels else -1
                    idx_reb = labels.index("REB") if "REB" in labels else -1
                    idx_ast = labels.index("AST") if "AST" in labels else -1

                    for ath in stat_blocks[0].get("athletes", []):
                        name = ath.get("athlete", {}).get("displayName", "")
                        s = ath.get("stats", [])
                        if not name or not s or len(s) <= max(idx_pts, idx_fg, idx_3pt):
                            continue
                        try:
                            pts = float(s[idx_pts]) if idx_pts >= 0 else 0
                            fg_m, fg_a = map(float, s[idx_fg].split("-")) if idx_fg >= 0 and "-" in s[idx_fg] else (0, 0)
                            t_m, t_a = map(float, s[idx_3pt].split("-")) if idx_3pt >= 0 and "-" in s[idx_3pt] else (0, 0)
                            reb = float(s[idx_reb]) if idx_reb >= 0 else 0
                            ast = float(s[idx_ast]) if idx_ast >= 0 else 0
                        except ValueError:
                            continue

                        if name not in stats_acc:
                            stats_acc[name] = {
                                "name": name, "team": team_name, "g": 0,
                                "pts": 0, "fgm": 0, "fga": 0, "3pm": 0, "3pa": 0, "reb": 0, "ast": 0
                            }
                        p = stats_acc[name]
                        p["g"] += 1
                        p["pts"] += pts
                        p["fgm"] += fg_m
                        p["fga"] += fg_a
                        p["3pm"] += t_m
                        p["3pa"] += t_a
                        p["reb"] += reb
                        p["ast"] += ast
        except Exception as e:
            print(f"NBA players {date_str} error: {e}")

    players = []
    for p in stats_acc.values():
        g = p["g"]
        if g < 2:
            continue
        players.append({
            "name": p["name"],
            "team": p["team"],
            "games": g,
            "pts": round(p["pts"] / g, 1),
            "fgm": round(p["fgm"] / g, 1),
            "fga": round(p["fga"] / g, 1),
            "t3m": round(p["3pm"] / g, 1),
            "t3a": round(p["3pa"] / g, 1),
            "reb": round(p["reb"] / g, 1),
            "ast": round(p["ast"] / g, 1),
        })
    players.sort(key=lambda x: x["pts"], reverse=True)
    return players


def fetch_acb():
    """Lee la clasificación de la ACB desde Eurobasket/acb.com con diagnóstico."""
    teams = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    }

    # Fuente 1: Eurobasket
    try:
        url_eb = "https://www.eurobasket.com/Spain/basketball-Liga-Endesa-Standings.aspx"
        r = requests.get(url_eb, headers=headers, timeout=20)
        print(f"ACB Eurobasket HTTP: {r.status_code}, bytes: {len(r.text)}")
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for table in soup.find_all("table"):
                rows = table.find_all("tr")
                if len(rows) < 12:
                    continue
                for row in rows:
                    cols = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
                    if len(cols) >= 8 and cols[0].replace(".", "").isdigit():
                        try:
                            name = cols[1]
                            pj = int(cols[2])
                            w = int(cols[3])
                            l = int(cols[4])
                            floats = []
                            for x in cols[5:]:
                                x_clean = x.replace(",", ".")
                                try:
                                    val = float(x_clean)
                                    if 55 <= val <= 120:
                                        floats.append(val)
                                except ValueError:
                                    pass
                            ppg = round(floats[0], 1) if len(floats) >= 1 else 0.0
                            oppg = round(floats[1], 1) if len(floats) >= 2 else 0.0
                            if pj > 0 and ppg > 0:
                                teams.append({
                                    "team": name,
                                    "pj": pj,
                                    "w": w,
                                    "l": l,
                                    "ppg": ppg,
                                    "oppg": oppg,
                                    "total_avg": round(ppg + oppg, 1),
                                    "diff": round(ppg - oppg, 1),
                                })
                        except ValueError:
                            continue
                if len(teams) >= 10:
                    break
    except Exception as e:
        print(f"ACB Eurobasket error: {e}")

    # Fuente 2: respaldo en acb.com
    if not teams:
        try:
            url_acb = "https://www.acb.com/resultados-clasificacion/ver"
            r = requests.get(url_acb, headers=headers, timeout=20)
            print(f"ACB oficial HTTP: {r.status_code}, bytes: {len(r.text)}")
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                table = soup.find("table")
                if table:
                    for row in table.find_all("tr")[1:]:
                        cols = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
                        if len(cols) >= 7:
                            try:
                                name = cols[1]
                                pj = int(cols[2])
                                w = int(cols[3])
                                l = int(cols[4])
                                pf = int(cols[5])
                                pc = int(cols[6])
                                ppg = round(pf / pj, 1) if pj else 0
                                oppg = round(pc / pj, 1) if pj else 0
                                teams.append({
                                    "team": name,
                                    "pj": pj,
                                    "w": w,
                                    "l": l,
                                    "ppg": ppg,
                                    "oppg": oppg,
                                    "total_avg": round(ppg + oppg, 1),
                                    "diff": round(ppg - oppg, 1),
                                })
                            except ValueError:
                                continue
        except Exception as e:
            print(f"ACB oficial error: {e}")

    print(f"ACB equipos encontrados: {len(teams)}")
    return {
        "season": "Liga Endesa",
        "teams": teams,
        "matches": [],
        "note": "" if teams else "No se pudo leer la tabla de ACB automáticamente (revisa el log en Actions)."
    }


def main():
    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"),
        "laliga": fetch_laliga(),
        "nba": fetch_nba(),
        "nba_players": fetch_nba_players_recent(7),
        "acb": fetch_acb(),
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("data.json actualizado correctamente.")


if __name__ == "__main__":
    main()
