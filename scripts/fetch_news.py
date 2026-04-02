"""
fetch_news.py — Telegram channel scraper + location extractor + geocoder
Reads credentials from environment variables:
  TELEGRAM_API_ID   — integer API ID from my.telegram.org
  TELEGRAM_API_HASH — API hash from my.telegram.org
  TELEGRAM_SESSION  — serialised StringSession (created by setup_session.py)
"""

import os
import json
import asyncio
import re
from datetime import datetime, timedelta, timezone
from math import radians, sin, cos, sqrt, atan2

from telethon import TelegramClient
from telethon.sessions import StringSession
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter

# ── Telegram credentials ──────────────────────────────────────────────────────
API_ID   = int(os.environ['TELEGRAM_API_ID'])
API_HASH = os.environ['TELEGRAM_API_HASH']
SESSION  = os.environ['TELEGRAM_SESSION']

# ── Channels to monitor ───────────────────────────────────────────────────────
CHANNELS = [
    '@N12chat',
    '@manniefabian',
    '@asafroz',
    '@yediotnews25',
    '@SharghDaily',
    '@amitsegal',
    '@presstv',
    '@mamlekate',
    '@kianmeli1',
    '@Faytuks_Network',
    '@rodast_omiddana',
    '@naya_foriraq',
    '@tzevaadom_en',
    '@VahidOnline',
    '@idf_telegram',
]

