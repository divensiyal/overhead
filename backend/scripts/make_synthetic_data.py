"""Generate a SYNTHETIC satellite catalog in CelesTrak's CSV formats.

For offline development, tests and CI only. The numbers are invented
(loosely shaped like the real catalog: Starlink shells, debris clouds, GEO
belt) so the whole pipeline can run without network access. Production
always uses real CelesTrak data.

    python scripts/make_synthetic_data.py --out data/synthetic --scale 0.5
"""

from __future__ import annotations

import argparse
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

R_E = 6378.137
MU = 398600.4418
NOW = datetime(2026, 12, 20, tzinfo=UTC)
SATCAT_COLS = [
    "OBJECT_NAME",
    "OBJECT_ID",
    "NORAD_CAT_ID",
    "OBJECT_TYPE",
    "OPS_STATUS_CODE",
    "OWNER",
    "LAUNCH_DATE",
    "LAUNCH_SITE",
    "DECAY_DATE",
    "PERIOD",
    "INCLINATION",
    "APOGEE",
    "PERIGEE",
    "RCS",
    "DATA_STATUS_CODE",
    "ORBIT_CENTER",
    "ORBIT_TYPE",
]
GP_COLS = [
    "OBJECT_NAME",
    "OBJECT_ID",
    "EPOCH",
    "MEAN_MOTION",
    "ECCENTRICITY",
    "INCLINATION",
    "RA_OF_ASC_NODE",
    "ARG_OF_PERICENTER",
    "MEAN_ANOMALY",
    "EPHEMERIS_TYPE",
    "CLASSIFICATION_TYPE",
    "NORAD_CAT_ID",
    "ELEMENT_SET_NO",
    "REV_AT_EPOCH",
    "BSTAR",
    "MEAN_MOTION_DOT",
    "MEAN_MOTION_DDOT",
]


class Gen:
    def __init__(self, seed: int, scale: float):
        self.rng = np.random.default_rng(seed)
        self.scale = scale
        self.rows: list[dict] = []
        self.launch_counter: dict[int, int] = {}

    def n(self, count: float) -> int:
        return max(1, int(round(count * self.scale)))

    def designator(self, date: datetime) -> str:
        k = self.launch_counter.get(date.year, 0) + 1
        self.launch_counter[date.year] = k
        return f"{date.year}-{k:03d}"

    def rand_date(self, start: datetime, end: datetime) -> datetime:
        span = (end - start).total_seconds()
        return start + timedelta(seconds=float(self.rng.uniform(0, span)))

    def add(
        self,
        name,
        desig,
        piece,
        otype,
        status,
        owner,
        launch,
        site,
        apogee,
        perigee,
        inc,
        rcs=None,
        decay=None,
        entry=None,
        groups=(),
    ):
        self.rows.append(
            dict(
                OBJECT_NAME=name,
                OBJECT_ID=f"{desig}{piece}",
                OBJECT_TYPE=otype,
                OPS_STATUS_CODE=status,
                OWNER=owner,
                LAUNCH_DATE=launch,
                LAUNCH_SITE=site,
                DECAY_DATE=decay,
                APOGEE=apogee,
                PERIGEE=perigee,
                INCLINATION=inc,
                RCS=rcs,
                ENTRY=entry or launch,
                GROUPS=set(groups),
            )
        )


def piece_code(k: int) -> str:
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    out = ""
    k += 1
    while k > 0:
        k, r = divmod(k - 1, len(letters))
        out = letters[r] + out
    return out


