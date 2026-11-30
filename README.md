# MetaHarvester

<p align="center">
  <img src="logo.png" alt="MetaHarvester Logo" width="180">
  <br>
  <b>Next-Generation Asynchronous Document & Metadata Reconnaissance Engine</b>
  <br>
  <i>Designed as a modern, high-speed, anti-blocking successor to Metagoofil.</i>
</p>

---

## ⚡ Why MetaHarvester?

In late 2026, legacy tools like **Metagoofil** broke and were archived because search engines blocked Google scraping libraries. Furthermore, legacy tools only downloaded documents and left metadata analysis up to manual post-processing.

**MetaHarvester** fixes these issues by redesigning the recon pipeline from the ground up:

- 🚀 **Multi-Engine Harvester**: Leverages DuckDuckGo, Bing, and other search indexes to passively uncover public documents without Google 429 rate-limiting.
- ⚡ **Pure Asynchronous Engine (`asyncio` + `aiohttp`)**: Handles hundreds of concurrent downloads with streaming chunks and minimal memory consumption.
- 🔍 **Built-in Metadata Extraction**: Automatically parses PDF, DOCX, XLSX, and PPTX files in-memory without needing external utilities like `exiftool`.
- 🎯 **Target Profiling & Credential Access**: Automatically compiles discovered document authors into clean, deduplicated username wordlists ready for password spraying (Hydra, Metasploit).
- 🕵️ **CVE Hunting**: Extracts software names and generator tools (e.g., Microsoft Office 2013, LibreOffice, Acrobat Distiller) to identify unpatched client software.
- 🛡️ **OPSEC-Ready**: Full native support for SOCKS5 and HTTP proxies (including seamless Tor routing via `socks5://127.0.0.1:9050`).
- 🔒 **Safe By Design**: Traversal-proof filename sanitization and hash-based collision prevention (`filename_[hash].pdf`).

---

## 📦 Installation

```bash
git clone https://github.com/rahatsahriarrafi/MetaHarvester.git
cd MetaHarvester
pip install -r requirements.txt
chmod +x metaharvester.py
```

### 🔄 Updating MetaHarvester
To update your local installation to the latest GitHub release at any time, run:
```bash
./update.sh
```

---

## 🚀 Quick Start

### 1. Passive Document Discovery (No Downloads)
Find all publicly indexed files for a target domain:
```bash
./metaharvester.py -d target.com -t pdf,docx,xlsx
```

### 2. Download & Extract Metadata
Download discovered files and automatically analyze author/software metadata:
```bash
./metaharvester.py -d target.com -w -o ./loot
```

### 3. Red Team Engagement (Proxy + User Spray Wordlist + JSON Report)
Route traffic through Tor, generate a password spray wordlist, and export structured JSON:
```bash
./metaharvester.py -d target.com -w \
  --proxy socks5://127.0.0.1:9050 \
  --user-wordlist spray_users.txt \
  --export-json report.json \
  --export-csv report.csv
```

---

## 📋 CLI Reference

| Flag | Description | Default |
| :--- | :--- | :--- |
| `-d, --domain` | **(Required)** Target domain (e.g. `example.com`) | None |
| `-t, --types` | Comma-separated file extensions to search | `pdf,docx,xlsx,pptx` |
| `-l, --limit` | Maximum results to harvest per filetype | `25` |
| `-o, --output` | Directory where downloaded documents will be saved | `./downloads` |
| `-w, --download` | Enable downloading and automatic metadata analysis | `False` |
| `-r, --threads` | Maximum concurrent async download workers | `10` |
| `--proxy` | Proxy URL for OPSEC (e.g., `socks5://127.0.0.1:9050`) | `None` |
| `--user-wordlist`| Output file path to save extracted usernames for spraying | `None` |
| `--export-json` | Output file path to export full JSON metadata report | `None` |
| `--export-csv` | Output file path to export summarized CSV report | `None` |

---

## 👤 Author

Developed and maintained by **Rahat Sahriar Rafi** ([@rahatsahriarrafi](https://github.com/rahatsahriarrafi)) / **Team NullX**.

## ⚖️ License

Distributed under the [MIT License](LICENSE).
