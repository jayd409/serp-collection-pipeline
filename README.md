# SERP Collection Pipeline

A production-ready pipeline for collecting and analyzing Google search results at scale. Designed for research comparing search engine results with AI-generated responses.

## 📋 Overview

This pipeline provides automated tools to:
- Extract and clean user queries from datasets
- Filter and validate search queries with quality checks
- Collect Google search results with raw HTML preservation
- Save results in multiple formats (CSV, JSON, HTML)
- Resume interrupted collections automatically
- Support large-scale data collection (10K+ queries)

## 🏗️ Project Structure
```
serp-collection-pipeline/
├── scripts/
│   ├── clean_messages_a.py    # Extract user messages from datasets
│   ├── filter_queries.py      # Clean and filter search queries
│   └── optimized_search.py    # Main collection script with resume capability
├── data/
│   ├── search_arena_user_messages.csv                    # Extracted user messages
│   ├── search_arena_user_messages_filtered_*.csv         # Filtered queries
│   └── search_results/                                    # Output directory
│       ├── html/              # Raw HTML files for each query
│       ├── serps.jsonl        # WebSearcher-compatible format
│       ├── batch_*.json       # Incremental JSON batches
│       ├── batch_*.csv        # Incremental CSV batches
│       └── final_results.*    # Combined final results
└── README.md
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- Chrome browser installed
- ChromeDriver (ARM64 for Mac M1, x86_64 for Intel)

### Installation
```bash
# Clone repository
git clone https://github.com/jayd409/serp-collection-pipeline.git
cd serp-collection-pipeline

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install pandas selenium langdetect
```

## 📊 Pipeline Workflow

### Step 1: Extract User Messages
```bash
python scripts/clean_messages_a.py
```

**Purpose**: Extract user queries from raw datasets
- Loads dataset and filters for user messages (role == 'user')
- Removes empty messages and duplicates
- Outputs: `data/search_arena_user_messages.csv`

**Input**: Raw dataset with conversation messages
**Output**: Clean CSV with user queries only

---

### Step 2: Filter Queries
```bash
python scripts/filter_queries.py
```

**Filtering criteria:**
- ✅ English language only (using langdetect)
- ✅ Meaningful content (3+ words, 10-500 characters)
- ✅ Remove duplicates, gibberish, spam patterns
- ✅ Alphanumeric validation (>50% letters)
- ✅ No excessive special characters or repeated patterns

**Input**: `data/search_arena_user_messages.csv`
**Output**: `data/search_arena_user_messages_filtered_<timestamp>.csv`

---

### Step 3: Collect Search Results
```bash
python scripts/optimized_search.py
```

**Features:**
- 🔄 **Auto-resume**: Continues from last completed query
- 💾 **Batch saving**: Saves every 100 queries (configurable)
- 📊 **Multiple formats**: CSV, JSON, and raw HTML
- 🌐 **HTML preservation**: Complete page HTML for re-parsing
- ⚡ **Progress tracking**: Real-time stats and ETA

**Input**: `data/search_arena_user_messages_filtered_<timestamp>.csv`
**Output**: Results in `data/search_results/` directory

## 📝 Configuration

### Filter Queries (`filter_queries.py`)
```python
INPUT_CSV = "../data/search_arena_user_messages.csv"
OUTPUT_CSV = f"../data/search_arena_user_messages_filtered_{timestamp}.csv"
MIN_WORDS = 3          # Minimum words per query
MAX_WORDS = 100        # Maximum words per query
```

### Search Collection (`optimized_search.py`)
```python
INPUT_CSV = "data/search_arena_user_messages_filtered_*.csv"
OUTPUT_DIR = Path("data/search_results")
MAX_QUERIES = None        # None = all queries, or set number
DELAY = 3                 # Seconds between searches
HEADLESS = True           # Run browser in background
SAVE_INTERVAL = 100       # Save batch every N queries
```

## 📊 Output Formats

### CSV Format
Tabular data for analysis:
```csv
query,rank,title,url,domain,snippet,snippet_length,timestamp
"example search",1,"Example Title","https://example.com","example.com","Example snippet...",150,"2024-11-23T16:30:00"
```

### JSON Format
Structured data with full metadata:
```json
{
  "query": "example search",
  "rank": 1,
  "title": "Example Result",
  "url": "https://example.com",
  "domain": "example.com",
  "displayed_url": "example.com › page",
  "snippet": "Example snippet text with description...",
  "full_text": "Complete text from result container",
  "snippet_length": 150,
  "has_snippet": true,
  "result_type": "organic",
  "timestamp": "2024-11-23T16:30:00"
}
```

### JSONL Format (serps.jsonl)
WebSearcher-compatible for re-parsing:
```jsonl
{"query": "...", "rank": 1, "html": "...", "timestamp": 1234567890, "url": "...", "serp_id": "..."}
```

### HTML Files
Individual HTML files for each query:
```
data/search_results/html/
├── query_000001.html
├── query_000002.html
└── ...
```

## 🔧 Resume Capability

If collection is interrupted, simply run again:
```bash
python scripts/optimized_search.py
```

The script automatically:
- ✅ Detects last completed query from `serps.jsonl`
- ✅ Loads existing batch results
- ✅ Continues from interruption point
- ✅ Appends new results seamlessly

## 📈 Performance Metrics

- **Speed**: 15-25 queries/minute (3s delay)
- **Scalability**: Tested with 13,000+ queries
- **Success Rate**: 95%+ with proper rate limiting
- **Storage**: ~50KB per query (HTML + parsed results)

### Time Estimates

| Queries | Estimated Time |
|---------|---------------|
| 1,000   | 45-70 min     |
| 5,000   | 4-6 hours     |
| 10,000  | 7-12 hours    |

## 🛡️ Error Handling

Built-in handling for:
- **Google blocks/CAPTCHA**: 30-second pause + automatic retry
- **Network timeouts**: Retry logic with exponential backoff
- **Missing results**: Logs warning and continues
- **Keyboard interrupt**: Saves progress on Ctrl+C
- **Invalid selectors**: Tries 9 different container selectors

## 🔬 Research Applications

- Search engine quality analysis
- AI vs traditional search comparison
- SERP composition research
- Academic studies on information retrieval
- Dataset creation for ML/NLP projects
- Query understanding and classification

## 📦 Scripts Documentation

### `clean_messages_a.py`
**Purpose**: Extract user messages from conversation datasets

**Process**:
1. Loads raw dataset (e.g., from HuggingFace datasets)
2. Filters messages where `role == 'user'`
3. Removes empty messages and duplicates
4. Saves cleaned queries to CSV

**Usage**:
```bash
python scripts/clean_messages_a.py
```

**Output**: `data/search_arena_user_messages.csv`

---

### `filter_queries.py`
**Purpose**: Clean and filter queries for quality

**Filters Applied**:
- Language detection (English only)
- Content validation (meaningful text, not gibberish)
- Length constraints (3+ words, 10-500 characters)
- Duplicate removal
- Spam pattern detection
- Special character validation

**Usage**:
```bash
python scripts/filter_queries.py
```

**Output**: `data/search_arena_user_messages_filtered_<timestamp>.csv`

---

### `optimized_search.py`
**Purpose**: Main collection script with production features

**Key Features**:
- Selenium-based Google search automation
- Multi-selector result parsing (9 different selectors)
- Batch saving every 100 queries
- Automatic resume from last checkpoint
- HTML preservation in multiple formats
- Real-time progress tracking
- Comprehensive error handling

**Data Extracted**:
- Title, URL, domain
- Snippet text and length
- Full text from result container
- Featured snippets and knowledge panels
- Result metadata (rank, timestamp, type)

**Usage**:
```bash
python scripts/optimized_search.py
```

**Output**: 
- CSV batches: `data/search_results/batch_*.csv`
- JSON batches: `data/search_results/batch_*.json`
- HTML files: `data/search_results/html/query_*.html`
- JSONL: `data/search_results/serps.jsonl`
- Final combined: `data/search_results/final_results.*`

**Built for large-scale search engine research and AI comparison studies.**