def constellation(
    g: Gen, name, owner, site, start, end, launches, per_launch, shells, decay_frac, rcs=(0.8, 3.0), rb_decays=True
):
    for _ in range(g.n(launches)):
        date = g.rand_date(start, end)
        desig = g.designator(date)
        inc, alt = shells[g.rng.integers(len(shells))]
        for k in range(per_launch):
            decayed = g.rng.random() < decay_frac and date < NOW - timedelta(days=400)
            decay = g.rand_date(date + timedelta(days=300), NOW) if decayed else None
            a = alt + g.rng.normal(0, 3)
            status = "D" if decayed else ("+" if g.rng.random() < 0.95 else "-")
            g.add(
                f"{name}-{len(g.rows) % 100000}",
                desig,
                piece_code(k),
                "PAY",
                status,
                owner,
                date,
                site,
                a + abs(g.rng.normal(0, 2)),
                a - abs(g.rng.normal(0, 2)),
                inc + g.rng.normal(0, 0.02),
                rcs=g.rng.uniform(*rcs) if g.rng.random() < 0.5 else None,
                decay=decay,
            )
        rb_decay = date + timedelta(days=float(g.rng.uniform(5, 60))) if rb_decays else None
        if rb_decay and rb_decay > NOW:
            rb_decay = None
        g.add(
            "FALCON 9 R/B" if owner == "US" else f"{name} R/B",
            desig,
            piece_code(per_launch),
            "R/B",
            None,
            owner,
            date,
            site,
            alt,
            200,
            inc,
            rcs=10.0,
            decay=rb_decay,
        )


