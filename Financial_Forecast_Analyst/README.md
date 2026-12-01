# Financial Forecast Analyst

**Status: work in progress**

Forecasts quarterly revenue for about 10 US retail companies using
macroeconomic data (FRED) and company filings (SEC EDGAR), then adds an
LLM agent that explains each forecast in plain language, with citations
to the filings it used.

## What it will do
- Pull macro indicators and company financials automatically
- Compare several forecasting models using rolling backtests
- Search company filings for the context behind the numbers
- Answer questions like "why is the forecast for Target lower next quarter?"
  using tools instead of guessing

## Tech
Python, pandas, LightGBM, statsmodels, ChromaDB, OpenAI API, Streamlit

## Results
Coming soon.