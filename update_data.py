import json
import io
from datetime import datetime, timezone, timedelta
import requests
import pandas as pd
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
}


def safe_col_sum(df, col):
    if col in df.columns:
        return df[col].fillna(0).sum()
    return 0.0


def safe_col_series(df, col):
    if col in df.columns:
        return df[col].fillna(0)
    return pd.Series(0, index=df.index)


def fetch_laliga():
    """Descarga datos completos de LaLiga desde football-data.co.uk (goles, descanso, BTTS, tiros, córners, faltas y tarjetas)."""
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

        # Goles partido completo y descanso
        gf = (home["FTHG"].sum() + away["FTAG"].sum()) / pj
        gc = (home["FTAG"].sum() + away["FTHG"].sum()) / pj
        ht_gf = (safe_col_sum(home, "HTHG") + safe_col_sum(away, "HTAG")) / pj
        ht_gc = (safe_col_sum(home, "HTAG") + safe_col_sum(away, "HTHG")) / pj

        # Córners y faltas
        corners_f = (safe_col_sum(home, "HC") + safe_col_sum(away, "AC")) / pj
        corners_c = (safe_col_sum(home, "AC") + safe_col_sum(away, "HC")) / pj
        fouls_f = (safe_col_sum(home, "HF") + safe_col_sum(away, "AF")) / pj
        fouls_c = (safe_col_sum(home, "AF") + safe_col_sum(away, "HF")) / pj

        # Tiros
        shots = (safe_col_sum(home, "HS") + safe_col_sum(away, "AS")) / pj
        shots_c = (safe_col_sum(home, "AS") + safe_col_sum(away, "HS")) / pj
        sot = (safe_col_sum(home, "HST") + safe_col_sum(away, "AST")) / pj
        sot_c = (safe_col_sum(home, "AST") + safe_col_sum(away, "HST")) / pj

        # Tarjetas amarillas y rojas
        yellows = (safe_col_sum(home, "HY") + safe_col_sum(away, "AY")) / pj
        yellows_c = (safe_col_sum(home, "AY") + safe_col_sum(away, "HY")) / pj
        reds = (safe_col_sum(home, "HR") + safe_col_sum(away, "AR")) / pj
        reds_c = (safe_col_sum(home, "AR") + safe_col_sum(away, "HR")) / pj

        # Listas partido a partido para porcentajes Over / BTTS
        total_goals = list(home["FTHG"] + home["FTAG"]) + list(away["FTHG"] + away["FTAG"])
        over15 = sum(1 for g in total_goals if g > 1.5) / pj * 100
        over25 = sum(1 for g in total_goals if g > 2.5) / pj * 100
        over35 = sum(1 for g in total_goals if g > 3.5) / pj * 100

        btts_list = list((home["FTHG"] > 0) & (home["FTAG"] > 0)) + list((away["FTHG"] > 0) & (away["FTAG"] > 0))
        btts = sum(1 for x in btts_list if x) / pj * 100

        total_corners = list(safe_col_series(home, "HC") + safe_col_series(home, "AC")) + list(safe_col_series(away, "HC") + safe_col_series(away, "AC"))
        over85_c = sum(1 for c in total_corners if c > 8.5) / pj * 100
        over95_c = sum(1 for c in total_corners if c > 9.5) / pj * 100
        over105_c = sum(1 for c in total_corners if c > 10.5) / pj * 100

        total_cards_list = (
            list(safe_col_series(home, "HY") + safe_col_series(home, "AY") + safe_col_series(home, "HR") + safe_col_series(home, "AR"))
            + list(safe_col_series(away, "HY") + safe_col_series(away, "AY") + safe_col_series(away, "HR") + safe_col_series(away, "AR"))
        )
        cards_total = sum(total_cards_list) / pj
        over45_cards = sum(1 for c in total_cards_list if c > 4.5) / pj * 100

        team_stats.append({
            "team": t,
            "pj": int(pj),
            "gf": round(float(gf), 2),
            "gc": round(float(gc), 2),
            "ht_gf": round(float(ht_gf), 2),
            "ht_gc": round(float(ht_gc), 2),
            "ht_total": round(float(ht_gf + ht_gc), 2),
            "corners_f": round(float(corners_f), 2),
            "corners_c": round(float(corners_c), 2),
            "fouls_f": round(float(fouls_f), 2),
            "fouls_c": round(float(fouls_c), 2),
            "shots": round(float(shots), 2),
            "shots_c": round(float(shots_c), 2),
            "sot": round(float(sot), 2),
            "sot_c": round(float(sot_c), 2),
            "yellows": round(float(yellows), 2),
            "yellows_c": round(float(yellows_c), 2),
            "reds": round(float(reds), 2),
            "reds_c": round(float(reds_c), 2),
            "cards_total": round(float(cards_total), 2),
            "over15": round(float(over15), 1),
            "over25": round(float(over25), 1),
            "over35": round(float(over35), 1),
            "btts": round(float(btts), 1),
            "over85_c": round(float(over85_c), 1),
            "over95_c": round(float(over95_c), 1),
            "over105_c": round(float(over105_c), 1),
            "over45_cards": round(float(over45_cards), 1),
        })

    # Últimos 10 partidos registrados
    recent = df.tail(10).iloc[::-1]
    matches = []
    for _, row in recent.iterrows():
        hthg = row.get("HTHG", 0)
        htag = row.get("HTAG", 0)
        ht_str = f"{int(hthg)} - {int(htag)}" if pd.notna(hthg) and pd.notna(htag) else "-"
        matches.append({
            "date": str(row.get("Date", "")),
            "home": str(row["HomeTeam"]),
            "away": str(row["AwayTeam"]),
            "score": f"{int(row['FTHG'])} - {int(row['FTAG'])}",
            "ht_score": ht_str,
            "corners": f"{int(row.get('HC', 0) or 0)} - {int(row.get('AC', 0) or 0)}",
            "fouls": f"{int(row.get('HF', 0) or 0)} - {int(row.get('AF', 0) or 0)}",
            "sot": f"{int(row.get('HST', 0) or 0)} - {int(row.get('AST', 0) or 0)}",
            "yellows": f"{int(row.get('HY', 0) or 0)} - {int(row.get('AY', 0) or 0)}",
            "reds": f"{int(row.get('HR', 0) or 0)} - {int(row.get('AR', 0) or 0)}",
        })

    team_stats.sort(key=lambda x: x["gf"], reverse=True)
    return {
        "season": season_used,
        "teams": team_stats,
        "matches": matches,
    }