def build(seed: int = 42, scale: float = 1.0) -> Gen:
    g = Gen(seed, scale)
    d = lambda y, m=1, day=1: datetime(y, m, day, tzinfo=UTC)  # noqa: E731

    # Famous objects with their real catalog numbers (orbits approximated).
    g.add(
        "ISS (ZARYA)",
        "1998-067",
        "A",
        "PAY",
        "+",
        "ISS",
        d(1998, 11, 20),
        "TYMSC",
        422,
        413,
        51.64,
        rcs=400.0,
        groups=("stations", "visual"),
    )
    g.add(
        "CSS (TIANHE)",
        "2021-035",
        "A",
        "PAY",
        "+",
        "PRC",
        d(2021, 4, 29),
        "WSC",
        390,
        380,
        41.47,
        rcs=60.0,
        groups=("stations", "visual"),
    )
    g.add(
        "HST", "1990-037", "B", "PAY", "+", "US", d(1990, 4, 24), "AFETR", 525, 515, 28.47, rcs=50.0, groups=("visual",)
    )
    fixed = {"1998-067A": 25544, "2021-035A": 48274, "1990-037B": 20580}

    constellation(
        g,
        "STARLINK",
        "US",
        "AFETR",
        d(2019, 5, 24),
        NOW - timedelta(days=3),
        330,
        24,
        [(53.05, 550), (53.2, 540), (70.0, 570), (97.6, 560), (43.0, 530)],
        0.12,
    )
    constellation(
        g, "ONEWEB", "UK", "TYMSC", d(2019, 2, 27), d(2024, 10, 20), 20, 32, [(87.9, 1200)], 0.01, rb_decays=False
    )
    constellation(g, "KUIPER", "US", "AFETR", d(2025, 4, 28), NOW - timedelta(days=10), 10, 27, [(51.9, 630)], 0.0)
    constellation(
        g,
        "QIANFAN",
        "PRC",
        "TAISC",
        d(2024, 8, 6),
        NOW - timedelta(days=20),
        8,
        18,
        [(89.0, 1060), (89.0, 800)],
        0.0,
        rb_decays=False,
    )

    # Navigation constellations in MEO.
    for name, owner, site, alt, inc, count in [
        ("NAVSTAR", "US", "AFETR", 20180, 55.0, 32),
        ("COSMOS (GLONASS)", "CIS", "PLMSC", 19130, 64.8, 26),
        ("GSAT0", "ESA", "FRGUI", 23222, 56.0, 28),
        ("BEIDOU-3 M", "PRC", "XICLF", 21528, 55.0, 30),
    ]:
        for _ in range(g.n(count)):
            date = g.rand_date(d(1995), NOW)
            desig = g.designator(date)
            ok = date > d(2008) or g.rng.random() < 0.2
            g.add(
                f"{name} {len(g.rows)}",
                desig,
                "A",
                "PAY",
                "+" if ok else "-",
                owner,
                date,
                site,
                alt + 15,
                alt - 15,
                inc,
                rcs=g.rng.uniform(2, 8),
            )

    # The GEO belt: working, retired (graveyard) and their transfer-stage rocket bodies.
    owners_geo = ["US", "ITSO", "SES", "EUTE", "PRC", "CIS", "JPN", "IND", "FR", "AB", "SKOR", "BRAZ"]
    for _ in range(g.n(900)):
        date = g.rand_date(d(1975), NOW)
        desig = g.designator(date)
        owner = owners_geo[g.rng.integers(len(owners_geo))]
        working = date > d(2010) and g.rng.random() < 0.85
        alt = 35786 + (g.rng.uniform(200, 400) if not working and g.rng.random() < 0.6 else g.rng.normal(0, 15))
        inc = g.rng.uniform(0, 0.1) if working else g.rng.uniform(0, 15)
        g.add(
            f"GEOSAT {len(g.rows)}",
            desig,
            "A",
            "PAY",
            "+" if working else "-",
            owner,
            date,
            ["AFETR", "FRGUI", "XICLF", "TYMSC", "SRILR"][g.rng.integers(5)],
            alt + 10,
            alt - 10,
            inc,
            rcs=g.rng.uniform(5, 30),
            groups=("gpz-plus",),
        )
        decayed = g.rng.random() < 0.7
        g.add(
            "GTO R/B",
            desig,
            "B",
            "R/B",
            None,
            owner,
            date,
            "AFETR",
            35786,
            g.rng.uniform(180, 600),
            g.rng.uniform(5, 28),
            rcs=g.rng.uniform(8, 20),
            decay=g.rand_date(date + timedelta(days=60), NOW) if decayed and date < d(2024) else None,
        )

    # Sun-synchronous Earth observation satellites + cubesats.
    for _ in range(g.n(1600)):
        date = g.rand_date(d(1985), NOW)
        desig = g.designator(date)
        owner = ["US", "PRC", "IND", "JPN", "ESA", "FR", "CIS", "UK", "GER", "SKOR"][g.rng.integers(10)]
        alt = g.rng.uniform(450, 820)
        working = date > d(2016) and g.rng.random() < 0.75
        small = g.rng.random() < 0.5
        decay = None
        if small and alt < 560 and date < d(2022) and g.rng.random() < 0.8:
            decay = g.rand_date(date + timedelta(days=500), NOW)
        g.add(
            f"EOSAT {len(g.rows)}",
            desig,
            "A",
            "PAY",
            "D" if decay else ("+" if working else "-"),
            owner,
            date,
            ["AFWTR", "TAISC", "SRILR", "TANSC", "PLMSC", "RLLB"][g.rng.integers(6)],
            alt + g.rng.uniform(0, 15),
            alt - g.rng.uniform(0, 15),
            g.rng.uniform(97.2, 98.9),
            rcs=(g.rng.uniform(0.01, 0.09) if small else g.rng.uniform(0.5, 6)) if date < d(2021) else None,
            decay=decay,
        )

    # Old Soviet/US hardware: payloads and big upper stages in crowded 700-1000 km bands.
    for _ in range(g.n(900)):
        date = g.rand_date(d(1965), d(2000))
        desig = g.designator(date)
        inc, alt, rbname = [
            (82.9, 760, "SL-8 R/B"),
            (71.0, 840, "SL-16 R/B"),
            (74.0, 780, "SL-8 R/B"),
            (99.0, 900, "DELTA 2 R/B"),
            (81.2, 650, "SL-14 R/B"),
        ][g.rng.integers(5)]
        g.add(
            f"COSMOS {len(g.rows)}",
            desig,
            "A",
            "PAY",
            "-",
            "CIS" if inc != 99.0 else "US",
            date,
            "PLMSC" if inc != 99.0 else "AFWTR",
            alt + 20,
            alt - 20,
            inc,
            rcs=g.rng.uniform(1, 5),
        )
        g.add(
            rbname,
            desig,
            "B",
            "R/B",
            None,
            "CIS" if inc != 99.0 else "US",
            date,
            "PLMSC" if inc != 99.0 else "AFWTR",
            alt + 30,
            alt - 30,
            inc + 0.1,
            rcs=g.rng.uniform(5, 12),
            groups=("visual",) if g.rng.random() < 0.15 else (),
        )
    for _ in range(g.n(60)):  # Molniya orbits (HEO)
        date = g.rand_date(d(1970), d(2015))
        g.add(
            f"MOLNIYA {len(g.rows)}",
            g.designator(date),
            "A",
            "PAY",
            "-",
            "CIS",
            date,
            "PLMSC",
            39800,
            g.rng.uniform(500, 1500),
            63.4,
            rcs=g.rng.uniform(2, 6),
        )

    # Debris clouds from famous breakups (catalogued after the event date).
    clouds = [
        (
            "FENGYUN 1C DEB",
            "1999-025",
            "PRC",
            d(1999, 5, 10),
            d(2007, 1, 11),
            850,
            130,
            98.6,
            2700,
            0.18,
            "fengyun-1c-debris",
        ),
        (
            "COSMOS 2251 DEB",
            "1993-036",
            "CIS",
            d(1993, 6, 16),
            d(2009, 2, 10),
            790,
            90,
            74.0,
            1600,
            0.5,
            "cosmos-2251-debris",
        ),
        (
            "IRIDIUM 33 DEB",
            "1997-051",
            "US",
            d(1997, 9, 14),
            d(2009, 2, 10),
            780,
            80,
            86.4,
            630,
            0.6,
            "iridium-33-debris",
        ),
        ("COSMOS 1408 DEB", "1982-092", "CIS", d(1982, 9, 16), d(2021, 11, 15), 480, 40, 82.6, 1800, 0.96, None),
        ("NOAA 17 DEB", "2002-032", "US", d(2002, 6, 24), d(2021, 3, 10), 800, 60, 98.7, 120, 0.1, None),
        ("CZ-6A DEB", "2022-151", "PRC", d(2022, 11, 11), d(2024, 8, 6), 820, 40, 98.8, 700, 0.15, None),
    ]
    for name, desig, owner, launch, event, alt, spread, inc, count, decay_frac, group in clouds:
        for k in range(g.n(count)):
            mean_alt = max(200, g.rng.normal(alt, spread))
            ecc_span = abs(g.rng.normal(0, spread / 2))
            decay = g.rand_date(event + timedelta(days=60), NOW) if g.rng.random() < decay_frac else None
            entry = event + timedelta(days=float(g.rng.uniform(1, 400)))
            g.add(
                name,
                desig,
                piece_code(k + 30),
                "DEB",
                None,
                owner,
                launch,
                "TAISC",
                mean_alt + ecc_span,
                mean_alt - ecc_span,
                inc + g.rng.normal(0, 0.4),
                rcs=g.rng.lognormal(-3, 1.2),
                decay=decay,
                entry=entry,
                groups=(group,) if group else (),
            )
    # Assorted fragmentation debris and unknown objects.
    for _ in range(g.n(2500)):
        date = g.rand_date(d(1965), NOW)
        desig = g.designator(date)
        alt = g.rng.uniform(400, 1600)
        g.add(
            "DEB",
            desig,
            "Z",
            "DEB",
            None,
            ["US", "CIS", "PRC", "FR", "JPN"][g.rng.integers(5)],
            date,
            "AFETR",
            alt + g.rng.uniform(0, 300),
            alt,
            g.rng.uniform(20, 100),
            rcs=g.rng.lognormal(-2.8, 1.0),
            entry=date + timedelta(days=float(g.rng.uniform(0, 3000))),
        )
    for _ in range(g.n(250)):
        date = g.rand_date(d(1990), NOW)
        alt = g.rng.uniform(300, 1500)
        g.add(
            "OBJECT A", g.designator(date), "X", "UNK", None, "UNK", date, "AFETR", alt + 10, alt, g.rng.uniform(0, 100)
        )

    # Assign catalog numbers in order of catalog entry.
    g.rows.sort(key=lambda r: r["ENTRY"])
    used = set(fixed.values())
    nxt = 1
    for r in g.rows:
        if r["OBJECT_ID"] in fixed and r["OBJECT_NAME"] in ("ISS (ZARYA)", "CSS (TIANHE)", "HST"):
            r["NORAD_CAT_ID"] = fixed[r["OBJECT_ID"]]
            continue
        while nxt in used:
            nxt += 1
        r["NORAD_CAT_ID"] = nxt
        used.add(nxt)
        nxt += 1
    return g


