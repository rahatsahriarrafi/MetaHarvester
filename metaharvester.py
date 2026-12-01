#!/usr/bin/env python3
"""
MetaHarvester - Next-Gen Metadata & Document Reconnaissance Engine
Author: Rahat Sahriar Rafi (@rahatsahriarrafi)
Organization: Team NullX
License: MIT
"""

import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
import ssl
import sys
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Set
import xml.etree.ElementTree as ET
import zipfile

__author__ = "Rahat Sahriar Rafi"
__copyright__ = "Copyright (c) 2026 Rahat Sahriar Rafi"
__license__ = "MIT"
__version__ = "1.0.0"

# Third-party libraries
try:
    import aiohttp
    from aiohttp_socks import ProxyConnector
except ImportError:
    print("[-] Missing required library. Install with: pip install aiohttp aiohttp-socks")
    sys.exit(1)

try:
    from rich.console import Console
    from rich.table import Table
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, DownloadColumn, TransferSpeedColumn
    from rich.panel import Panel
    console = Console()
except ImportError:
    console = None

try:
    import pypdf
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)
except ImportError:
    pypdf = None


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:109.0) Gecko/20100101 Firefox/119.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
]


@dataclass
class DocumentMetadata:
    filename: str
    file_path: str
    file_type: str
    url: str
    file_size_bytes: int = 0
    author: Optional[str] = None
    creator_tool: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[str] = None
    modification_date: Optional[str] = None
    company: Optional[str] = None
    internal_paths: List[str] = field(default_factory=list)
    raw_metadata: Dict[str, str] = field(default_factory=dict)


class SearchHarvester:
    """Multi-Engine Search Harvester to avoid Google blocking."""

    def __init__(self, domain: str, session: aiohttp.ClientSession, delay: float = 2.0):
        self.domain = domain
        self.session = session
        self.delay = delay

    async def search_duckduckgo(self, filetype: str, max_results: int) -> Set[str]:
        """Harvest URLs using DuckDuckGo Lite endpoint (clean HTML, direct links)."""
        urls = set()
        query = f"filetype:{filetype} site:{self.domain}"
        endpoint = "https://lite.duckduckgo.com/lite/"
        headers = {
            "User-Agent": USER_AGENTS[0],
            "Content-Type": "application/x-www-form-urlencoded",
        }
        data = {"q": query}

        try:
            async with self.session.post(endpoint, data=data, headers=headers) as resp:
                if resp.status == 200:
                    html = await resp.text()
                    matches = re.findall(r'<a[^>]+href=[\"\']([^\"\']+)[\"\'][^>]*class=[\"\']result-link[\"\']', html)
                    for match in matches:
                        decoded = urllib.parse.unquote(match)
                        if f".{filetype}" in decoded.lower() and self.domain in decoded.lower():
                            urls.add(decoded)
                            if len(urls) >= max_results:
                                break
        except Exception as e:
            if console:
                console.print(f"[yellow][!] DuckDuckGo search error: {e}[/yellow]")
        return urls

    async def search_bing(self, filetype: str, max_results: int) -> Set[str]:
        """Harvest URLs using Bing search."""
        urls = set()
        query = f"filetype:{filetype} site:{self.domain}"
        encoded_query = urllib.parse.quote(query)
        headers = {"User-Agent": USER_AGENTS[1]}

        for offset in range(0, max_results, 10):
            url = f"https://www.bing.com/search?q={encoded_query}&first={offset + 1}"
            try:
                async with self.session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        html = await resp.text()
                        found = re.findall(r'<h2><a\s+[^>]*href="([^"]+)"', html)
                        for link in found:
                            if f".{filetype}" in link.lower() and self.domain in link.lower():
                                urls.add(link)
                                if len(urls) >= max_results:
                                    break
                await asyncio.sleep(self.delay)
                if len(urls) >= max_results:
                    break
            except Exception as e:
                if console:
                    console.print(f"[yellow][!] Bing search error: {e}[/yellow]")
                break
        return urls

    async def crawl_target_site(self, filetypes: List[str], max_pages: int = 15) -> Dict[str, Set[str]]:
        """Direct fallback spider: Crawls target website directly if search engines return 0 links or block IP."""
        found_by_type = {ft.lower(): set() for ft in filetypes}
        clean_domain = self.domain.replace("https://", "").replace("http://", "").strip("/")
        start_urls = [f"https://{clean_domain}", f"https://www.{clean_domain}"]
        
        visited = set()
        queue = list(start_urls)
        
        headers = {"User-Agent": USER_AGENTS[0]}
        
        while queue and len(visited) < max_pages:
            curr = queue.pop(0)
            if curr in visited:
                continue
            visited.add(curr)
            
            try:
                async with self.session.get(curr, headers=headers, timeout=aiohttp.ClientTimeout(total=6), ssl=False) as resp:
                    if resp.status != 200 or "text/html" not in resp.headers.get("Content-Type", ""):
                        continue
                    html = await resp.text()
                    
                    # Extract all hrefs
                    raw_links = re.findall(r'href=[\"\']([^\"\'#\s]+)[\"\']', html)
                    for raw in raw_links:
                        absolute = urllib.parse.urljoin(curr, raw)
                        clean = absolute.split("?")[0].split("#")[0]
                        ext = clean.split(".")[-1].lower()
                        
                        if ext in found_by_type and clean_domain in clean:
                            found_by_type[ext].add(absolute)
                        elif clean_domain in absolute and len(queue) < 60:
                            if absolute not in visited and not any(clean.endswith("." + skip) for skip in ["png", "jpg", "jpeg", "css", "js", "svg", "woff", "gif"]):
                                queue.append(absolute)
            except Exception:
                pass
        return found_by_type

    async def harvest_all(self, filetypes: List[str], max_results: int) -> Dict[str, List[str]]:
        results = {}
        for ft in filetypes:
            ft = ft.strip().lower()
            if console:
                console.print(f"[*] Searching for [bold cyan].{ft}[/bold cyan] files across search engines...")

            ddg_task = asyncio.create_task(self.search_duckduckgo(ft, max_results))
            bing_task = asyncio.create_task(self.search_bing(ft, max_results))

            collected = await asyncio.gather(ddg_task, bing_task)
            combined_urls = set().union(*collected)
            results[ft] = list(combined_urls)[:max_results]

            if console:
                console.print(f"[+] Found [bold green]{len(results[ft])}[/bold green] .{ft} links from search engines.")
            await asyncio.sleep(self.delay)

        # Fallback Spider: If search engines found 0 results across all requested types, crawl target directly
        total_found = sum(len(v) for v in results.values())
        if total_found == 0:
            if console:
                console.print(f"[bold yellow][*] Search engines returned 0 results (bot wall or unindexed). Activating direct target crawler for {self.domain}...[/bold yellow]")
            spider_results = await self.crawl_target_site(filetypes, max_pages=20)
            for ft, links in spider_results.items():
                if links:
                    results[ft] = list(links)[:max_results]
                    if console:
                        console.print(f"[+] Direct crawler uncovered [bold green]{len(results[ft])}[/bold green] .{ft} documents directly on target site.")

        return results


