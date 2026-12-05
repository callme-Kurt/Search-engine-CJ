import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urldefrag, urljoin , urlsplit, urlunsplit
import urllib.robotparser
from whoosh.index import create_in
from whoosh.fields import *

def clean_url(root, link):
    "Returns a cleaned absolute URL without fragments or query"
    absolute = urljoin(root, link)
    parts = urlsplit(absolute)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

logging.basicConfig(level=logging.INFO)

logging.info(f"Current Time is: {datetime.datetime.now()}")

# Index settings
schema = Schema(title=TEXT(stored=True), link=TEXT(stored=True), last_mod=DATETIME, depth=NUMERIC)
ix = create_in("indexdir", schema)
writer = ix.writer()

# get robots.txt
user_agent = "WebCoursePageCrawler/0.7 (+mailto:cherweg@uni-osnabrueck.de)"
robot_url = "https://de.wikipedia.org/robots.txt"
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

# starting coditios for crawl
root = "https://de.wikipedia.org/wiki"
depth_limit = 1
agenda = [("https://de.wikipedia.org/wiki/Universität_Osnabrück", 0)] # what to crawl next (url, depth)
visited = {"https://de.wikipedia.org/wiki/Universit%C3%A4t_Osnabr%C3%BCck"} # use set since every url should be only once

count = 0
# main crawl loop
while agenda:
    # every 100 visited pages comit and re open writer
    if (count%100 == 0):
        if writer:
            logging.info(f"Comitting current Progress to Index")
            writer.commit()
            logging.debug(f"Clearing Writer after Commit")
            writer = None
        if writer is None:
            logging.debug(f"Reopening Index Writer")
            writer = ix.writer()

    # take next url and it's depth from agenda
    url, depth = agenda.pop()
    logging.info(f"#{count} Looking at {url} at depth {depth}")
    count += 1

    if depth <= depth_limit:
        logging.debug(f"{url} entered at depth {depth}")

        # Get the page
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=15,)

        # Check the status code and skip if not 200 OK
        logging.info(f"Get {r.status_code} {r.url}")
        if r.status_code != 200:
            logging.warning(f"{url} returned {r.status_code}")
            continue

        # get last modified
        last_modified_str = r.headers.get("Last-Modified")
        if last_modified_str:
            last_modified_dt = parsedate_to_datetime(last_modified_str).astimezone(timezone.utc).replace(tzinfo=None)
        else:
            last_modified_dt = datetime.datetime.now(timezone.utc).replace(tzinfo=None)

        # Parse the page and find all links
        soup = BeautifulSoup(r.content, "html.parser")
        try:
            title = soup.find('span', class_='mw-page-title-main').get_text(strip=True)
            logging.info(f"Currently on Page \"{title}\" last modified on {last_modified_dt}")
        except:
            title = None
            logging.info(f"Currently on titleless Page last modified on {last_modified_dt}")

        content = soup.find('div', id="mw-content-text")
        # here would be any kind of content extraction if we decide on it

        #logg data in index
        writer.add_document(title=title, link=url, last_mod=last_modified_dt, depth=depth)

        #add new links only if below maximum depth
        if depth < depth_limit:
            # get all links in content
            for link in content.select("a[href]"):
                target = clean_url(root, link["href"]) # normalizing url
                if (target == root or target.startswith(root + "/")):
                    # only add new url if it was never in our list of targets to visit (keep duplicates out of the agenda)
                    if target not in visited:
                        visited.add(target) #always log as visited to avoid repeated checks
                        if rp.can_fetch(user_agent, target):
                            agenda.append((target, depth + 1))
                            logging.info(f"{target} added to agenda")
                        else:
                            logging.error(f"Access Denied. {target} blocked by robots.txt")
                    else:
                        logging.debug(f"{target} is already in the visitation list")
        else:
            logging.info(f"{url} is at max depth. No links Added")
        
        # prevent request spam
        time.sleep(delay + random.random()) 

    else:
        logging.error(f"{url} in agenda at {depth} > maximum, this should not happen.")

writer.commit()
print("Crawling Complete")