def period_min(apogee, perigee):
    a = (apogee + perigee) / 2 + R_E
    return 2 * math.pi * math.sqrt(a**3 / MU) / 60


def write(g: Gen, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "gp").mkdir(exist_ok=True)
    sat_rows, gp_rows = [], []
    rng = g.rng
    for r in g.rows:
        apo, peri = float(r["APOGEE"]), float(r["PERIGEE"])
        sat_rows.append(
            {
                "OBJECT_NAME": r["OBJECT_NAME"],
                "OBJECT_ID": r["OBJECT_ID"],
                "NORAD_CAT_ID": r["NORAD_CAT_ID"],
                "OBJECT_TYPE": r["OBJECT_TYPE"],
                "OPS_STATUS_CODE": r["OPS_STATUS_CODE"] or "",
                "OWNER": r["OWNER"],
                "LAUNCH_DATE": r["LAUNCH_DATE"].date().isoformat(),
                "LAUNCH_SITE": r["LAUNCH_SITE"],
                "DECAY_DATE": r["DECAY_DATE"].date().isoformat() if r["DECAY_DATE"] else "",
                "PERIOD": f"{period_min(apo, peri):.2f}",
                "INCLINATION": f"{r['INCLINATION']:.2f}",
                "APOGEE": f"{apo:.0f}",
                "PERIGEE": f"{peri:.0f}",
                "RCS": f"{r['RCS']:.4f}" if r["RCS"] is not None else "",
                "DATA_STATUS_CODE": "",
                "ORBIT_CENTER": "EA",
                "ORBIT_TYPE": "IMP" if r["DECAY_DATE"] else "ORB",
            }
        )
        if r["DECAY_DATE"]:
            continue
        a = (apo + peri) / 2 + R_E
        ecc = (apo - peri) / (apo + peri + 2 * R_E)
        mm = 86400 / (2 * math.pi * math.sqrt(a**3 / MU))
        groups = set(r["GROUPS"])
        if r["OBJECT_TYPE"] == "PAY" and r["OPS_STATUS_CODE"] in {"+", "P", "B", "S", "X"}:
            groups.add("active")
        if (NOW - r["LAUNCH_DATE"]).days <= 30:
            groups.add("last-30-days")
        if peri < 250:
            groups.add("decaying")
        if not groups:
            continue
        age = float(rng.uniform(0.1, 1.5 if r["OBJECT_TYPE"] == "PAY" else 4.0))
        epoch = NOW - timedelta(days=age)
        gp_rows.append(
            (
                {
                    "OBJECT_NAME": r["OBJECT_NAME"],
                    "OBJECT_ID": r["OBJECT_ID"],
                    "EPOCH": epoch.strftime("%Y-%m-%dT%H:%M:%S.%f"),
                    "MEAN_MOTION": f"{mm:.8f}",
                    "ECCENTRICITY": f"{ecc:.7f}",
                    "INCLINATION": f"{r['INCLINATION']:.4f}",
                    "RA_OF_ASC_NODE": f"{rng.uniform(0, 360):.4f}",
                    "ARG_OF_PERICENTER": f"{rng.uniform(0, 360):.4f}",
                    "MEAN_ANOMALY": f"{rng.uniform(0, 360):.4f}",
                    "EPHEMERIS_TYPE": 0,
                    "CLASSIFICATION_TYPE": "U",
                    "NORAD_CAT_ID": r["NORAD_CAT_ID"],
                    "ELEMENT_SET_NO": 999,
                    "REV_AT_EPOCH": int(rng.integers(1, 90000)),
                    "BSTAR": f"{rng.uniform(1e-5, 5e-4) if peri < 1000 else 0:.8f}",
                    "MEAN_MOTION_DOT": "0.00001",
                    "MEAN_MOTION_DDOT": "0",
                },
                groups,
            )
        )
    pd.DataFrame(sat_rows, columns=SATCAT_COLS).to_csv(out / "satcat.csv", index=False)
    keys = [
        "active",
        "visual",
        "stations",
        "last-30-days",
        "fengyun-1c-debris",
        "iridium-33-debris",
        "cosmos-2251-debris",
        "gpz-plus",
        "decaying",
    ]
    for key in keys:
        rows = [row for row, groups in gp_rows if key in groups]
        pd.DataFrame(rows, columns=GP_COLS).to_csv(out / "gp" / f"{key}.csv", index=False)
    print(f"wrote {len(sat_rows)} SATCAT rows and {len(gp_rows)} GP objects to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synthetic")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()
    write(build(args.seed, args.scale), Path(args.out))