def fetch_laliga_players_recent(days_back=60):
    """Recopila estadísticas por jugador de LaLiga (goles, tiros, tiros a puerta, faltas, tarjetas) via ESPN."""
    stats_acc = {}
    today = datetime.now(timezone.utc)

    for d in range(1, days_back + 1):
        date_str = (today - timedelta(days=d)).strftime("%Y%m%d")
        sb_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard?dates={date_str}"
        try:
            r = requests.get(sb_url, headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            sb = r.json()
            for ev in sb.get("events", []):
                status = ev.get("status", {}).get("type", {}).get("name", "")
                if "FINAL" not in status.upper() and "FULL_TIME" not in status.upper():
                    continue
                ev_id = ev.get("id")
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/summary?event={ev_id}"
                sr = requests.get(sum_url, headers=HEADERS, timeout=15)
                if sr.status_code != 200:
                    continue
                data = sr.json()
                for roster_block in data.get("rosters", []):
                    team_name = roster_block.get("team", {}).get("shortDisplayName", roster_block.get("team", {}).get("displayName", ""))
                    for entry in roster_block.get("roster", []):
                        name = entry.get("athlete", {}).get("displayName", "")
                        if not name:
                            continue
                        st_list = entry.get("stats", [])
                        if not st_list:
                            continue
                        st_map = {s.get("name", ""): s.get("value", 0) for s in st_list if isinstance(s, dict)}
                        played = entry.get("starter", False) or any(float(st_map.get(k, 0) or 0) > 0 for k in ["totalShots", "shotsOnTarget", "foulsCommitted", "totalGoals", "yellowCards"])
                        if not played:
                            continue

                        if name not in stats_acc:
                            stats_acc[name] = {
                                "name": name, "team": team_name, "g": 0,
                                "goals": 0, "assists": 0, "shots": 0, "sot": 0,
                                "fouls_c": 0, "fouls_s": 0, "yellows": 0, "reds": 0
                            }
                        p = stats_acc[name]
                        p["g"] += 1
                        p["goals"] += float(st_map.get("totalGoals", 0) or 0)
                        p["assists"] += float(st_map.get("goalAssists", 0) or 0)
                        p["shots"] += float(st_map.get("totalShots", 0) or 0)
                        p["sot"] += float(st_map.get("shotsOnTarget", 0) or 0)
                        p["fouls_c"] += float(st_map.get("foulsCommitted", 0) or 0)
                        p["fouls_s"] += float(st_map.get("foulsSuffered", 0) or 0)
                        p["yellows"] += float(st_map.get("yellowCards", 0) or 0)
                        p["reds"] += float(st_map.get("redCards", 0) or 0)
        except Exception as e:
            print(f"LaLiga players {date_str} error: {e}")

    players = []
    for p in stats_acc.values():
        g = p["g"]
        if g < 1:
            continue
        players.append({
            "name": p["name"],
            "team": p["team"],
            "games": g,
            "goals": round(p["goals"] / g, 2),
            "assists": round(p["assists"] / g, 2),
            "shots": round(p["shots"] / g, 2),
            "sot": round(p["sot"] / g, 2),
            "fouls_c": round(p["fouls_c"] / g, 2),
            "fouls_s": round(p["fouls_s"] / g, 2),
            "yellows": round(p["yellows"] / g, 2),
            "reds": round(p["reds"] / g, 2),
        })
    players.sort(key=lambda x: (x["sot"], x["shots"], x["goals"]), reverse=True)
    print(f"LaLiga jugadores encontrados: {len(players)}")
    return players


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


def _parse_made_att(val):
    if val and "-" in val:
        parts = val.split("-")
        return float(parts[0]), float(parts[1])
    return 0.0, 0.0


def fetch_nba_players_recent(days_back=7):
    """Respaldo: promedia stats de los últimos partidos NBA via ESPN."""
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
                    idx = {k: labels.index(k) if k in labels else -1 for k in ["PTS", "FG", "3PT", "FT", "REB", "AST", "STL", "BLK", "TO", "PF"]}

                    for ath in stat_blocks[0].get("athletes", []):
                        name = ath.get("athlete", {}).get("displayName", "")
                        s = ath.get("stats", [])
                        if not name or not s or len(s) < 5:
                            continue
                        try:
                            pts = float(s[idx["PTS"]]) if 0 <= idx["PTS"] < len(s) else 0
                            fg_m, fg_a = _parse_made_att(s[idx["FG"]]) if 0 <= idx["FG"] < len(s) else (0, 0)
                            t_m, t_a = _parse_made_att(s[idx["3PT"]]) if 0 <= idx["3PT"] < len(s) else (0, 0)
                            ft_m, ft_a = _parse_made_att(s[idx["FT"]]) if 0 <= idx["FT"] < len(s) else (0, 0)
                            reb = float(s[idx["REB"]]) if 0 <= idx["REB"] < len(s) else 0
                            ast = float(s[idx["AST"]]) if 0 <= idx["AST"] < len(s) else 0
                            stl = float(s[idx["STL"]]) if 0 <= idx["STL"] < len(s) else 0
                            blk = float(s[idx["BLK"]]) if 0 <= idx["BLK"] < len(s) else 0
                            to = float(s[idx["TO"]]) if 0 <= idx["TO"] < len(s) else 0
                            pf = float(s[idx["PF"]]) if 0 <= idx["PF"] < len(s) else 0
                        except ValueError:
                            continue

                        if name not in stats_acc:
                            stats_acc[name] = {
                                "name": name, "team": team_name, "g": 0,
                                "pts": 0, "fgm": 0, "fga": 0, "3pm": 0, "3pa": 0,
                                "ftm": 0, "fta": 0, "reb": 0, "ast": 0,
                                "stl": 0, "blk": 0, "to": 0, "pf": 0
                            }
                        p = stats_acc[name]
                        p["g"] += 1
                        p["pts"] += pts
                        p["fgm"] += fg_m
                        p["fga"] += fg_a
                        p["3pm"] += t_m
                        p["3pa"] += t_a
                        p["ftm"] += ft_m
                        p["fta"] += ft_a
                        p["reb"] += reb
                        p["ast"] += ast
                        p["stl"] += stl
                        p["blk"] += blk
                        p["to"] += to
                        p["pf"] += pf
        except Exception as e:
            print(f"NBA players {date_str} error: {e}")

    players = []
    for p in stats_acc.values():
        g = p["g"]
        if g < 2:
            continue
        pts = round(p["pts"] / g, 1)
        reb = round(p["reb"] / g, 1)
        ast = round(p["ast"] / g, 1)
        players.append({
            "name": p["name"],
            "team": p["team"],
            "games": g,
            "pts": pts,
            "fgm": round(p["fgm"] / g, 1),
            "fga": round(p["fga"] / g, 1),
            "t3m": round(p["3pm"] / g, 1),
            "t3a": round(p["3pa"] / g, 1),
            "ftm": round(p["ftm"] / g, 1),
            "fta": round(p["fta"] / g, 1),
            "reb": reb,
            "ast": ast,
            "stl": round(p["stl"] / g, 1),
            "blk": round(p["blk"] / g, 1),
            "to": round(p["to"] / g, 1),
            "pf": round(p["pf"] / g, 1),
            "pra": round(pts + reb + ast, 1),
        })
    players.sort(key=lambda x: x["pts"], reverse=True)
    print(f"NBA jugadores encontrados (respaldo 7d): {len(players)}")
    return players


def fetch_nba_players_season(max_pages=8):
    """Obtiene las medias reales de TODA la temporada NBA desde ESPN (statistics/byathlete)."""
    base_url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    players = []
    seen = set()

    for page in range(1, max_pages + 1):
        params = {
            "region": "us",
            "lang": "en",
            "contentorigin": "espn",
            "isqualified": "false",
            "page": page,
            "limit": 50,
            "sort": "offensive.avgPoints:desc",
        }
        try:
            r = requests.get(base_url, params=params, headers=HEADERS, timeout=20)
            if r.status_code != 200:
                print(f"NBA season page {page} HTTP {r.status_code}")
                break
            data = r.json()
            categories = data.get("categories", [])
            if not categories:
                break

            cat_names = {}
            for ci, cat in enumerate(categories):
                cname = cat.get("name", "")
                for si, label in enumerate(cat.get("names", [])):
                    cat_names[(cname, label)] = (ci, si)

            def get_val(cats, cname, key, default=0.0):
                pos = cat_names.get((cname, key))
                if not pos:
                    return default
                ci, si = pos
                try:
                    return float(cats[ci].get("totals", [])[si])
                except (IndexError, ValueError, TypeError):
                    return default

            athletes = data.get("athletes", [])
            if not athletes:
                break

            for item in athletes:
                ath = item.get("athlete", {})
                name = ath.get("displayName", "")
                if not name or name in seen:
                    continue
                seen.add(name)

                team_short = ath.get("teamShortName") or ath.get("teamName") or ""
                cats = item.get("categories", [])

                g = int(get_val(cats, "general", "gamesPlayed", 0))
                if g < 1:
                    continue

                pts = round(get_val(cats, "offensive", "avgPoints"), 1)
                fgm = round(get_val(cats, "offensive", "avgFieldGoalsMade"), 1)
                fga = round(get_val(cats, "offensive", "avgFieldGoalsAttempted"), 1)
                t3m = round(get_val(cats, "offensive", "avgThreePointFieldGoalsMade"), 1)
                t3a = round(get_val(cats, "offensive", "avgThreePointFieldGoalsAttempted"), 1)
                ftm = round(get_val(cats, "offensive", "avgFreeThrowsMade"), 1)
                fta = round(get_val(cats, "offensive", "avgFreeThrowsAttempted"), 1)
                reb = round(get_val(cats, "general", "avgRebounds"), 1)
                ast = round(get_val(cats, "offensive", "avgAssists"), 1)
                stl = round(get_val(cats, "defensive", "avgSteals"), 1)
                blk = round(get_val(cats, "defensive", "avgBlocks"), 1)
                to = round(get_val(cats, "offensive", "avgTurnovers"), 1)
                pf = round(get_val(cats, "general", "avgFouls"), 1)

                players.append({
                    "name": name,
                    "team": team_short,
                    "games": g,
                    "pts": pts,
                    "fgm": fgm,
                    "fga": fga,
                    "t3m": t3m,
                    "t3a": t3a,
                    "ftm": ftm,
                    "fta": fta,
                    "reb": reb,
                    "ast": ast,
                    "stl": stl,
                    "blk": blk,
                    "to": to,
                    "pf": pf,
                    "pra": round(pts + reb + ast, 1),
                })

            pag = data.get("pagination", {})
            if page >= pag.get("pages", 1):
                break
        except Exception as e:
            print(f"NBA season page {page} error: {e}")
            break

    print(f"NBA jugadores temporada encontrados: {len(players)}")
    if not players:
        print("Respaldo: usando últimos 7 días NBA...")
        return fetch_nba_players_recent(7)

    players.sort(key=lambda x: x["pts"], reverse=True)
    return players


def fetch_acb():
    """Lee la clasificación de la ACB desde Eurobasket/acb.com."""
    teams = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    }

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
        "note": "" if teams else "No se pudo leer la tabla de ACB automáticamente."
    }


def main():
    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"),
        "laliga": fetch_laliga(),
        "laliga_players": fetch_laliga_players_recent(60),
        "nba": fetch_nba(),
        "nba_players": fetch_nba_players_season(8),
        "acb": fetch_acb(),
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("data.json actualizado correctamente.")


if __name__ == "__main__":
    main()
