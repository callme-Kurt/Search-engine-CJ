from whoosh.qparser import QueryParser
from whoosh import index

ix = index.open_dir("indexdir") 

# Retrieving data
with ix.reader() as reader:
    model_counts = []
    for term, info in reader.iter_field("model"):
        model_counts.append((term.decode("utf-8"), info.doc_frequency()))
    
model_counts.sort(key=lambda x: x[1], reverse=True)
for model, count in model_counts:
    print(f"{model} : {count}")