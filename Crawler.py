import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urldefrag, urljoin , urlsplit, urlunsplit, quote, unquote
import urllib.robotparser
from whoosh.index import create_in
from whoosh.fields import *


# cleaning function 
def clean_url(root, link):
    "Returns a cleaned absolute URL without fragments or query"
    absolute = urljoin(root, link)
    parts = urlsplit(absolute)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))

#? 
logging.basicConfig(level=logging.INFO)

logging.info(f"Current Time is: {datetime.datetime.now()}")

# Index settings
#schema 
schema = Schema(title=TEXT(stored=True),
                link=STORED, # only returned on hit, not used for search
                img_link=STORED, # ditto
                short_desc=TEXT(stored=True),
                last_mod=DATETIME(stored=True),
                depth=NUMERIC(stored=True))
ix = create_in("indexdir", schema)
writer = ix.writer()

# get robots.txt
user_agent = "WebCoursePageCrawler/1.0 (+mailto:cherweg@uni-osnabrueck.de)"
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

# starting conditions for crawl
root = "https://de.wikipedia.org/wiki"
depth_limit = 2 # set this lower if you want a faster crawl (we feel you )
agenda = [("https://de.wikipedia.org/wiki/Universit%C3%A4t_Osnabr%C3%BCck", 0)] # what to crawl next (url, depth)
visited = {"https://de.wikipedia.org/wiki/Universität_Osnabrück"} # use set since every url should be only once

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
    url, depth = agenda.pop() #? 
    logging.info(f"#{count} Looking at {url} at depth {depth}")
    count += 1

    if depth <= depth_limit:
        topic = unquote(url.split("/wiki/")[-1]) # split part behind /wiki/ and decode url
        if topic == url: #split failed = we are in the wiki root
            continue
        logging.debug(f"{topic} entered at depth {depth}")

        # Get the page
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=15,)
        rest_url = f"https://de.wikipedia.org/api/rest_v1/page/summary/{quote(topic, safe='')}" # convert symbols in url / and using the rest api for info acces though the json 
        rest = requests.get(rest_url, headers={"User-Agent": user_agent}, timeout=15)
        rest_data = rest.json()

        # Check the status code and skip if not 200 OK
        logging.info(f"Get {r.status_code} {r.url}, REST-API {rest.status_code} {rest.url}")
        if r.status_code != 200:
            logging.warning(f"{url} returned {r.status_code}")
            continue

        # get last modified from page or use current time if non found
        last_modified_str = r.headers.get("Last-Modified")
        if last_modified_str:
            last_modified_dt = parsedate_to_datetime(last_modified_str).astimezone(timezone.utc).replace(tzinfo=None)
        else:
            last_modified_dt = datetime.datetime.now(timezone.utc).replace(tzinfo=None)

        # get entire page
        soup = BeautifulSoup(r.content, "html.parser")

        # get article title
        title = soup.find('span', class_='mw-page-title-main')
        title_text = title.get_text(strip=True) if title else None
        logging.info(f"Currently on Page \"{title_text}\" last modified on {last_modified_dt}")

        # get content of the article
        content = soup.find('div', id="mw-content-text")

        # get image from REST api
        image_url = rest_data.get("thumbnail", {}).get("source")

        # get short description if article has one
        extract = rest_data.get("extract", "") # REST api
        short_desc = content.find("div", class_="shortdescription") # HTML element
        if extract:
            logging.debug(f"Description loaded from REST")
            short_desc_text = extract
        elif short_desc:
            logging.debug(f"Description loaded from HTML")
            short_desc_text = short_desc.get_text(strip=True)
        else: 
            # placeholder for now.
            logging.warning(f"No description found for {url}")
            short_desc_text = "No Short Description Found. Please add good Fallback into the Crawler code."
        
        # further content extraction goes here

        #logg data in index
        writer.add_document(title=title_text, link=url, img_link=image_url, short_desc=short_desc_text, last_mod=last_modified_dt, depth=depth)

        #add new links only if below maximum depth #?
        if depth < depth_limit:
            # get all links in content
            for link in content.select("a[href]"):
                target = clean_url(root, link["href"]) # normalizing url
                if (target == root or target.startswith(root + "/")):
                    # only add new url if it was never in our list of targets to visit (keep duplicates out of the agenda)
                    if unquote(target) not in visited:
                        visited.add(unquote(target)) #always log as visited to avoid repeated checks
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