import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlsplit, urlunsplit
import time
import random
import re

# where to start crawling
root = "https://www.kleinanzeigen.de/s-pc/"

pcs = "/k0c228"
pc_extra = "/k0c225"

models = ["rtx", "rx"]
categories = [pc_extra, pcs]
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
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"},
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
                title_text = title_html.get_text(strip=True) if title_html else None
                
                # reconstruct link to article while splitting off fragments and parameters (removing traking)
                relative_link = title_html.get("href") if title_html else None
                link_parts = urlsplit(urljoin("https://www.kleinanzeigen.de", relative_url)) if relative_url else None
                link = urlunsplit((link_parts.scheme, link_parts.netloc, link_parts.path, "", ""))

                # get price of article hml->text->number
                price_html = article.select_one("p.text-title3.text-secondary")
                price_text = price_html.get_text(strip=True) if price_html else None
                price = re.findall("\d+", price_text)[0]

                # get image of article
                image_html = article.select_one("div[data-image-container] img")
                image = image_html.get("src") if image_html else None

                print(f"Found Article: {title_text} for {price} looking like {image} at {link}")
                #todo add to index with correct attributes

            # wait between crawls
            time.sleep(random.uniform(1, 3))
