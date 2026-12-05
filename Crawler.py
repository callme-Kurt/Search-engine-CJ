import re
import time
import random
import logging
import requests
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

logging.basicConfig(level=logging.INFO)

# Here, the structure of index entires is defined. You can add more fields with metadata, computed values etc.,
# and use them for searching and ranking. 
# The "stored" attribute is used for all parts that we want to be able to fully retrieve from the index
schema = Schema(model=TEXT(stored=True), price=NUMERIC(stored=True), title=TEXT(stored=True), page=STORED, image=STORED)

# Create an index in the directory indexdr (the directory must already exist!)
ix = create_in("indexdir", schema)
writer = ix.writer()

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

# where to start crawling
root = "https://www.kleinanzeigen.de"

pc_parts = "/k0c225"
pcs = "/k0c228"

models = ["rtx", "rx", "arc"]
model_patterns = [
    r"\b(RTX|GTX)\s*(\d{3,4})\s*(TI)?\s*(SUPER)?\s*(\d+\s*GB)?\b",
    r"\b(RX)\s*(\d{3,4})\s*(XTX|XT)?\s*(GRE)?\s*(\d+\s*GB)?\b",
    r"\b(ARC)\s*([A-Z])?\s*(\d{3,4})\s*(\d+\s*GB)?\b"
]
categories = [pc_parts, pcs]
pages = 10

# regex patterns that will cause articles to be excluded from the index
blacklist_patterns = [
    r"suche?",
    r"tausche?",
    r"gesucht"
]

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
                    model_match = re.search(r"(?:RTX|RX)\s*\d{3,}(?:\s*Ti|\s*XTX?)?(?:\s*Super)?(?:\s?\d+\s?GB)?", title_text, re.IGNORECASE)
                    model = model_match.group().lower().replace(" ", "") if model_match else None
                    link = clean_url(root, title_html.get("href"))
                else:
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

                # exclude from index if title matches any blacklisted pattern
                if any(re.search(pattern, title_text, re.IGNORECASE) for pattern in blacklist_patterns):
                    logging.info(f"Rejecting \"{title_text}\", matched with blacklist")
                    continue

                # don't save undefined models
                if model:
                    logging.info(f"Found Model \[{model}\] for \[{price}€\]: {title_text} at {link} looking like {image}")
                    writer.add_document(model=model, price=price, title=title_text, page=link, image=image)

            # wait between crawls
            time.sleep(delay + random.uniform(0, 2))
        
        # commit to index at the end of every category
        if writer is not None:
            writer.commit()
            writer = None

print("Finnished Crawling")
