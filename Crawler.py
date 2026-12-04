import requests
from bs4 import BeautifulSoup
from urllib.parse import urldefrag, urljoin
import time
import random

# where to start crawling
root = "https://de.wikipedia.org/wiki"

depth_limit = 2
agenda = [("https://de.wikipedia.org/wiki/Universität_Osnabrück", 0)] # what to crawl next
vist_planned = ["https://de.wikipedia.org/wiki/Universit%C3%A4t_Osnabr%C3%BCck"]

while agenda:
    url, depth = agenda.pop()
    print(f"Looking at {url} at depth {depth}")

    if depth <= depth_limit:
        print(f"{url} entered at depth {depth}")
        
        # Get the page
        r = requests.get(
            url,
            headers={"User-Agent": "WebCoursePageCrawler/0.2 (contact: cherweg@uni-osnabrueck.de)"},
            timeout=15,
        )

        # Check the status code and skip if not 200 OK
        print("Get", r.status_code, r.url)
        if r.status_code != 200:
            continue

        # Parse the page and find all links
        soup = BeautifulSoup(r.content, "html.parser")
        title = soup.find('span', class_='mw-page-title-main').get_text(strip=True)
        print(f"Currently on Page :{title}")

        content = soup.find('div', id="mw-content-text")

        if depth != depth_limit:
            for link in content.select("a[href]"):

                # Get the absolute URL of the link, and remove any fragment (the part after #)
                target, _ = urldefrag(urljoin(r.url, link["href"]))
                if (target == root or target.startswith(root + "/")):
                    print("Found ", target)
                    # only add new url if it was never in our list of targets to visit (keep duplicates out of the agenda)
                    if target not in vist_planned:
                        agenda.append((target, depth + 1))
                        vist_planned.append((target))
                    else:
                        print(f"{target} is already in the visitation list")
        else:
            print(f"{url} ist last depth")


        time.sleep(1 + random.random()) # prevent request spamm

    else:
        print(f"{url} at maximum depth {depth}")

print(agenda)