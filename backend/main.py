from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List
import httpx
from bs4 import BeautifulSoup
import csv
import io
import json
import re

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ScrapeRequest(BaseModel):
    url: str
    fields: List[str]
    output_format: str = "csv"

def smart_extract(soup: BeautifulSoup, field: str):
    field_lower = field.lower().strip()
    results = []

    # Price
    if any(k in field_lower for k in ["price", "cost", "rate", "fee"]):
        for el in soup.find_all(string=re.compile(r'[\$\€\£\₹]?\s*\d+[\.,]\d{2}')):
            t = el.strip()
            if t:
                results.append(t)

    # Image URL
    elif any(k in field_lower for k in ["image", "img", "photo", "picture", "thumbnail"]):
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if src and not src.startswith("data:"):
                results.append(src)

    # Link / URL
    elif any(k in field_lower for k in ["link", "url", "href"]):
        for a in soup.find_all("a", href=True):
            results.append(a["href"])

    # Title / Name / Heading
    elif any(k in field_lower for k in ["title", "name", "heading", "product"]):
        for tag in ["h1", "h2", "h3", "h4"]:
            for el in soup.find_all(tag):
                t = el.get_text(strip=True)
                if t:
                    results.append(t)

    # Rating / Stars
    elif any(k in field_lower for k in ["rating", "star", "score", "review count"]):
        for el in soup.find_all(string=re.compile(r'\d+(\.\d+)?\s*(out of|stars?|/\s*5|/\s*10)?', re.I)):
            t = el.strip()
            if t and len(t) < 30:
                results.append(t)

    # Description
    elif any(k in field_lower for k in ["description", "desc", "summary", "detail", "about"]):
        for el in soup.find_all("p"):
            t = el.get_text(strip=True)
            if len(t) > 40:
                results.append(t)

    # Date
    elif any(k in field_lower for k in ["date", "time", "published", "posted"]):
        for el in soup.find_all(["time", "span", "div"]):
            dt = el.get("datetime") or el.get_text(strip=True)
            if dt and re.search(r'\d{4}|\d{1,2}[\/\-]\d{1,2}', dt):
                results.append(dt)

    # Author
    elif any(k in field_lower for k in ["author", "writer", "by", "creator"]):
        for el in soup.find_all(["span", "a", "div"], class_=re.compile(r'author|writer|byline', re.I)):
            t = el.get_text(strip=True)
            if t:
                results.append(t)

    # Category / Tag
    elif any(k in field_lower for k in ["category", "tag", "label", "genre", "type"]):
        for el in soup.find_all(["span", "a", "li"], class_=re.compile(r'categor|tag|label|genre', re.I)):
            t = el.get_text(strip=True)
            if t:
                results.append(t)

    # Email
    elif "email" in field_lower:
        for el in soup.find_all(string=re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')):
            match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', el)
            if match:
                results.append(match.group())

    # Phone
    elif any(k in field_lower for k in ["phone", "mobile", "contact number", "tel"]):
        for el in soup.find_all(string=re.compile(r'[\+\(]?\d[\d\s\-\(\)]{7,}\d')):
            match = re.search(r'[\+\(]?\d[\d\s\-\(\)]{7,}\d', el)
            if match:
                results.append(match.group().strip())

    # Availability / Stock
    elif any(k in field_lower for k in ["availability", "stock", "in stock", "available"]):
        for el in soup.find_all(string=re.compile(r'in stock|out of stock|available|unavailable', re.I)):
            t = el.strip()
            if t:
                results.append(t)

    # Generic fallback — search by class/id hint
    else:
        for el in soup.find_all(class_=re.compile(field_lower.replace(" ", "[-_]?"), re.I)):
            t = el.get_text(strip=True)
            if t:
                results.append(t)

    # Deduplicate preserving order
    seen = set()
    unique = []
    for r in results:
        if r not in seen:
            seen.add(r)
            unique.append(r)
    return unique[:50]


@app.post("/scrape")
async def scrape(req: ScrapeRequest):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, verify=False) as client:
            response = await client.get(req.url, headers=headers)
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=400, detail=f"HTTP error {e.response.status_code} for URL: {req.url}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch URL: {str(e)}")

    soup = BeautifulSoup(response.text, "html.parser")

    extracted = {}
    for field in req.fields:
        extracted[field] = smart_extract(soup, field)

    # Build rows (zip all field lists by index)
    max_rows = max((len(v) for v in extracted.values()), default=0)
    rows = []
    for i in range(max_rows):
        row = {}
        for field in req.fields:
            vals = extracted[field]
            row[field] = vals[i] if i < len(vals) else "N/A"
        rows.append(row)

    if not rows:
        rows = [{field: "N/A" for field in req.fields}]

    # Format output
    if req.output_format == "json":
        return {"format": "json", "data": rows, "total_rows": len(rows)}

    elif req.output_format == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=req.fields)
        writer.writeheader()
        writer.writerows(rows)
        return {"format": "csv", "data": output.getvalue(), "total_rows": len(rows)}

    else:
        return {"format": "json", "data": rows, "total_rows": len(rows)}


@app.get("/")
def root():
    return {"status": "Web Scraper API running"}