# ── Curated location dictionary (lat, lon) ────────────────────────────────────
# Covers the Middle East, North Africa, and common global hotspots.
# spaCy NER + Nominatim fills in anything else (including street addresses).
KNOWN_LOCATIONS: dict[str, tuple[float, float]] = {
    # ── Israel / Palestine ──
    'Gaza':               (31.5017, 34.4674),
    'Gaza City':          (31.5017, 34.4674),
    'Gaza Strip':         (31.4117, 34.3825),
    'Northern Gaza':      (31.5500, 34.4900),
    'Southern Gaza':      (31.2900, 34.2400),
    'Rafah':              (31.2826, 34.2432),
    'Khan Younis':        (31.3461, 34.3063),
    'Deir al-Balah':      (31.4176, 34.3500),
    'Beit Lahiya':        (31.5514, 34.4910),
    'Beit Hanoun':        (31.5291, 34.5279),
    'Jabaliya':           (31.5330, 34.4830),
    'Nuseirat':           (31.4415, 34.3767),
    'Maghazi':            (31.4165, 34.3702),
    'Tel Aviv':           (32.0853, 34.7818),
    'Jerusalem':          (31.7683, 35.2137),
    'East Jerusalem':     (31.7825, 35.2351),
    'West Jerusalem':     (31.7783, 35.2053),
    'Haifa':              (32.7940, 34.9896),
    'Beer Sheva':         (31.2518, 34.7913),
    'Ashkelon':           (31.6688, 34.5743),
    'Ashdod':             (31.8044, 34.6553),
    'Netanya':            (32.3328, 34.8600),
    'Eilat':              (29.5577, 34.9519),
    'Nahariya':           (33.0077, 35.0972),
    'Acre':               (32.9286, 35.0819),
    'Tiberias':           (32.7940, 35.5320),
    'Nablus':             (32.2211, 35.2544),
    'Ramallah':           (31.8996, 35.2042),
    'Hebron':             (31.5326, 35.0998),
    'Jenin':              (32.4592, 35.2960),
    'Tulkarm':            (32.3107, 35.0289),
    'Bethlehem':          (31.7054, 35.2024),
    'Jericho':            (31.8561, 35.4434),
    'Qalqilya':           (32.1885, 34.9703),
    'Golan Heights':      (33.0500, 35.7900),
    'Golan':              (33.0500, 35.7900),
    'West Bank':          (31.9474, 35.2809),
    # ── Lebanon ──
    'Beirut':             (33.8938, 35.5018),
    'South Lebanon':      (33.2721, 35.2033),
    'Southern Lebanon':   (33.2721, 35.2033),
    'Tyre':               (33.2700, 35.2028),
    'Sidon':              (33.5606, 35.3714),
    'Tripoli':            (34.4369, 35.8497),
    'Nabatieh':           (33.3789, 35.4836),
    'Baalbek':            (34.0037, 36.2176),
    'Bint Jbeil':         (33.1200, 35.4291),
    'Khiam':              (33.3016, 35.6001),
    'Marjayoun':          (33.3652, 35.5929),
    'Aita al-Shaab':      (33.1156, 35.3683),
    'Kafr Kila':          (33.1440, 35.4688),
    # ── Syria ──
    'Damascus':           (33.5102, 36.2913),
    'Aleppo':             (36.2021, 37.1343),
    'Homs':               (34.7324, 36.7137),
    'Hama':               (35.1318, 36.7560),
    'Latakia':            (35.5236, 35.7912),
    'Deir ez-Zor':        (35.3360, 40.1408),
    'Raqqa':              (35.9521, 39.0095),
    'Idlib':              (35.9344, 36.6292),
    'Daraa':              (32.6189, 36.1021),
    'Suwayda':            (32.7094, 36.5678),
    'Qamishli':           (37.0522, 41.2306),
    'Manbij':             (36.5115, 37.9486),
    'Afrin':              (36.5135, 36.8696),
    # ── Iraq ──
    'Baghdad':            (33.3406, 44.4009),
    'Mosul':              (36.3408, 43.1382),
    'Basra':              (30.5085, 47.7804),
    'Erbil':              (36.1912, 44.0092),
    'Sulaymaniyah':       (35.5572, 45.4339),
    'Kirkuk':             (35.4681, 44.3922),
    'Fallujah':           (33.3499, 43.7837),
    'Tikrit':             (34.5973, 43.6798),
    'Najaf':              (31.9996, 44.3358),
    'Karbala':            (32.6163, 44.0268),
    'Samarra':            (34.2000, 43.8736),
    'Ramadi':             (33.4422, 43.2996),
    'Sinjar':             (36.3194, 41.8689),
    # ── Iran ──
    'Tehran':             (35.6892, 51.3890),
    'Isfahan':            (32.6593, 51.6669),
    'Mashhad':            (36.2996, 59.5993),
    'Tabriz':             (38.0800, 46.2919),
    'Ahvaz':              (31.3183, 48.6706),
    'Shiraz':             (29.6160, 52.5432),
    'Qom':                (34.6416, 50.8746),
    'Karaj':              (35.8325, 50.9910),
    'Bandar Abbas':       (27.1832, 56.2666),
    'Yazd':               (31.8974, 54.3569),
    'Natanz':             (33.5130, 51.9210),
    'Fordow':             (34.8891, 50.5694),
    'Parchin':            (35.4967, 51.7746),
    # ── Yemen ──
    "Sana'a":             (15.3547, 44.2066),
    'Sanaa':              (15.3547, 44.2066),
    'Aden':               (12.7794, 45.0367),
    'Hodeidah':           (14.7978, 42.9543),
    'Hudaydah':           (14.7978, 42.9543),
    'Marib':              (15.4687, 45.3253),
    'Taiz':               (13.5765, 44.0177),
    'Mukalla':            (14.5438, 49.1249),
    # ── Jordan ──
    'Amman':              (31.9539, 35.9106),
    'Aqaba':              (29.5320, 35.0063),
    'Zarqa':              (32.0728, 36.0877),
    'Irbid':              (32.5560, 35.8500),
    # ── Egypt ──
    'Cairo':              (30.0444, 31.2357),
    'Alexandria':         (31.2001, 29.9187),
    'Rafah crossing':     (31.2833, 34.2617),
    'Sinai':              (29.5000, 34.0000),
    'El Arish':           (31.1254, 33.7983),
    'Suez':               (30.0000, 32.5498),
    'Port Said':          (31.2653, 32.3019),
    # ── Saudi Arabia ──
    'Riyadh':             (24.6877, 46.7219),
    'Jeddah':             (21.4858, 39.1925),
    'Mecca':              (21.3891, 39.8579),
    'Medina':             (24.4672, 39.6151),
    'Dhahran':            (26.2794, 50.1117),
    'Abha':               (18.2164, 42.5053),
    'Jizan':              (16.8892, 42.5611),
    'Najran':             (17.5656, 44.2289),
    # ── UAE / Gulf ──
    'Dubai':              (25.2048, 55.2708),
    'Abu Dhabi':          (24.4539, 54.3773),
    'Doha':               (25.2854, 51.5310),
    'Kuwait City':        (29.3759, 47.9774),
    'Manama':             (26.2285, 50.5860),
    # ── Turkey ──
    'Ankara':             (39.9334, 32.8597),
    'Istanbul':           (41.0082, 28.9784),
    # ── Cyprus ──
    'Nicosia':            (35.1856, 33.3823),
    # ── Russia / Ukraine ──
    'Moscow':             (55.7558, 37.6173),
    'Kyiv':               (50.4501, 30.5234),
    'Kharkiv':            (49.9935, 36.2304),
    'Zaporizhzhia':       (47.8388, 35.1396),
    'Kherson':            (46.6354, 32.6169),
    'Donetsk':            (48.0159, 37.8028),
    'Mariupol':           (47.0965, 37.5453),
    'Bakhmut':            (48.5947, 37.9993),
    # ── Strategic waterways ──
    'Strait of Hormuz':   (26.5674, 56.3714),
    'Bab el-Mandeb':      (12.6671, 43.4728),
    'Suez Canal':         (30.7333, 32.3333),
    'Red Sea':            (20.0000, 38.0000),
    'Persian Gulf':       (26.5000, 51.0000),
}

