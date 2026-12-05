# Index Schema
curret schema is
```python
Schema(title=TEXT(stored=True), last_mod=DATETIME, depth=NUMERIC)
```
* *title* store the page's title in plaintext
* *last_mod* stores the mages last modification date as a datetime object
* *depth* stores the distance to the start page at wich it was **first** found (current limitation of the code)