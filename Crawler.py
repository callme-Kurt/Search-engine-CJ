import requests
from bs4 import BeautifulSoup
from urllib.parse import urldefrag, urljoin , urlsplit
import urllib.robotparser
import time
import random
import logging

def clean_url(root, link):
    "Returs a cleaned absolute URL without framents or query"
    absolute = urljoin(root, link)
    parts = urlsplit(absolute)
    cleaned = urljoin( , parts.query="", parts.fragment="")

logging.basicConfig(level=logging.DEBUG)

# get robots.txt
user_agent = "WebCoursePageCrawler/0.6 (+mailto:cherweg@uni-osnabrueck.de)"
robot_url = "https://de.wikipedia.org/robots.txt"
robots = requests.get(robot_url, headers={"User-Agent": user_agent}, timeout=15,)

# parsing robot.txt
rp = urllib.robotparser.RobotFileParser()
if robots.status_code == 200:
    rp.parse(robots.text.splitlines())
    logging.info(f"robots.txt entries: {rp.entries}") 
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
depth_limit = 2
agenda = [("https://de.wikipedia.org/wiki/Universität_Osnabrück", 0)] # what to crawl next (url, depth)
visited = {"https://de.wikipedia.org/wiki/Universit%C3%A4t_Osnabr%C3%BCck"} # use set since every url should be only once

# main crawl loop
while agenda:
    url, depth = agenda.pop()
    logging.info(f"Looking at {url} at depth {depth}")

    if depth <= depth_limit:
        logging.info(f"{url} entered at depth {depth}")

        # Get the page
        r = requests.get(url, headers={"User-Agent": user_agent}, timeout=15,)

        # Check the status code and skip if not 200 OK
        logging.info(f"Get {r.status_code} {r.url}")
        if r.status_code != 200:
            logging.warning(f"{url} returned {r.status_code}")
            continue

        # Parse the page and find all links
        soup = BeautifulSoup(r.content, "html.parser")
        title = soup.find('span', class_='mw-page-title-main').get_text(strip=True)
        logging.info(f"Currently on Page :{title}")

        content = soup.find('div', id="mw-content-text")

        #add new links only if below maximum depth
        if depth < depth_limit:
            # get all links in content
            for link in content.select("a[href]"):
                # Get the absolute URL of the link, and remove any fragment (the part after #)
                full_url = urljoin(r.url, link["href"])
                target, _ = urldefrag(urljoin(r.url, link["href"]))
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
        time.sleep(delay) 

    else:
        logging.error(f"{url} in agenda at {depth} > maximum, this should not happen.")

print(agenda)