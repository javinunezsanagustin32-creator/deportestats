import json
import io
import re
from datetime import datetime, timezone, timedelta
import requests
import pandas as pd
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}


def safe_col_sum(df, col):
    if col in df.columns:
        return df[col].fillna(0).sum()
    return 0.0


def safe_col_series(df, col):
    if col in df.columns:
        return df[col].fillna(0)
    return pd.Series(0, index=df.index)


def _calc_streak_and_form(results_list, for_list, against_list, n=5):
    """Calcula racha (ej. WWDWW), % de puntos/victorias de racha y diferencia reciente en últimos n partidos."""
    if not results_list:
        return "", 0.0, 0.0
    sub_r = results_list[-n:]
    sub_f = for_list[-n:]
    sub_a = against_list[-n:]
    streak_str = "".join(sub_r)
    pts_earned = sum(3 if r == "W" else (1 if r == "D" else 0) for r in sub_r)
    max_pts = len(sub_r) * 3 if len(sub_r) else 1
    form_pct = round((pts_earned / max_pts) * 100, 1)
    recent_diff = round(sum(f - a for f, a in zip(sub_f, sub_a)) / len(sub_r), 2)
    return streak_str, form_pct, recent_diff


def _fetch_football_league(league_label, csv_codes):
    """Descarga datos de toda la temporada desde football-data.co.uk con desglose local/visitante y racha."""
    seasons = ["2627", "2526", "2425"]
    season_labels = {
        "2627": "2026-27 (Temp. completa)",
        "2526": "2025-26 (Temp. completa)",
        "2425": "2024-25 (Temp. completa)",
    }
    df = None
    season_used = ""

    for code in csv_codes:
        for s in seasons:
            url = f"https://www.football-data.co.uk/mmz4281/{s}/{code}.csv"
            try:
                r = requests.get(url, headers=HEADERS, timeout=20)
                if r.status_code == 200 and "HomeTeam" in r.text:
                    temp_df = pd.read_csv(io.StringIO(r.text)).dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                    if not temp_df.empty:
                        df = temp_df.reset_index(drop=True)
                        season_used = season_labels.get(s, s)
                        break
            except Exception as e:
                print(f"{league_label} {s} ({code}) error: {e}")
        if df is not None and not df.empty:
            break

    if df is None or df.empty:
        return {"season": "No disponible", "teams": [], "matches": [], "error": "No se pudo descargar el CSV."}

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

        home_pj = len(home)
        away_pj = len(away)
        home_gf = (home["FTHG"].sum() / home_pj) if home_pj else gf
        home_gc = (home["FTAG"].sum() / home_pj) if home_pj else gc
        away_gf = (away["FTAG"].sum() / away_pj) if away_pj else gf
        away_gc = (away["FTAG"].sum() / away_pj) if away_pj else gc

        ht_gf = (safe_col_sum(home, "HTHG") + safe_col_sum(away, "HTAG")) / pj
        ht_gc = (safe_col_sum(home, "HTAG") + safe_col_sum(away, "HTHG")) / pj

        corners_f = (safe_col_sum(home, "HC") + safe_col_sum(away, "AC")) / pj
        corners_c = (safe_col_sum(home, "AC") + safe_col_sum(away, "HC")) / pj
        fouls_f = (safe_col_sum(home, "HF") + safe_col_sum(away, "AF")) / pj
        fouls_c = (safe_col_sum(home, "AF") + safe_col_sum(away, "HF")) / pj

        shots = (safe_col_sum(home, "HS") + safe_col_sum(away, "AS")) / pj
        shots_c = (safe_col_sum(home, "AS") + safe_col_sum(away, "HS")) / pj
        sot = (safe_col_sum(home, "HST") + safe_col_sum(away, "AST")) / pj
        sot_c = (safe_col_sum(home, "AST") + safe_col_sum(away, "HST")) / pj

        yellows = (safe_col_sum(home, "HY") + safe_col_sum(away, "AY")) / pj
        yellows_c = (safe_col_sum(home, "AY") + safe_col_sum(away, "HY")) / pj
        reds = (safe_col_sum(home, "HR") + safe_col_sum(away, "AR")) / pj
        reds_c = (safe_col_sum(home, "AR") + safe_col_sum(away, "HR")) / pj

        total_goals = list(home["FTHG"] + home["FTAG"]) + list(away["FTHG"] + away["FTAG"])
        over15 = sum(1 for g in total_goals if g > 1.5) / pj * 100
        over25 = sum(1 for g in total_goals if g > 2.5) / pj * 100
        over35 = sum(1 for g in total_goals if g > 3.5) / pj * 100

        btts_list = list((home["FTHG"] > 0) & (home["FTAG"] > 0)) + list((away["FTHG"] > 0) & (away["FTAG"] > 0))
        btts = sum(1 for x in btts_list if x) / pj * 100

        total_corners = list(safe_col_series(home, "HC") + safe_col_series(home, "AC")) + list(
            safe_col_series(away, "HC") + safe_col_series(away, "AC")
        )
        over85_c = sum(1 for c in total_corners if c > 8.5) / pj * 100
        over95_c = sum(1 for c in total_corners if c > 9.5) / pj * 100
        over105_c = sum(1 for c in total_corners if c > 10.5) / pj * 100

        total_cards_list = (
            list(
                safe_col_series(home, "HY")
                + safe_col_series(home, "AY")
                + safe_col_series(home, "HR")
                + safe_col_series(home, "AR")
            )
            + list(
                safe_col_series(away, "HY")
                + safe_col_series(away, "AY")
                + safe_col_series(away, "HR")
                + safe_col_series(away, "AR")
            )
        )
        cards_total = sum(total_cards_list) / pj
        over45_cards = sum(1 for c in total_cards_list if c > 4.5) / pj * 100

        t_matches = df[(df["HomeTeam"] == t) | (df["AwayTeam"] == t)]
        res_seq, gf_seq, gc_seq = [], [], []
        for _, mrow in t_matches.iterrows():
            if mrow["HomeTeam"] == t:
                f_val, a_val = float(mrow["FTHG"]), float(mrow["FTAG"])
            else:
                f_val, a_val = float(mrow["FTAG"]), float(mrow["FTHG"])
            gf_seq.append(f_val)
            gc_seq.append(a_val)
            if f_val > a_val:
                res_seq.append("W")
            elif f_val < a_val:
                res_seq.append("L")
            else:
                res_seq.append("D")

        streak_str, form_pct, recent_diff = _calc_streak_and_form(res_seq, gf_seq, gc_seq, n=5)

        team_stats.append({
            "team": t,
            "pj": int(pj),
            "gf": round(float(gf), 2),
            "gc": round(float(gc), 2),
            "home_gf": round(float(home_gf), 2),
            "home_gc": round(float(home_gc), 2),
            "away_gf": round(float(away_gf), 2),
            "away_gc": round(float(away_gc), 2),
            "streak": streak_str,
            "form_pct": form_pct,
            "recent_diff": recent_diff,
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
    print(f"{league_label} {season_used}: {len(teams)} equipos, {len(df)} partidos totales.")
    return {
        "season": season_used,
        "teams": team_stats,
        "matches": matches,
    }


def fetch_laliga():
    return _fetch_football_league("LaLiga", ["SP1"])


def fetch_premier():
    return _fetch_football_league("Premier League", ["E0"])


def _fetch_football_players_espn(league_label, sport_slug, days_back=90, min_games=1):
    """Recopila estadísticas por jugador desde ESPN en una ventana amplia de días."""
    stats_acc = {}
    today = datetime.now(timezone.utc)

    for d in range(1, days_back + 1):
        date_str = (today - timedelta(days=d)).strftime("%Y%m%d")
        sb_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{sport_slug}/scoreboard?dates={date_str}"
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
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{sport_slug}/summary?event={ev_id}"
                sr = requests.get(sum_url, headers=HEADERS, timeout=15)
                if sr.status_code != 200:
                    continue
                data = sr.json()
                for roster_block in data.get("rosters", []):
                    team_name = roster_block.get("team", {}).get(
                        "shortDisplayName", roster_block.get("team", {}).get("displayName", "")
                    )
                    for entry in roster_block.get("roster", []):
                        name = entry.get("athlete", {}).get("displayName", "")
                        if not name:
                            continue
                        st_list = entry.get("stats", [])
                        if not st_list:
                            continue
                        st_map = {s.get("name", ""): s.get("value", 0) for s in st_list if isinstance(s, dict)}
                        played = entry.get("starter", False) or any(
                            float(st_map.get(k, 0) or 0) > 0
                            for k in ["totalShots", "shotsOnTarget", "foulsCommitted", "totalGoals", "yellowCards"]
                        )
                        if not played:
                            continue

                        if name not in stats_acc:
                            stats_acc[name] = {
                                "name": name,
                                "team": team_name,
                                "g": 0,
                                "goals": 0,
                                "assists": 0,
                                "shots": 0,
                                "sot": 0,
                                "fouls_c": 0,
                                "fouls_s": 0,
                                "yellows": 0,
                                "reds": 0,
                            }
                        p = stats_acc[name]
                        p["team"] = team_name or p.get("team", "")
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
            print(f"{league_label} players {date_str} error: {e}")

    players = []
    for p in stats_acc.values():
        g = p["g"]
        if g < min_games:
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
    print(f"{league_label} jugadores encontrados (últ. {days_back}d, min {min_games} PJ): {len(players)}")
    return players


def fetch_laliga_players_recent(days_back=90, min_games=1):
    return _fetch_football_players_espn("LaLiga", "esp.1", days_back=days_back, min_games=min_games)


def fetch_premier_players_recent(days_back=90, min_games=1):
    return _fetch_football_players_espn("Premier League", "eng.1", days_back=days_back, min_games=min_games)


def _extract_splits_home_away(entry, fallback_ppg, fallback_oppg):
    """Intenta extraer medias en casa y fuera desde splits de ESPN si existen."""
    home_ppg, home_oppg = fallback_ppg, fallback_oppg
    away_ppg, away_oppg = fallback_ppg, fallback_oppg

    splits = entry.get("splits", {}).get("categories", [])
    for cat in splits:
        for sp in cat.get("splits", []):
            sname = (sp.get("name") or sp.get("displayName") or "").lower()
            smap = {s.get("name"): s.get("value") for s in sp.get("stats", []) if s.get("value") is not None}
            pf = smap.get("avgPointsFor")
            pc = smap.get("avgPointsAgainst")
            if pf is not None and pc is not None:
                if "home" in sname or ("vs" in sname and "at" not in sname):
                    home_ppg, home_oppg = round(float(pf), 1), round(float(pc), 1)
                elif "road" in sname or "away" in sname or "at " in sname:
                    away_ppg, away_oppg = round(float(pf), 1), round(float(pc), 1)

    return home_ppg, home_oppg, away_ppg, away_oppg


def fetch_nba():
    """Descarga clasificación, local/visitante y racha reciente de la NBA desde ESPN."""
    standings_url = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
    scoreboard_url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
    teams = []
    matches = []
    recent_by_team = {}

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
                    h_name = home.get("team", {}).get("displayName", "")
                    a_name = away.get("team", {}).get("displayName", "")
                    matches.append({
                        "date": ev.get("date", "")[:10],
                        "status": status,
                        "home": home.get("team", {}).get("shortDisplayName", h_name),
                        "away": away.get("team", {}).get("shortDisplayName", a_name),
                        "score": f"{home.get('score', '-')} - {away.get('score', '-')}",
                    })
                    for c_obj, opp_obj in [(home, away), (away, home)]:
                        t_full = c_obj.get("team", {}).get("displayName", "")
                        if not t_full:
                            continue
                        try:
                            s_for = float(c_obj.get("score"))
                            s_ag = float(opp_obj.get("score"))
                            res_ch = "W" if s_for > s_ag else ("L" if s_for < s_ag else "D")
                            recent_by_team.setdefault(t_full, []).append((res_ch, s_for, s_ag))
                        except (ValueError, TypeError):
                            pass
    except Exception as e:
        print(f"NBA scoreboard error: {e}")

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
                    ppg = round(float(stats_map.get("avgPointsFor", 0)), 1)
                    oppg = round(float(stats_map.get("avgPointsAgainst", 0)), 1)
                    win_pct = round(float(stats_map.get("winPercent", 0)) * 100, 1)

                    h_ppg, h_oppg, a_ppg, a_oppg = _extract_splits_home_away(entry, ppg, oppg)

                    seq_items = recent_by_team.get(t_name, [])
                    streak_str, form_pct, recent_diff = _calc_streak_and_form(
                        [x[0] for x in seq_items],
                        [x[1] for x in seq_items],
                        [x[2] for x in seq_items],
                        n=5,
                    )
                    if not streak_str and "streak" in stats_map:
                        st_val = stats_map.get("streak", 0)
                        if st_val > 0:
                            streak_str = f"W{int(st_val)}"
                        elif st_val < 0:
                            streak_str = f"L{abs(int(st_val))}"

                    if pj > 0:
                        teams.append({
                            "team": t_name,
                            "pj": pj,
                            "w": wins,
                            "l": losses,
                            "win_pct": win_pct,
                            "ppg": ppg,
                            "oppg": oppg,
                            "home_ppg": h_ppg,
                            "home_oppg": h_oppg,
                            "away_ppg": a_ppg,
                            "away_oppg": a_oppg,
                            "streak": streak_str,
                            "form_pct": form_pct,
                            "recent_diff": recent_diff,
                            "total_avg": round(ppg + oppg, 1),
                            "diff": round(ppg - oppg, 1),
                        })
    except Exception as e:
        print(f"NBA standings error: {e}")

    teams.sort(key=lambda x: x["total_avg"], reverse=True)
    return {
        "season": "Actual (ESPN)",
        "teams": teams,
        "matches": matches,
    }


def fetch_nba_players_season(max_pages=8, min_games=5):
    """Obtiene las medias de temporada NBA desde ESPN y exige un mínimo de partidos."""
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

                g = int(
                    get_val(cats, "general", "gamesPlayed", 0)
                    or get_val(cats, "offensive", "gamesPlayed", 0)
                )
                if g < min_games:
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

    print(f"NBA jugadores temporada encontrados (min {min_games} PJ): {len(players)}")
    players.sort(key=lambda x: x["pts"], reverse=True)
    return players


def _parse_num(val_str):
    """Convierte números con miles/decimales europeos o anglosajones a float."""
    if val_str is None:
        return None
    s = str(val_str).replace("%", "").replace("+", "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        s = s.replace(".", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _build_acb_entry(name, pj, w, l, raw_pf, raw_pc, streak=""):
    """Convierte acumulados o promedios a media por partido y valida rangos reales de ACB."""
    if pj <= 0 or w < 0 or l < 0 or (w + l) > pj + 2:
        return None
    if raw_pf is None or raw_pc is None:
        return None

    ppg = (raw_pf / pj) if raw_pf > 120 else raw_pf
    oppg = (raw_pc / pj) if raw_pc > 120 else raw_pc

    if not (60.0 <= ppg <= 115.0) or not (60.0 <= oppg <= 115.0):
        return None

    return {
        "team": name.strip(),
        "pj": int(pj),
        "w": int(w),
        "l": int(l),
        "ppg": round(float(ppg), 1),
        "oppg": round(float(oppg), 1),
        "home_ppg": round(float(ppg), 1),
        "home_oppg": round(float(oppg), 1),
        "away_ppg": round(float(ppg), 1),
        "away_oppg": round(float(oppg), 1),
        "streak": streak,
        "form_pct": round((w / pj) * 100, 1) if pj else 0.0,
        "recent_diff": round(float(ppg - oppg), 2),
        "total_avg": round(float(ppg + oppg), 1),
        "diff": round(float(ppg - oppg), 1),
    }


def fetch_acb():
    """Obtiene PF y PC reales por partido de Liga Endesa evitando columnas desplazadas."""
    teams = []

    try:
        r = requests.get("https://www.rincondelmanager.com/smgr/clasificacion.php", headers=HEADERS, timeout=20)
        print(f"ACB RDM HTTP: {r.status_code}, bytes: {len(r.text)}")
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for table in soup.find_all("table"):
                parsed = []
                for row in table.find_all("tr")[1:]:
                    cols = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
                    if len(cols) >= 8:
                        name = cols[1]
                        pj_v = _parse_num(cols[2])
                        w_v = _parse_num(cols[3])
                        l_v = _parse_num(cols[4])
                        pf_v = _parse_num(cols[6])
                        pc_v = _parse_num(cols[7])
                        if pj_v and w_v is not None and l_v is not None:
                            item = _build_acb_entry(name, int(pj_v), int(w_v), int(l_v), pf_v, pc_v)
                            if item:
                                parsed.append(item)
                if len(parsed) >= 12:
                    teams = parsed
                    break
    except Exception as e:
        print(f"ACB RDM error: {e}")

    if not teams:
        try:
            url_eb = "https://www.eurobasket.com/Spain/basketball-Liga-Endesa-Standings.aspx"
            r = requests.get(url_eb, headers=HEADERS, timeout=20)
            print(f"ACB Eurobasket HTTP: {r.status_code}, bytes: {len(r.text)}")
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                for table in soup.find_all("table"):
                    rows = table.find_all("tr")
                    if len(rows) < 12:
                        continue
                    headers_row = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th", "td"])]
                    idx_pf = next((i for i, h in enumerate(headers_row) if h in ("pf", "pts", "ppg", "for")), -1)
                    idx_pa = next((i for i, h in enumerate(headers_row) if h in ("pa", "pc", "oppg", "against", "opp")), -1)
                    if idx_pf == -1 or idx_pa == -1:
                        continue

                    parsed = []
                    for row in rows[1:]:
                        cols = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
                        if len(cols) > max(4, idx_pf, idx_pa) and cols[0].replace(".", "").isdigit():
                            name = cols[1]
                            pj_v = _parse_num(cols[2])
                            w_v = _parse_num(cols[3])
                            l_v = _parse_num(cols[4])
                            pf_v = _parse_num(cols[idx_pf])
                            pc_v = _parse_num(cols[idx_pa])
                            if pj_v and w_v is not None and l_v is not None:
                                item = _build_acb_entry(name, int(pj_v), int(w_v), int(l_v), pf_v, pc_v)
                                if item:
                                    parsed.append(item)
                    if len(parsed) >= 12:
                        teams = parsed
                        break
        except Exception as e:
            print(f"ACB Eurobasket error: {e}")

    print(f"ACB equipos encontrados: {len(teams)}")
    return {
        "season": "Liga Endesa",
        "teams": teams,
        "matches": [],
        "note": "" if teams else "No se pudo leer la tabla de ACB con columnas fiables.",
    }


def main():
    output = {
        "updated_at": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"),
        "laliga": fetch_laliga(),
        "laliga_players": fetch_laliga_players_recent(days_back=90, min_games=1),
        "premier": fetch_premier(),
        "premier_players": fetch_premier_players_recent(days_back=90, min_games=1),
        "nba": fetch_nba(),
        "nba_players": fetch_nba_players_season(max_pages=8, min_games=5),
        "acb": fetch_acb(),
    }
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("data.json actualizado correctamente.")


if __name__ == "__main__":
    main()
