from whoosh import index

ix = index.open_dir("indexdir") 

# Retrieving data
from whoosh.qparser import QueryParser
with ix.searcher() as searcher:
    # find entries with the words 'first' AND 'last'
    query = QueryParser("title",ix.schema).parse("niedersachsen")
    results = searcher.search(query)

    for r in results:
        print(r)

## Ancient History. Just passing by 
    

