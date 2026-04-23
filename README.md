# WebHarvest

**URL → Dataset in one click.**

WebHarvest is a fast, beautiful, full-stack application that allows you to instantly extract structured datasets from any website without writing a single line of code. Simply paste a URL, list the fields you want to extract, and export the data as a clean CSV or JSON file.

## ✨ Features
- **Zero-Config Scraping:** Just specify human-readable field names (e.g. "Title", "Price", "Image URL").
- **Smart Heuristic Extraction:** Fast, local extraction built on `BeautifulSoup` and `lxml` that automatically maps your fields to the correct HTML elements without needing LLMs.
- **Premium Glassmorphic UI:** A dark-themed, modern interface built with vanilla HTML/CSS/JS, featuring micro-animations and seamless view transitions.
- **Export Options:** Instantly preview your data in a beautiful table format, view raw JSON, or download as a CSV.

## 🛠️ Tech Stack
- **Frontend:** Vanilla HTML, CSS, JavaScript (Space Mono & DM Sans fonts)
- **Backend:** Python, FastAPI, httpx
- **Scraping Engine:** BeautifulSoup4, lxml, Regex-based smart extraction

## 🚀 Getting Started

### Prerequisites
- Python 3.8+
- A modern web browser

### 1. Setup the Backend
The backend serves a lightning-fast FastAPI endpoint that handles fetching and parsing the requested webpage.

```bash
# Clone the repository and navigate to the project directory
cd webscraping

# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# Navigate to the backend directory and install dependencies
cd backend
pip install -r requirements.txt

# Start the FastAPI server
python3 -m uvicorn main:app --reload --port 8000
```
*The backend will now be running on `http://127.0.0.1:8000`*

### 2. Run the Frontend
Because the frontend is built with vanilla web technologies, you don't need a build step!
Simply open the `index.html` file in your preferred web browser:
```bash
# Open directly via terminal (macOS)
open index.html
```

## 📖 How to Use
1. Enter the target **Website URL** in the provided input box.
2. List the **Fields to extract** (one per line). *Example: Title, Price, Description, Image URL.*
3. Select your preferred output format (**CSV** or **JSON**).
4. Click **Generate Dataset**.
5. Once the extraction is complete, you can preview the results in the table and click **↓ Download** to save your dataset.

## 💡 Notes on Smart Extraction
The backend utilizes a smart `smart_extract` function that checks your requested fields against common web patterns:
- Price / Cost
- Image URLs / Thumbnails
- Titles / Headings
- Ratings / Stars
- Descriptions / Summaries
- Email & Phone numbers
- Availability / Stock status

If a field doesn't match a known pattern, it will intelligently fall back to searching for CSS classes or IDs that match your field name.
