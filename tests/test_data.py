import pandas as pd
import pytest

from lineproof.data import parse_mirror_csv, slugify


HEADER = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HS,AS,HST,AST,HC,AC,HF,AF,HY,AY,HR,AR,"
    "PSH,PSD,PSA,PSCH,PSCD,PSCA,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA,"
    "P>2.5,P<2.5,PC>2.5,PC<2.5,Avg>2.5,Avg<2.5,AvgC>2.5,AvgC<2.5,"
    "AHh,PAHH,PAHA,AHCh,PCAHH,PCAHA,AvgAHH,AvgAHA,AvgCAHH,AvgCAHA"
)
ROW_ONE = (
    "E0,09/08/2019,20:00,Liverpool,Norwich,4,1,H,2,0,15,5,7,2,8,3,10,12,1,2,0,0,"
    "1.25,7.0,13.0,1.28,6.5,11.0,1.26,7.2,13.5,1.29,6.6,11.5,"
    "1.80,2.05,1.85,2.00,1.82,2.02,1.86,1.98,"
    "-1.5,1.95,1.90,-1.75,2.05,1.80,1.98,1.88,2.08,1.80"
)
ROW_TWO = (
    "E0,10/08/2019,15:00,West Ham,Man City,0,5,A,0,2,6,18,2,10,2,9,11,8,2,1,0,0,"
    "6.5,4.8,1.48,7.0,5.0,1.45,6.6,4.9,1.47,6.8,4.9,1.46,"
    "3.4,1.32,3.5,1.30,3.45,1.31,3.55,1.28,"
    "1.25,1.90,1.95,1.5,1.85,2.00,1.92,1.92,1.88,2.00"
)


def test_parse_mirror_csv_builds_canonical_columns():
    df = parse_mirror_csv("\n".join([HEADER, ROW_ONE, ROW_TWO]), league="E0", season_code="1920")
    assert len(df) == 2
    assert list(df["home_team"]) == ["Liverpool", "West Ham"]
    assert list(df["season"]) == ["2019-20", "2019-20"]
    assert df["season_start"].iloc[0] == 2019
    assert df["league_name"].iloc[0] == "Premier League"
    assert str(df["date"].iloc[0].date()) == "2019-08-09"
    assert df["home_goals"].iloc[0] == 4 and df["away_goals"].iloc[1] == 5
    assert df["home_ht_goals"].iloc[0] == 2 and df["away_ht_goals"].iloc[1] == 2
    assert df["ps_h"].iloc[0] == pytest.approx(1.25)
    assert df["psc_ou_over"].iloc[0] == pytest.approx(1.85)
    assert df["ah_line_open"].iloc[0] == pytest.approx(-1.5)
    assert df["ah_line_close"].iloc[1] == pytest.approx(1.5)
    assert df["home_sot"].iloc[0] == 7
    assert df["match_id"].is_unique
    assert df["match_id"].iloc[0].startswith("e0-2019-20-")


def test_parse_mirror_csv_drops_unparseable_rows_and_handles_blank_values():
    row = "E0,09/08/2019,20:00,Liverpool,Norwich,4,1,H" + "," * 44
    bad = "E0,not-a-date,20:00,A,B,x,y,H" + "," * 44
    df = parse_mirror_csv("\n".join([HEADER, row, bad]), league="E0", season_code="1920")
    assert len(df) == 1
    assert pd.isna(df["ps_h"].iloc[0])


def test_slugify_is_url_safe():
    assert slugify("Man United") == "man-united"
    assert slugify("Paris Saint-Germain") == "paris-saint-germain"