# ── Paths ─────────────────────────────────────────────────────────────────────
EVENTS_FILE        = 'data/events.json'
GEOCODE_CACHE_FILE = 'data/geocode_cache.json'

# ── Haversine ─────────────────────────────────────────────────────────────────
def haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))

# ── Location extraction ───────────────────────────────────────────────────────
def extract_locations_dict(text: str) -> list[dict]:
    """Fast dictionary lookup for known place names."""
    found = []
    seen  = set()
    tl    = text.lower()
    # Sort by length descending so "Khan Younis" matches before "Younis"
    for name, (lat, lon) in sorted(KNOWN_LOCATIONS.items(), key=lambda x: -len(x[0])):
        if name.lower() in tl and name not in seen:
            found.append({'name': name, 'lat': lat, 'lon': lon, 'method': 'dict'})
            seen.add(name)
    return found

def extract_locations_spacy(text: str, nlp, geocode_fn, geocode_cache: dict) -> list[dict]:
    """Use spaCy NER to find locations not in the dictionary."""
    found = []
    try:
        doc = nlp(text[:1500])
    except Exception:
        return found
    for ent in doc.ents:
        if ent.label_ not in ('GPE', 'LOC', 'FAC'):
            continue
        name = ent.text.strip()
        # Skip short tokens and tokens that look like numbers
        if len(name) < 3 or re.match(r'^\d', name):
            continue
        result = geocode_cached(name, geocode_fn, geocode_cache)
        if result:
            found.append({'name': name, **result, 'method': 'spacy'})
    return found

def geocode_cached(name: str, geocode_fn, cache: dict) -> dict | None:
    if name in cache:
        return cache[name]
    try:
        r = geocode_fn(name)
        if r:
            val = {'lat': r.latitude, 'lon': r.longitude}
            cache[name] = val
            return val
    except Exception as e:
        print(f'  Geocode error for "{name}": {e}')
    cache[name] = None
    return None

# ── Data I/O ──────────────────────────────────────────────────────────────────
def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default