class MetadataExtractor:
    """In-memory extraction engine for PDF, Office, and common documents."""

    @staticmethod
    def extract_pdf(file_path: str) -> Dict[str, str]:
        meta = {}
        if not pypdf:
            return meta
        try:
            reader = pypdf.PdfReader(file_path)
            doc_info = reader.metadata
            if doc_info:
                if doc_info.author:
                    meta["author"] = str(doc_info.author).strip()
                if doc_info.creator:
                    meta["creator_tool"] = str(doc_info.creator).strip()
                if doc_info.producer:
                    meta["producer"] = str(doc_info.producer).strip()
                if doc_info.creation_date:
                    meta["creation_date"] = str(doc_info.creation_date)
                if doc_info.modification_date:
                    meta["modification_date"] = str(doc_info.modification_date)
        except Exception:
            pass
        return meta

    @staticmethod
    def extract_office_xml(file_path: str) -> Dict[str, str]:
        """Extracts metadata from DOCX, XLSX, PPTX (OpenXML zip structure)."""
        meta = {}
        try:
            if not zipfile.is_zipfile(file_path):
                return meta

            with zipfile.ZipFile(file_path, "r") as z:
                if "docProps/core.xml" in z.namelist():
                    core_xml = z.read("docProps/core.xml")
                    root = ET.fromstring(core_xml)
                    namespaces = {
                        "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
                        "dc": "http://purl.org/dc/elements/1.1/",
                        "dcterms": "http://purl.org/dc/terms/",
                    }
                    creator = root.find("dc:creator", namespaces)
                    if creator is not None and creator.text:
                        meta["author"] = creator.text.strip()

                    last_modified_by = root.find("cp:lastModifiedBy", namespaces)
                    if last_modified_by is not None and last_modified_by.text:
                        meta["last_modified_by"] = last_modified_by.text.strip()

                    created = root.find("dcterms:created", namespaces)
                    if created is not None and created.text:
                        meta["creation_date"] = created.text.strip()

                if "docProps/app.xml" in z.namelist():
                    app_xml = z.read("docProps/app.xml")
                    root = ET.fromstring(app_xml)
                    ns = {"ns": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"}
                    app = root.find("ns:Application", ns)
                    if app is not None and app.text:
                        meta["creator_tool"] = app.text.strip()
                    company = root.find("ns:Company", ns)
                    if company is not None and company.text:
                        meta["company"] = company.text.strip()
        except Exception:
            pass
        return meta

    @classmethod
    def analyze(cls, file_path: str, url: str) -> DocumentMetadata:
        ext = os.path.splitext(file_path)[1].lower().strip(".")
        filename = os.path.basename(file_path)
        size = os.path.getsize(file_path) if os.path.exists(file_path) else 0

        doc = DocumentMetadata(
            filename=filename,
            file_path=file_path,
            file_type=ext,
            url=url,
            file_size_bytes=size,
        )

        extracted = {}
        if ext == "pdf":
            extracted = cls.extract_pdf(file_path)
        elif ext in ["docx", "xlsx", "pptx"]:
            extracted = cls.extract_office_xml(file_path)

        doc.author = extracted.get("author") or extracted.get("last_modified_by")
        doc.creator_tool = extracted.get("creator_tool")
        doc.producer = extracted.get("producer")
        doc.creation_date = extracted.get("creation_date")
        doc.modification_date = extracted.get("modification_date")
        doc.company = extracted.get("company")
        doc.raw_metadata = extracted

        # Scan for internal path leaks in extracted strings
        for val in extracted.values():
            if any(p in str(val) for p in [":\\", "\\Users\\", "/home/", "/var/", "\\\\"]):
                doc.internal_paths.append(str(val))

        return doc


class AsyncDownloader:
    """Asynchronous, chunk-streaming, collision-safe file downloader."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        save_dir: str,
        semaphore_limit: int = 10,
        timeout_seconds: int = 15,
    ):
        self.session = session
        self.save_dir = save_dir
        self.semaphore = asyncio.Semaphore(semaphore_limit)
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self.total_downloaded_bytes = 0
        self._lock = asyncio.Lock()

    def sanitize_and_hash_filename(self, url: str, original_filename: str) -> str:
        """Prevent path traversal and handle duplicate name collisions."""
        clean_name = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', original_filename)
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
        base, ext = os.path.splitext(clean_name)
        if not ext:
            ext = ".dat"
        return f"{base}_{url_hash}{ext}"

    async def download_file(self, url: str) -> Optional[str]:
        async with self.semaphore:
            try:
                parsed = urllib.parse.urlparse(url)
                raw_filename = os.path.basename(parsed.path) or "document"
                raw_filename = urllib.parse.unquote(raw_filename)
                safe_filename = self.sanitize_and_hash_filename(url, raw_filename)
                dest_path = os.path.join(self.save_dir, safe_filename)

                async with self.session.get(url, timeout=self.timeout, ssl=False) as resp:
                    if resp.status != 200:
                        return None

                    file_bytes = 0
                    with open(dest_path, "wb") as f:
                        async for chunk in resp.content.iter_chunked(1024 * 8):
                            if chunk:
                                f.write(chunk)
                                file_bytes += len(chunk)

                    async with self._lock:
                        self.total_downloaded_bytes += file_bytes

                    return dest_path
            except Exception:
                return None


class MetaHarvesterEngine:
    """Main Orchestrator tying Search, Download, Extraction, and Profiling."""

    def __init__(self, args):
        self.domain = args.domain
        self.local_dir = args.local_dir
        self.filetypes = args.file_types.split(",")
        self.max_results = args.search_max
        self.download_files = args.download_files
        self.output_dir = os.path.abspath(args.save_directory)
        self.proxy = args.proxy
        self.threads = args.number_of_threads
        self.export_json = args.export_json
        self.export_csv = args.export_csv
        self.wordlist_file = args.user_wordlist

    async def run(self):
        # Support direct local directory analysis (offline mode / local lab)
        if self.local_dir:
            if not os.path.exists(self.local_dir):
                if console:
                    console.print(f"[red][-] Directory {self.local_dir} does not exist.[/red]")
                return

            if console:
                console.print(f"[*] Analyzing local document folder: [bold blue]{self.local_dir}[/bold blue]...")

            valid_downloads = []
            for root, _, files in os.walk(self.local_dir):
                for f in files:
                    ext = f.split(".")[-1].lower()
                    if ext in [ft.strip().lower() for ft in self.filetypes]:
                        full_p = os.path.join(root, f)
                        valid_downloads.append((f"local://{f}", full_p))

            self.process_metadata(valid_downloads)
            return

        os.makedirs(self.output_dir, exist_ok=True)

        connector = None
        if self.proxy:
            connector = ProxyConnector.from_url(self.proxy)
            if console:
                console.print(f"[bold magenta][*] Routing traffic via proxy: {self.proxy}[/bold magenta]")

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        client_kwargs = {"connector": connector} if connector else {}
        async with aiohttp.ClientSession(**client_kwargs) as session:
            harvester = SearchHarvester(self.domain, session)
            search_results = await harvester.harvest_all(self.filetypes, self.max_results)

            all_urls = [url for sublist in search_results.values() for url in sublist]
            if console:
                console.print(f"\n[+] Total unique document links discovered: [bold green]{len(all_urls)}[/bold green]")

            if not self.download_files:
                for url in all_urls:
                    print(url)
                return

            downloader = AsyncDownloader(session, self.output_dir, semaphore_limit=self.threads)
            if console:
                console.print(f"[*] Downloading {len(all_urls)} files into: [bold blue]{self.output_dir}[/bold blue]...")

            download_tasks = [downloader.download_file(url) for url in all_urls]
            downloaded_paths = await asyncio.gather(*download_tasks)

            valid_downloads = []
            for url, path in zip(all_urls, downloaded_paths):
                if path and os.path.exists(path):
                    valid_downloads.append((url, path))

            if console:
                console.print(f"[+] Successfully downloaded [bold green]{len(valid_downloads)}[/bold green] documents.")
                console.print(f"[+] Total data transferred: [bold]{downloader.total_downloaded_bytes / (1024*1024):.2f} MB[/bold]\n")

            self.process_metadata(valid_downloads)

    def process_metadata(self, valid_downloads):
        if console:
            console.print("[*] Analyzing metadata & profiling users...")

        analyzed_docs: List[DocumentMetadata] = []
        usernames: Set[str] = set()
        software_set: Set[str] = set()
        internal_paths: Set[str] = set()

        for url, file_path in valid_downloads:
            doc = MetadataExtractor.analyze(file_path, url)
            analyzed_docs.append(doc)

            if doc.author:
                clean_user = re.sub(r'[\r\n\t]', '', doc.author).strip()
                if clean_user and len(clean_user) < 50:
                    usernames.add(clean_user)

            if doc.creator_tool:
                software_set.add(doc.creator_tool)
            if doc.producer:
                software_set.add(doc.producer)
            for p in doc.internal_paths:
                internal_paths.add(p)

        self.display_summary(analyzed_docs, usernames, software_set, internal_paths)
        self.export_data(analyzed_docs, usernames)

    def display_summary(self, docs, usernames, software_set, internal_paths):
        if not console:
            print(f"[+] Discovered Users: {', '.join(usernames)}")
            print(f"[+] Discovered Software: {', '.join(software_set)}")
            return

        user_table = Table(title="[bold green]Harvested Users (Password Spraying Targets)[/bold green]")
        user_table.add_column("Username / Author", style="cyan")
        for user in sorted(usernames):
            user_table.add_row(user)
        if usernames:
            console.print(user_table)

        soft_table = Table(title="[bold yellow]Software & Creator Tools (CVE Hunting)[/bold yellow]")
        soft_table.add_column("Software / Tool", style="magenta")
        for soft in sorted(software_set):
            soft_table.add_row(soft)
        if software_set:
            console.print(soft_table)

        if internal_paths:
            path_table = Table(title="[bold red]Exposed Internal OS / Share Paths[/bold red]")
            path_table.add_column("Internal Path", style="red")
            for p in sorted(internal_paths):
                path_table.add_row(p)
            console.print(path_table)

    def export_data(self, docs: List[DocumentMetadata], usernames: Set[str]):
        if self.wordlist_file and usernames:
            with open(self.wordlist_file, "w", encoding="utf-8") as f:
                for u in sorted(usernames):
                    f.write(f"{u}\n")
            if console:
                console.print(f"[+] Password spray user wordlist saved: [bold green]{self.wordlist_file}[/bold green]")

        if self.export_json:
            with open(self.export_json, "w", encoding="utf-8") as f:
                json.dump([asdict(d) for d in docs], f, indent=4)
            if console:
                console.print(f"[+] Full JSON metadata report saved: [bold green]{self.export_json}[/bold green]")

        if self.export_csv:
            with open(self.export_csv, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Filename", "FileType", "Author", "Software", "Date", "URL"])
                for d in docs:
                    writer.writerow([d.filename, d.file_type, d.author or "", d.creator_tool or d.producer or "", d.creation_date or "", d.url])
            if console:
                console.print(f"[+] CSV summary report saved: [bold green]{self.export_csv}[/bold green]")


ASCII_BANNER = r"""[bold cyan]
  __  __      _        _   _                                _            
 |  \/  | ___| |_ __ _| | | | __ _ _ ____   _____  ___| |_ ___ _ __ 
 | |\/| |/ _ \ __/ _` | |_| |/ _` | '__\ \ / / _ \/ __| __/ _ \ '__|
 | |  | |  __/ || (_| |  _  | (_| | |   \ V /  __/\__ \ ||  __/ |   
 |_|  |_|\___|\__\__,_|_| |_|\__,_|_|    \_/ \___||___/\__\___|_|   [/bold cyan]
[bold green]       Next-Gen Asynchronous Document & Metadata Recon Engine       [/bold green]
[dim]          Developed by Rahat Sahriar Rafi (@rahatsahriarrafi)       [/dim]
"""


def print_banner():
    if console:
        console.print(ASCII_BANNER)
    else:
        plain = r"""
  __  __      _        _   _                                _            
 |  \/  | ___| |_ __ _| | | | __ _ _ ____   _____  ___| |_ ___ _ __ 
 | |\/| |/ _ \ __/ _` | |_| |/ _` | '__\ \ / / _ \/ __| __/ _ \ '__|
 | |  | |  __/ || (_| |  _  | (_| | |   \ V /  __/\__ \ ||  __/ |   
 |_|  |_|\___|\__\__,_|_| |_|\__,_|_|    \_/ \___||___/\__\___|_|   
       Next-Gen Asynchronous Document & Metadata Recon Engine       
          Developed by Rahat Sahriar Rafi (@rahatsahriarrafi)       
"""
        print(plain)


def main():
    print_banner()
    parser = argparse.ArgumentParser(
        description="MetaHarvester - Next-Gen Asynchronous Document & Metadata Recon Engine"
    )
    parser.add_argument("-d", "--domain", dest="domain", default=None, help="Target domain (e.g. example.com)")
    parser.add_argument("--local-dir", dest="local_dir", default=None, help="Analyze metadata from an existing local folder of documents")
    parser.add_argument("-t", "--types", dest="file_types", default="pdf,docx,xlsx,pptx", help="Comma-separated file extensions (default: pdf,docx,xlsx,pptx)")
    parser.add_argument("-l", "--limit", dest="search_max", type=int, default=25, help="Max results to fetch per filetype (default: 25)")
    parser.add_argument("-o", "--output", dest="save_directory", default="./downloads", help="Directory to save downloaded files")
    parser.add_argument("-w", "--download", dest="download_files", action="store_true", help="Download files and extract metadata (otherwise only URLs are printed)")
    parser.add_argument("-r", "--threads", dest="number_of_threads", type=int, default=10, help="Max concurrent async downloads (default: 10)")
    parser.add_argument("--proxy", dest="proxy", default=None, help="Proxy URL for OPSEC (e.g. socks5://127.0.0.1:9050 or http://127.0.0.1:8080)")
    parser.add_argument("--export-json", dest="export_json", default=None, help="Save full structured metadata to JSON file")
    parser.add_argument("--export-csv", dest="export_csv", default=None, help="Save summarized metadata to CSV file")
    parser.add_argument("--user-wordlist", dest="user_wordlist", default=None, help="Save extracted author usernames to wordlist file for password spraying")

    args = parser.parse_args()

    # Validate that at least one target input is specified
    if not args.domain and not args.local_dir:
        parser.print_help()
        print("\n[!] Error: You must specify either a target domain (-d / --domain) or a local folder (--local-dir).")
        sys.exit(1)

    engine = MetaHarvesterEngine(args)
    try:
        asyncio.run(engine.run())
    except KeyboardInterrupt:
        print("\n[-] Scan cancelled by user.")


if __name__ == "__main__":
    main()
