from flask import Flask, request, render_template
from whoosh import index
from whoosh.qparser import QueryParser
import datetime

antwort = []
app = Flask(__name__)
ix = index.open_dir("indexdir") 
lastrev="none"
#main page 
@app.route("/")
def start():
    zahl = datetime.date.today() #damit zeit angezeigt wird
    anzahl_aktiv = ix.doc_count()
    return render_template('start.html' , zahl = zahl, anzahl_aktiv = anzahl_aktiv ) # das start html als render 

#the page that opens after search 
@app.route('/rerun', methods=['GET', 'POST'])
def rerun():
    # Querry lives here
    
    search = request.args.get('q', "")
    print("Searched for:", search)
    with ix.searcher() as searcher: # this is the main query 
        # PLS UPDATE COMENTS / i will try 
        query = QueryParser("title", ix.schema).parse(search)
        results = searcher.search(query,limit=100)
        
        final_results = []
        for r in results:
            # to take a look if the key names are the same as in jinja2 (becaus of html implementation)
            print(r)
            final_results.append(dict(r))

    return render_template('return.html', search=search, final_results=final_results) # that the new site is getting opend 

if __name__ == "__main__":
    app.run(debug=True)


    