def save_json(path: str, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ── Clustering ────────────────────────────────────────────────────────────────
def cluster_and_merge(events: list[dict]) -> list[dict]:
    """
    Group events from different channels that describe the same incident
    (same location ± 2 km, within 2 hours).  Merged clusters get:
      - sources   = number of distinct channels
      - channels  = list of distinct channels
      - texts     = list of {channel, text, date} for popup
    """
    assigned = [False] * len(events)
    merged   = []

    for i, ev in enumerate(events):
        if assigned[i]:
            continue
        cluster_idx = [i]
        assigned[i] = True
        t_i = datetime.fromisoformat(ev['date'].replace('Z', '+00:00'))

        for j, other in enumerate(events):
            if assigned[j]:
                continue
            t_j = datetime.fromisoformat(other['date'].replace('Z', '+00:00'))
            if abs((t_i - t_j).total_seconds()) > 7200:       # 2-hour window
                continue
            if haversine_km(ev['lat'], ev['lon'], other['lat'], other['lon']) > 2.0:
                continue
            cluster_idx.append(j)
            assigned[j] = True

        cluster_events = [events[k] for k in cluster_idx]
        channels = list({e['channel'] for e in cluster_events})

        # Representative event = earliest in cluster
        rep = min(cluster_events, key=lambda e: e['date'])

        texts = [{'channel': e['channel'], 'text': e['text'], 'date': e['date']}
                 for e in sorted(cluster_events, key=lambda e: e['date'])]

        merged.append({
            'id':       rep['id'],
            'lat':      sum(e['lat'] for e in cluster_events) / len(cluster_events),
            'lon':      sum(e['lon'] for e in cluster_events) / len(cluster_events),
            'location': rep['location'],
            'date':     rep['date'],
            'channel':  channels[0],
            'channels': channels,
            'sources':  len(channels),
            'text':     rep['text'],
            'texts':    texts,
        })

    return merged

# ── Telegram fetch ────────────────────────────────────────────────────────────
async def fetch_channel(client, channel: str, since: datetime) -> list[dict]:
    raw = []
    try:
        entity = await client.get_entity(channel)
        async for msg in client.iter_messages(entity, limit=100):
            if not msg.text:
                continue
            if msg.date.replace(tzinfo=timezone.utc) < since:
                break
            raw.append({
                'id':      msg.id,
                'text':    msg.text,
                'date':    msg.date.replace(tzinfo=timezone.utc).isoformat(),
                'channel': channel,
            })
    except Exception as e:
        print(f'  Channel {channel}: {e}')
    return raw

# ── Main ──────────────────────────────────────────────────────────────────────
async def main():
    # Load persisted state
    existing_data  = load_json(EVENTS_FILE, {'events': [], 'last_updated': None})
    geocode_cache  = load_json(GEOCODE_CACHE_FILE, {})

    existing_ids = {e['id'] for e in existing_data['events']}

    # Fetch window: look back 2 hours further than last run to catch late posts
    if existing_data['last_updated']:
        since = datetime.fromisoformat(existing_data['last_updated']).replace(tzinfo=timezone.utc) \
                - timedelta(hours=2)
    else:
        since = datetime.now(timezone.utc) - timedelta(hours=24)

    # Geocoder setup (Nominatim, 1 req/s)
    nominatim = Nominatim(user_agent='global-news-map-v1')
    geocode   = RateLimiter(nominatim.geocode, min_delay_seconds=1.1)

    # Optional spaCy
    nlp = None
    try:
        import spacy
        nlp = spacy.load('en_core_web_sm')
        print('spaCy loaded.')
    except Exception:
        print('spaCy not available, using dictionary + Nominatim only.')

    # Connect to Telegram
    client = TelegramClient(StringSession(SESSION), API_ID, API_HASH)
    await client.start()
    print('Telegram connected.')

    raw_events: list[dict] = []

    for channel in CHANNELS:
        print(f'Fetching {channel} …')
        messages = await fetch_channel(client, channel, since)
        for msg in messages:
            event_base_id = f"{channel}_{msg['id']}"

            # Extract locations
            locs = extract_locations_dict(msg['text'])
            if nlp:
                spacy_locs = extract_locations_spacy(msg['text'], nlp, geocode, geocode_cache)
                # Add only genuinely new locations (not already found by dict)
                existing_names = {l['name'].lower() for l in locs}
                for sl in spacy_locs:
                    if sl['name'].lower() not in existing_names:
                        locs.append(sl)
                        existing_names.add(sl['name'].lower())

            # If no location from dict/spaCy, try geocoding the whole message as a last resort
            # (works well for messages like "Explosion on Dizengoff St, Tel Aviv")
            if not locs:
                # Extract first plausible street/address pattern
                street_match = re.search(
                    r'\b(\d+\s+[\w\s]{3,40}(?:Street|St|Avenue|Ave|Road|Rd|Blvd|Square|Sq)[\w\s,]*)',
                    msg['text'], re.IGNORECASE)
                if street_match:
                    addr = street_match.group(1).strip()
                    coords = geocode_cached(addr, geocode, geocode_cache)
                    if coords:
                        locs.append({'name': addr, **coords, 'method': 'street'})

            for loc in locs:
                eid = f"{event_base_id}_{loc['name'].replace(' ','_')}"
                if eid in existing_ids:
                    continue
                raw_events.append({
                    'id':       eid,
                    'channel':  channel,
                    'text':     msg['text'][:600],
                    'date':     msg['date'],
                    'location': loc['name'],
                    'lat':      loc['lat'],
                    'lon':      loc['lon'],
                })

    await client.disconnect()

    if raw_events:
        print(f'Found {len(raw_events)} new raw events.')
    else:
        print('No new events.')

    # Combine new raw events with recent existing events, then re-cluster
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    # Flatten existing events back to raw (one entry per channel per location)
    existing_raw: list[dict] = []
    for ev in existing_data['events']:
        for t in ev.get('texts', [{'channel': ev['channel'], 'text': ev['text'], 'date': ev['date']}]):
            if datetime.fromisoformat(t['date'].replace('Z', '+00:00')) > cutoff:
                existing_raw.append({
                    'id':       ev['id'] + '_' + t['channel'].replace('@', ''),
                    'channel':  t['channel'],
                    'text':     t['text'],
                    'date':     t['date'],
                    'location': ev['location'],
                    'lat':      ev['lat'],
                    'lon':      ev['lon'],
                })

    all_raw = existing_raw + raw_events
    merged  = cluster_and_merge(all_raw)

    # Sort by recency
    merged.sort(key=lambda e: e['date'], reverse=True)

    # Save
    save_json(EVENTS_FILE, {
        'last_updated': datetime.now(timezone.utc).isoformat(),
        'events':       merged,
    })
    save_json(GEOCODE_CACHE_FILE, geocode_cache)

    print(f'Saved {len(merged)} clustered events to {EVENTS_FILE}.')

if __name__ == '__main__':
    asyncio.run(main())
