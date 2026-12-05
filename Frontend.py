from flask import Flask, request, render_template
from whoosh import index
from whoosh.qparser import QueryParser
import random

antwort = []
app = Flask(__name__)

lastrev="none"

@app.route("/")
def start():
    zahl = random.randint(0,9) 
    return render_template('start.html' , zahl = zahl)

@app.route('/rerun', methods=['GET', 'POST'])
def rerun():
    # Querry lives here
    ix = index.open_dir("indexdir") 
    search = request.args.get('q', "")
    print("Searched for:", search)
    with ix.searcher() as searcher:
        # PLS UPDATE COMENTS
        query = QueryParser("title", ix.schema).parse(search)
        results = searcher.search(query)
        
        final_results = []
        for r in results:
            # to take a look if the key names are the same as in jinja2
            print(r)
            final_results.append(dict(r))

    return render_template('return.html', search=search, final_results=final_results)

if __name__ == "__main__":
    app.run(debug=True)


    