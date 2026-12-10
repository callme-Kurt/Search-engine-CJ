import random
import logging
import pandas as pd
from whoosh import index
from whoosh.qparser import QueryParser
from flask import Flask, request, render_template

def get_ranked_listings(user_mode="Raster", user_res="1080p", search_query=None):
    # get the tergeted benchmark column
    target_col = f"{user_mode.capitalize()}_{user_res.lower()}"

    if target_col not in df_bench.columns:
        raise ValueError(f"Invalid target column: '{target_col}' not found in fps table.")
    
    # Retrieve data
    with ix.searcher() as searcher:
        # if we have a search query
        if search_query:
            # search for search query
            q = QueryParser("title", ix.schema).parse(search_query)
            hits = searcher.search(q, limit=None)
            # convert hits from whoosh to dict
            listings = [dict(h) for h in hits]
        # if no querry entered
        else:
            logging.info("No query phrase. Listing all")
            listings = list(searcher.all_stored_fields()) # no conversion needed

    # if there are no hits return empty df
    if not listings:
        logging.warning("No Results found. Returning Empty")
        return pd.DataFrame()

    # convert results to df
    df_listings = pd.DataFrame(listings)

    # drop entries with no valid price or model
    df_listings = df_listings.dropna(subset=["price", "model"])
    df_listings["price"] = pd.to_numeric(df_listings["price"], errors="coerce")
    df_listings = df_listings[df_listings["price"] > 0]

    # stop if that for some reason has emptied the df of valid entries
    if df_listings.empty:
        logging.warning("No Results Left afer numeric Cleaning. Returning Empty")
        return df_listings

    # merge each with taget fps data 
    merged = df_listings.merge(df_bench[["Card", target_col]], left_on="model", right_on="Card", how="inner").drop(columns=["Card"])
    merged = merged.rename(columns = {target_col: "fps"}) # change benchmakt to fps

    # stop if that somehow causes the df to be empty (really shouldn't but just in case)
    if merged.empty:
        logging.warning("No Results Left afer merging with fps_table. Returning Empty")
        return merged

    # multiplier to punish more expensice cards 
    price_factor = 1.15
    # calculate the score (RN it's just frames/euro * 1000)
    merged["fps_score"] = ((merged["fps"] / merged["price"] * price_factor * 1000)).round(0).astype(int)

    #rank by score
    ranked = merged.sort_values(by="fps_score", ascending=False)

    return ranked


# -- main code --
# read bencmarks and ensure uppercase model names for matching
app = Flask(__name__)

# benchmarks needed for querry
df_bench = pd.read_csv("fps_table.csv", sep=";")
df_bench["Card"] = df_bench["Card"].str.strip().str.upper()
ix = index.open_dir("indexdir") 

lastrev="none"

@app.route("/")
def start():
    zahl = random.randint(0,9) 
    return render_template('start.html' , zahl = zahl)

@app.route('/results', methods=['GET', 'POST'])
def rerun():
    # get inputs
    search = request.args.get('q', "")
    mode = request.args.get('mode', "raster")
    resolution = request.args.get('res', "1080p")

    # Query lives here
    listings = get_ranked_listings(user_mode=mode,
                                   user_res=resolution,
                                   search_query=search)
    logging.info(f"Search showed {len(listings)} results")
    logging.info(listings.iloc[0])

    # passing back results as well as search inputs to set search bar defaults properly
    return render_template('return.html',
                           final_results=listings.to_dict(orient="records"),
                           mode=mode.lower(),
                           res=resolution,
                           search=search
                           )

if __name__ == "__main__":
    app.run(debug=True)


    