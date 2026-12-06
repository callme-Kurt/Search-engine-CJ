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

BLACKLIST_PATTERNS = [
    # exclude box only offers
    r"\b(?:nur|leere?|ohne\s+(?:karte|gpu|grafikkarte|inhalt))\s+ovp\b",
    r"\bovp\s+(?:leer|ohne\s+(?:karte|gpu|grafikkarte|inhalt))\b",
    r"\b(?:leerer?\s+)?karton\b",
    # exclude broken offers
    r"\b(?:defekt|bastler|wasserkühler|waterblock|backplate)\b",
    # exclude non offers
    r"\b(?:suche|gesucht|tausche?)\b",
]
# load benchmak numbers into df
df_bench = pd.read_csv("fps_table.csv", sep=";")
valid_cards = set(df_bench["Card"].dropna().str.strip().str.upper()) # a bit of safty, just in case

#--- index settings ---
schema = Schema(
    model=TEXT(stored=True),
    price=NUMERIC(stored=True, numtype=float),
    title=TEXT(stored=True),
    page=STORED,
    image=STORED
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
pages = 10

# --- main crawling loop ---
for make in models:
    for category in categories:
        # open writer gain if currently closed
        if writer is None:
            writer = ix.writer()
        
        for page in range(1, pages+1):
            # reconstruct url from parts
            url = root + f"/s-pc/seite:{page}/" + make + category
            logging.info(f"Looking at {url}")

            # Get the page
            r = requests.get(
                url,
                # faking a normal browser agent here for now
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.8127.108 Safari/537.36"},
                timeout=15,
            )

            # Check the status code and skip if not 200 OK
            logging.info(f"Get {r.status_code} {r.url}")
            if r.status_code != 200:
                continue

            # Parse the page and find all articles
            soup = BeautifulSoup(r.content, "html.parser")
            for article in soup.select('article'):

                #get the title of the article
                title_html = article.select_one("h3 > a")
                if title_html:
                    title_text = title_html.get_text(strip=True)
                    model = extract_model(title_text, MODEL_PATTERNS, BLACKLIST_PATTERNS, valid_cards)
                    link = clean_url(root, title_html.get("href"))
                # if there is no title the skip to next article
                else:
                    logging.info("No valid title found. Skipping")
                    continue

                # get price of article hml->text->number
                price_html = article.select_one("p.text-title3.text-secondary")
                if price_html:
                    price_text = price_html.get_text(strip=True)
                    price_match = re.match(r"\d*\.*\d+", price_text)
                    if price_match:
                        price = price_match.group().replace(".", "")
                    else:
                        price = None # probably VB only
                else:
                    price = None

                # get image of article
                image_html = article.select_one("div[data-image-container] img")
                image = image_html.get("src") if image_html else None

                writer.add_document(model=model, price=price, title=title_text, page=link, image=image)

            # wait between crawls
            time.sleep(delay + random.random())

        logging.info("Category Finished. Commiting")
        writer.commit()
        writer = None

print("Finnished Crawling")
