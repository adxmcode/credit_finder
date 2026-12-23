# Course Catalog Finder

Find likely course catalog pages by school and subject prefix (for example,
Arizona State University and `ENG`). The app searches the web and displays a
short list of school-matched catalog links with buttons to open them. It does
not try to guess course credit values or automatically redirect you.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Searches are cached in SQLite for two days. Set `COURSE_CACHE_PATH` to choose a
different cache-file location. No AI API key is required. Search terms are sent
to external web search providers through DDGS, which may throttle automated
queries. A Streamlit Cloud cache may be cleared when its runtime restarts or
redeploys.

The app shows links from web search, not a complete index of every school's
catalog. Confirm that the destination is the intended school and catalog year.
