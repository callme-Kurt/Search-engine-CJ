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

# Here, the structure of index entires is defined. You can add more fields with metadata, computed values etc.,
# and use them for searching and ranking. 
# The "stored" attribute is used for all parts that we want to be able to fully retrieve from the index
schema = Schema(model=TEXT(stored=True), price=NUMERIC, title=TEXT, page=TEXT, image=TEXT)

# Create an index in the directory indexdr (the directory must already exist!)
ix = create_in("indexdir", schema)
writer = ix.writer()

# get robots.txt
user_agent = "WebCoursePageCrawler/0.7 (+mailto:cherweg@uni-osnabrueck.de)"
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
root = "https://www.kleinanzeigen.de/s-pc/"

pc_parts = "/k0c225"
pcs = "/k0c228"

models = ["rtx", "rx"]
categories = [pc_parts, pcs]
pages = 5

for model in models:
    for category in categories:
        for page in range(1, pages+1):
            
            url = root + f"seite:{page}/" + model + category
            print(f"\nLooking at {url}\n")

            # Get the page
            r = requests.get(
                url,
                # faking a normal browser agent here for now
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.8127.108 Safari/537.36"},
                timeout=15,
            )

            # Check the status code and skip if not 200 OK
            print("Get", r.status_code, r.url)
            if r.status_code != 200:
                continue

            # Parse the page and find all articles
            soup = BeautifulSoup(r.content, "html.parser")
            for article in soup.select('article'):

                #get the title of the article
                title_html = article.select_one("h3 > a")
                if title_html:
                    title_text = title_html.get_text(strip=True)
                    model_match = re.search(r"(?:RTX|Radeon\s*RX|RX)\s*\d+(?:\s*TI)?(?:\s*\d+\s*GB)?", title_text, re.IGNORECASE)
                    model = model_match.group().lower().replace(" ", "") if model_match else None
                    # get link to article while splitting off fragments and parameters (removing traking)
                    link = clean_url(title_html.get("href"))
                else:
                    title_text, link, model = None, None, None

                # get price of article hml->text->number
                price_html = article.select_one("p.text-title3.text-secondary")
                if price_html:
                    price_text = price_html.get_text(strip=True)
                    price_match = re.match(r"\d*\.*\d+", price_text)
                    if price_match:
                        price = price_match.group().replace(".", "")
                    else:
                        price = price_text # probably VB only
                else:
                    price = None

                # get image of article
                image_html = article.select_one("div[data-image-container] img")
                image = image_html.get("src") if image_html else None

                print(f"Found Model {model} for {price}€: {title_text} at {link} looking like {image}")
                writer.add_document(model=model, price=price, title=title_text, page=link, image=image)

            # wait between crawls
            time.sleep(random.uniform(1, 3))
