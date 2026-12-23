# credit_finder

Searches the web for a school's course catalog, fetches a small number of matching
pages, and looks for credit values near the requested course code. When sources
agree, the app highlights the credit count; when they disagree, it shows the
conflicting values. Source links and detected catalog years are included so
results can be checked against the official catalog.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Enter the school, course title or subject, course number, and optionally the
catalog year. Search results are cached in SQLite for 14 days. Set
`COURSE_CACHE_PATH` to choose a different cache-file location.
No Gemini or other AI API key is required. The search provider may throttle
automated queries, and a Streamlit Cloud cache can be cleared when its runtime
restarts or redeploys. Search terms are sent to external web search providers
through DDGS.

This performs a bounded search and parses up to four HTML pages; it does not
crawl or index the whole internet. Some catalog sites block automated requests
or render course details with JavaScript, and extracted credit values may be
incomplete or ambiguous. Always open the linked source and verify the catalog
year, course, and any lecture/lab credit split before relying on a result.
