import re
import time
import random
import logging
import requests
import pandas as pd
from bs4 import BeautifulSoup
import urllib.robotparser
from urllib.parse import urljoin, urlsplit, urlunsplit
from whoosh.index import create_in
from whoosh.fields import *

def clean_url(root, link):
    "Returns a cleaned absolute URL without fragments or query"
    absolute = urljoin(root, link)
    parts = urlsplit(absolute)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

# docstring has been ai generated
def extract_model(text: str, model_patterns: list[str], blacklist_patterns: list[str], valid_cards: set[str]) -> str | None:
    """
    Extracts and normalizes a single valid GPU model name from text.
    Returns None if no valid model is found, multiple distinct models appear,
    an unrecognized variant is detected, or a blacklist pattern matches.
    Args:
        text: Target listing title or description to search.
        model_patterns: Regex patterns with >=2 capture groups for GPU models.
        blacklist_patterns: Regex patterns that disqualify the text.
        valid_cards: Uppercase set of allowed normalized GPU model names.
    Returns:
        Normalized uppercase GPU model string, or None.
    """
    # exclude blacklist
    for b_pattern in blacklist_patterns:
        if re.search(b_pattern, text, re.IGNORECASE):
            logging.info(f"Blacklisted Match. Article discarded")
            logging.debug(f"Blacklisted Match in {text}")
            return None

    # set of found patterns
    found_models = set()
    # try to find all possile model patterns
    for m_pattern in model_patterns:
        # each match is a set of groups (eg. RTX, 4060, TI, 16GB)
        for groups in re.findall(m_pattern, text, re.IGNORECASE):
            # join all as uppercase with spaces
            formatted = " ".join(p.upper() for p in groups if p)
            # remove the space from VRAM GB
            formatted = re.sub(r"\b(\d+)\s*GB\b", r"\1GB", formatted)

            # ceack if it is in the list of valid cards
            if formatted in valid_cards:
                found_models.add(formatted)
                logging.debug(f"{formatted} match in {text}")
            # check if a base version is in the list
            else:
                base_model = re.sub(r"\s+\d+GB$", "", formatted)
                if base_model in valid_cards:
                    found_models.add(base_model)
                    logging.debug(f"{base_model} reduced match in {text}")
                else:
                    continue

    # return Model only if it's the only one found
    if len(found_models) == 1:
        model = found_models.pop()  
        logging.info(f"Found {model}")
        return model
    elif len(found_models) > 1:
        logging.info(f"To many matches. Article discarded")
        return None
    else:
        logging.info(f"No Matches. Article discarded")
        return None


logging.basicConfig(level=logging.INFO)

#--- Robots.txt init ---
# get robots.txt
user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.8154.58 Safari/537.36"
robot_url = "https://www.kleinanzeigen.de/robots.txt"
robots = requests.get(robot_url, headers={"User-Agent": user_agent}, timeout=15,)

# parsing robot.txt
rp = urllib.robotparser.RobotFileParser()
if robots.status_code == 200:
    rp.parse(robots.text.splitlines())
    logging.debug(f"robots.txt entries: {rp.entries}") 
elif robots.status_code == 404:
    rp.allow_all = True
    logging.warning(f"robots.txt not found - Allowing all")
else:
    rp.disallow_all = True
    logging.warning(f"No robots.txt - Disallowing all")

# figure out worst crawl delay
crawl_delay = rp.crawl_delay(user_agent) or 0
request_rate = rp.request_rate(user_agent) or (1, 0) # (requests, seconds)
delay = max(1, crawl_delay, request_rate[1]/request_rate[0])

#--- seting up model finding ---
MODEL_PATTERNS = [
    r"\b(RTX)\s*(\d{4})\s*(TI)?\s*(SUPER)?\s*(\d+\s*GB)?\b",
    r"\b(RX)\s*(\d{3,4})\s*(XTX|XT)?\s*(GRE)?\s*(\d+\s*GB)?\b",
    r"\b(ARC)\s*([AB]\d{3,4})\s*(\d+\s*GB)?\b",
]

