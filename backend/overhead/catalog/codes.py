"""Lookup tables for CelesTrak SATCAT codes.

Owner and launch-site codes come from CelesTrak's published tables
(celestrak.org/satcat/sources.php and /launchsites.php). SATCAT has no
"operator" column, so operators are derived from well-known naming patterns
and commercial owner codes; anything unmatched is labelled by country.
"""

from __future__ import annotations

import re

# fmt: off
OWNER_NAMES: dict[str, str] = {
    "AB": "Arabsat", "ABS": "Asia Broadcast Satellite", "AC": "AsiaSat", "ALG": "Algeria",
    "ANG": "Angola", "ARGN": "Argentina", "ARM": "Armenia", "ASRA": "Austria", "AUS": "Australia",
    "AZER": "Azerbaijan", "BEL": "Belgium", "BELA": "Belarus", "BERM": "Bermuda",
    "BGD": "Bangladesh", "BHR": "Bahrain", "BHUT": "Bhutan", "BOL": "Bolivia", "BRAZ": "Brazil",
    "BUL": "Bulgaria", "BWA": "Botswana", "CA": "Canada", "CHBZ": "China/Brazil",
    "CHTU": "China/Türkiye", "CHLE": "Chile", "CIS": "Russia / USSR", "COL": "Colombia",
    "CRI": "Costa Rica", "CZCH": "Czechia", "DEN": "Denmark", "DJI": "Djibouti", "ECU": "Ecuador",
    "EGYP": "Egypt", "ESA": "European Space Agency", "ESRO": "ESRO (Europe)", "EST": "Estonia",
    "ETH": "Ethiopia", "EUME": "EUMETSAT", "EUTE": "Eutelsat", "FGER": "France/Germany",
    "FIN": "Finland", "FR": "France", "FRIT": "France/Italy", "GER": "Germany", "GHA": "Ghana",
    "GLOB": "Globalstar", "GREC": "Greece", "GRSA": "Greece/Saudi Arabia", "GUAT": "Guatemala",
    "HRV": "Croatia", "HUN": "Hungary", "IM": "Inmarsat", "IND": "India", "INDO": "Indonesia",
    "IRAN": "Iran", "IRAQ": "Iraq", "IRID": "Iridium", "IRL": "Ireland", "ISRA": "Israel",
    "ISRO": "India (ISRO)", "ISS": "International Space Station", "IT": "Italy", "ITSO": "Intelsat",
    "JPN": "Japan", "KAZ": "Kazakhstan", "KEN": "Kenya", "LAOS": "Laos", "LKA": "Sri Lanka",
    "LTU": "Lithuania", "LUXE": "Luxembourg", "MA": "Morocco", "MALA": "Malaysia", "MCO": "Monaco",
    "MDA": "Moldova", "MEX": "Mexico", "MMR": "Myanmar", "MNE": "Montenegro", "MNG": "Mongolia",
    "MUS": "Mauritius", "NATO": "NATO", "NETH": "Netherlands", "NICO": "New ICO", "NIG": "Nigeria",
    "NKOR": "North Korea", "NOR": "Norway", "NPL": "Nepal", "NZ": "New Zealand", "O3B": "O3b (SES)",
    "ORB": "ORBCOMM", "PAKI": "Pakistan", "PERU": "Peru", "POL": "Poland", "POR": "Portugal",
    "PRC": "China", "PRY": "Paraguay", "PRES": "China/ESA", "QAT": "Qatar", "RASC": "RascomStar-QAF",
    "ROC": "Taiwan", "ROM": "Romania", "RP": "Philippines", "RWA": "Rwanda", "SAFR": "South Africa",
    "SAUD": "Saudi Arabia", "SDN": "Sudan", "SEAL": "Sea Launch", "SEN": "Senegal", "SES": "SES",
    "SGJP": "Singapore/Japan", "SING": "Singapore", "SKOR": "South Korea", "SLB": "Solomon Islands",
    "SPN": "Spain", "STCT": "Singapore/Taiwan", "SVN": "Slovenia", "SWED": "Sweden",
    "SWTZ": "Switzerland", "TBD": "To be determined", "THAI": "Thailand",
    "TMMC": "Turkmenistan/Monaco", "TUN": "Tunisia", "TURK": "Türkiye", "UAE": "UAE",
    "UK": "United Kingdom", "UKR": "Ukraine", "UNK": "Unknown", "URY": "Uruguay",
    "US": "United States", "USBZ": "United States/Brazil", "VAT": "Vatican City", "VENZ": "Venezuela",
    "VTNM": "Vietnam", "ZWE": "Zimbabwe",
}

# Coarser grouping used for charts: a handful of big players + "Other".
OWNER_GROUP: dict[str, str] = {
    "US": "USA", "CIS": "Russia", "PRC": "China", "IND": "India", "ISRO": "India", "JPN": "Japan",
    "UK": "UK", "FR": "Europe", "GER": "Europe", "IT": "Europe", "ESA": "Europe", "ESRO": "Europe",
    "EUME": "Europe", "EUTE": "Europe", "SPN": "Europe", "FGER": "Europe", "FRIT": "Europe",
    "LUXE": "Europe", "SES": "Europe", "NETH": "Europe", "BEL": "Europe", "SWED": "Europe",
    "DEN": "Europe", "FIN": "Europe", "NOR": "Europe", "POL": "Europe", "ASRA": "Europe",
    "SWTZ": "Europe", "CZCH": "Europe", "POR": "Europe", "GREC": "Europe", "IRL": "Europe",
    "O3B": "Europe", "GLOB": "USA", "IRID": "USA", "ORB": "USA", "ITSO": "Intl. orgs",
    "IM": "Intl. orgs", "ISS": "Intl. orgs", "AB": "Intl. orgs", "NATO": "Intl. orgs",
}

