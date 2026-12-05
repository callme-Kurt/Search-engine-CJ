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
    ix = index.open_dir("indexdir") 
    search =request.args.get('q', "")
    with ix.searcher() as searcher:
        # find entries with the words 'first' AND 'last'
        query = QueryParser("title", ix.schema).parse(search)
        results = searcher.search(query)
        
        final_results = []
        for r in results:
            final_results.append([r['title'], r['link']])

    return render_template('return.html', final_results= final_results)

if __name__ == "__main__":
    app.run(debug=True)


    