# yes, this was ai generated. 
BLACKLIST_PATTERNS = [
    # only box
    r"\b(?:nur|leere?|leerem|leeren)\s+(?:die\s+)?(?:ovp|originalverpackung|verpackung|karton)\b",
    r"\b(?:ovp|originalverpackung|verpackung|karton)\s+(?:leer|ohne\s+(?:karte|gpu|grafikkarte|inhalt))\b",
    r"\b(?:leerer?\s+)?(?:original)?karton\b",
    r"\b(?:verkaufe|biete)\s+nur\s+(?:die\s+)?ovp\b",
    r"\bohne\s+(?:grafikkarte|gpu|karte)\b",
    # coling solutions
    r"\b(?:waterblock|water\s*block|eisblock)\b",
    r"\b(?:wasserkühler|gpu[- ]?kühler|grafikkarten[- ]?kühler)\b",
    r"\b(?:kühlkörper|kühlblock|gpu[- ]?block)\b",
    r"\b(?:backplate)\b",
    r"\b(?:gpu[- ]?shroud|fan[- ]?shroud)\b",
    r"\b(?:ersatzlüfter|einzellüfter|gpu[- ]?lüfter)\b",
    r"\b(?:radiator|pumpe|pumpen)\b",
    # parts only
    r"\b(?:gpu[- ]?halter|grafikkartenhalter|gpu[- ]?stütze)\b",
    r"\b(?:riser[- ]?kabel|pci[- ]?e[- ]?riser)\b",
    r"\b(?:slotblende|io[- ]?blende)\b",
    r"\b(?:gpu[- ]?adapter|grafikkartenadapter)\b",
    r"\b(?:ersatzteil|ersatzteile|replacement\s+part)\b",
    r"\b(?:lüfterhalter|lüfterabdeckung)\b",
    # non-working
    r"\b(?:defekt|defekte|defekter|defektes|kaputt)\b",
    r"\b(?:bastler|bastlerware|bastlerobjekt)\b",
    r"\b(?:ungetestet|nicht\s+getestet)\b",
    r"\b(?:reparaturbedürftig|teildefekt|ersatzteilspender)\b",
    # trade
    r"\b(?:suche|gesucht|gesuch|suchanzeige)\b",
    r"\b(?:tausche|tausch|tauschen)\b",
]

# load benchmak numbers into df
df_bench = pd.read_csv("fps_table.csv", sep=";")
valid_cards = set(df_bench["Card"].dropna().str.strip().str.upper()) # a bit of safty, just in case

#--- index settings ---
schema = Schema(
    model=TEXT(stored=True),
    title=TEXT(stored=True),
    price=NUMERIC(stored=True, numtype=float),
    content=STORED,
    url=STORED,
    img_url=STORED
)
ix = create_in("indexdir", schema)
writer = ix.writer()

#--- Crawling Settings ---
# where to start crawling
root = "https://www.kleinanzeigen.de"

# category link snippes
pc_parts = "/k0c225"
pcs = "/k0c228"
categories = [pc_parts, pcs]

#models to search for
models = ["rtx", "rx", "arc"]

# how many pages to crawl
pages = 5

# --- main crawling loop ---
for page in range(1, pages+1):
    for category in categories:
        # open writer gain if currently closed
        if writer is None:
            writer = ix.writer()
        
        for make in models:
            # reconstruct url from parts
            url = root + f"/s-pc/seite:{page}/" + make + category
            logging.info(f"Looking at {url}")

            # Get the page
            r = requests.get(url, headers={"User-Agent":user_agent}, timeout=15)

            # Check the status code and skip if not 200 OK
            logging.info(f"Get {r.status_code} {r.url}")
            if r.status_code != 200:
                continue

            # Parse the page and find all articles
            soup = BeautifulSoup(r.content, "html.parser")
            # get content of each card
            for card in soup.select('li[data-clickable="card"]'):
                title_html = card.select_one("h3 > a")
                content_html = card.select_one("h3 + p")
                price_html = card.select_one("h3 + p + div > p")
                image_html = card.select_one("[data-image-container] img")

                #get the title of the article
                if title_html:
                    title_text = title_html.get_text(strip=True)
                    model = extract_model(title_text, MODEL_PATTERNS, BLACKLIST_PATTERNS, valid_cards)
                    link = clean_url(root, title_html.get("href"))
                # if there is no title the skip to next article
                else:
                    logging.info("No valid title found. Skipping")
                    continue

                #get content of the article
                content_text = content_html.get_text(strip=True) if content_html else None

                # get price of article hml->text->number
                price_text = price_html.get_text(strip=True) if price_html else ""
                price = m.group().replace(".", "") if (m := re.search(r"[\d.]+", price_text)) else None # walrus ftw

                # get image of article
                image = image_html.get("src") if image_html else None

                # add results to index writer
                writer.add_document(model=model, title=title_text, price=price, content=content_text, url=link, img_url=image)

            # wait between crawls
            time.sleep(delay + random.random()*2)

        logging.info("Category Finished. Commiting")
        writer.commit()
        writer = None

print("Finnished Crawling")