# Launch site code -> launching country/region (used for "launches by country").
LAUNCH_SITE_COUNTRY: dict[str, str] = {
    "AFETR": "USA", "AFWTR": "USA", "ERAS": "USA", "WRAS": "USA", "KODAK": "USA", "WLPIS": "USA",
    "STARB": "USA", "KWAJ": "USA", "CAS": "USA",
    "TYMSC": "Russia", "PLMSC": "Russia", "KYMSC": "Russia", "VOSTO": "Russia", "DLS": "Russia",
    "SVOBO": "Russia", "SUBL": "Russia", "SEAL": "Other",
    "JSC": "China", "TAISC": "China", "XICLF": "China", "WSC": "China", "SCSLA": "China",
    "YSLA": "China",
    "SRILR": "India",
    "TANSC": "Japan", "KSCUT": "Japan", "SPKII": "Japan",
    "FRGUI": "Europe", "HGSTR": "Europe", "SNMLP": "Europe", "ANDSP": "Europe",
    "NSC": "South Korea", "JJSLA": "South Korea",
    "RLLB": "New Zealand",
    "SEMLS": "Iran", "SMTS": "Iran",
    "YAVNE": "Israel",
    "YUN": "North Korea",
    "WOMRA": "Australia", "BOS": "Australia",
    "ALCLC": "Brazil",
}

# fmt: on

# (regex on OBJECT_NAME, operator) - first match wins.
_OPERATOR_PATTERNS: list[tuple[str, str]] = [
    (r"^STARLINK", "SpaceX (Starlink)"),
    (r"^STARSHIELD", "SpaceX (Starshield)"),
    (r"^ONEWEB", "Eutelsat OneWeb"),
    (r"^KUIPER", "Amazon (Kuiper)"),
    (r"^QIANFAN|^THOUSAND SAILS", "Qianfan (SSST)"),
    (r"^HULIANWANG|^SATNET", "China SatNet (Guowang)"),
    (r"^IRIDIUM", "Iridium"),
    (r"^GLOBALSTAR", "Globalstar"),
    (r"^ORBCOMM", "ORBCOMM"),
    (r"^(FLOCK|SKYSAT|PELICAN|DOVE)", "Planet"),
    (r"^LEMUR", "Spire"),
    (r"^(NAVSTAR|GPS )", "US Space Force (GPS)"),
    (r"^COSMOS \d+ \(GLONASS|^GLONASS", "Roscosmos (GLONASS)"),
    (r"^GSAT0\d|^GALILEO", "EU (Galileo)"),
    (r"^BEIDOU", "China (BeiDou)"),
    (r"^(IRNSS|NVS)", "ISRO (NavIC)"),
    (r"^INTELSAT|^IS-", "Intelsat"),
    (r"^SES|^ASTRA|^O3B", "SES"),
    (r"^EUTELSAT|^HOTBIRD", "Eutelsat"),
    (r"^TELESAT|^ANIK|^NIMIQ", "Telesat"),
    (r"^INMARSAT", "Inmarsat"),
    (r"^(NOAA|GOES)", "NOAA"),
    (r"^(METEOSAT|METOP|MTG)", "EUMETSAT"),
    (r"^(ISS|ZARYA)", "ISS partners"),
    (r"^(CSS|TIANHE|WENTIAN|MENGTIAN|TIANZHOU|SHENZHOU)", "China (CMSA)"),
    (r"^(SENTINEL)", "ESA / EU (Copernicus)"),
    (r"^(LANDSAT)", "USGS / NASA"),
    (r"^(CARTOSAT|RESOURCESAT|OCEANSAT|RISAT|EOS-|INSAT|GSAT)", "ISRO"),
    (r"^(YAOGAN|JILIN)", "China (Yaogan/Jilin)"),
    (r"^(SPACEBEE)", "Swarm (SpaceX)"),
    (r"^(ICEYE)", "ICEYE"),
    (r"^(CAPELLA)", "Capella Space"),
    (r"^(UMBRA)", "Umbra"),
    (r"^(SATELLOGIC|NUSAT)", "Satellogic"),
]
_COMPILED = [(re.compile(p), op) for p, op in _OPERATOR_PATTERNS]

_OWNER_AS_OPERATOR = {
    "GLOB": "Globalstar",
    "IRID": "Iridium",
    "ORB": "ORBCOMM",
    "ITSO": "Intelsat",
    "SES": "SES",
    "O3B": "SES",
    "EUTE": "Eutelsat",
    "IM": "Inmarsat",
    "EUME": "EUMETSAT",
    "ESA": "ESA",
    "ISRO": "ISRO",
    "AB": "Arabsat",
    "AC": "AsiaSat",
    "ABS": "Asia Broadcast Satellite",
}


def owner_name(code: str | None) -> str:
    if not code:
        return "Unknown"
    return OWNER_NAMES.get(code, code)


def owner_group(code: str | None) -> str:
    if not code:
        return "Other"
    return OWNER_GROUP.get(code, "Other")


def launch_country(site: str | None) -> str:
    if not site:
        return "Other"
    return LAUNCH_SITE_COUNTRY.get(site, "Other")


def operator_for(name: str | None, owner: str | None, object_type: str | None) -> str:
    """Best-effort operator label for an object.

    Rocket bodies and debris are labelled by type, since "operator" only
    makes sense for satellites.
    """
    if object_type == "R/B":
        return "Rocket body"
    if object_type == "DEB":
        return "Debris"
    upper = (name or "").upper()
    for pattern, op in _COMPILED:
        if pattern.search(upper):
            return op
    if owner in _OWNER_AS_OPERATOR:
        return _OWNER_AS_OPERATOR[owner]
    return f"Other ({owner_name(owner)})"
