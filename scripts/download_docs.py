"""Download the public AdTech documentation used as the knowledge base.

Writes documents into data/raw/ and a manifest at data/manifest.json that
records title, citation URL, doc type and licence note for every source.
Re-runnable: existing files are skipped unless --force is passed.
"""
import argparse
import json
import logging
import sys
import time
from dataclasses import asdict, dataclass
from typing import Optional

import requests
from bs4 import BeautifulSoup, Comment

from app.config import get_settings
from app.logging_config import setup_logging

logger = logging.getLogger("download_docs")

USER_AGENT = "Mozilla/5.0 (compatible; AdOpsAgentLearningProject/0.1; personal use)"
REQUEST_DELAY_SECONDS = 1.5
MIN_BYTES = 3000  # smaller than this is almost certainly an error/consent page


@dataclass(frozen=True)
class Source:
    file_name: str
    title: str
    url: str                      # the URL we cite to the user
    doc_type: str                 # "html" | "txt" | "pdf"
    publisher: str
    license_note: str
    download_url: Optional[str] = None   # differs from `url` for raw files
    manual: bool = False                 # True = you download it by hand


GAM = "Google Ad Manager Help"
GOOGLE_NOTE = "(c) Google. Personal learning use only; not redistributed."

SOURCES: list[Source] = [
    Source("gam_vast_error_codes.html", "Understand VAST error codes",
           "https://support.google.com/admanager/answer/4442429?hl=en", "html", GAM, GOOGLE_NOTE),
    Source("ima_html5_aderror.html", "IMA SDK for HTML5: AdError reference",
           "https://developers.google.com/interactive-media-ads/docs/sdks/html5/client-side/reference/namespace/google.ima.AdError",
           "html", "Google for Developers", "CC BY 4.0"),
    Source("gam_report_vast_errors.html", "Report on VAST errors",
           "https://support.google.com/admanager/answer/9023950?hl=en", "html", GAM, GOOGLE_NOTE),
    Source("gam_troubleshoot_line_item_delivery.html", "Troubleshoot Ad Manager line item delivery",
           "https://support.google.com/admanager/answer/7066157?hl=en", "html", GAM, GOOGLE_NOTE),
    Source("gam_inspect_instream_delivery.html", "Inspect in-stream video and audio ad delivery",
           "https://support.google.com/admanager/answer/7122776?hl=en", "html", GAM, GOOGLE_NOTE),
    Source("gam_troubleshoot_unfilled_impressions.html", "Troubleshoot unfilled impressions in Ad Manager",
           "https://support.google.com/admanager/answer/1739296?hl=en", "html", GAM, GOOGLE_NOTE),
    Source("prebid_common_issues.html", "Common Issues with Prebid.js",
           "https://docs.prebid.org/dev-docs/common-issues.html", "html", "Prebid.org", "Apache 2.0"),
    Source("prebid_troubleshooting_guide.html", "Prebid.js Troubleshooting Guide",
           "https://docs.prebid.org/troubleshooting/troubleshooting-guide.html", "html", "Prebid.org", "Apache 2.0"),
    Source("brightcove_ads_troubleshooting_checklist.html", "Advertising troubleshooting checklist",
           "https://player.support.brightcove.com/troubleshooting/advertising-troubleshooting-checklist.html",
           "html", "Brightcove Player Support", "(c) Brightcove. Personal learning use only; not redistributed."),
    Source("iab_vast_ctv_addendum_2024.md", "VAST CTV Addendum 2024",
           "https://github.com/InteractiveAdvertisingBureau/VAST/blob/master/VAST%20CTV%20Addendum%202024.md",
           "txt", "IAB Tech Lab", "See licence section inside the document.",
           download_url="https://raw.githubusercontent.com/InteractiveAdvertisingBureau/VAST/master/VAST%20CTV%20Addendum%202024.md"),
    Source("iab_vast_4.2.pdf", "VAST 4.2 specification",
           "https://iabtechlab.com/specifications-guidelines/vast/", "pdf", "IAB Tech Lab",
           "CC BY-NC-ND 4.0 per the document; non-commercial use, no redistribution.", manual=True),
]


def clean_html(content: bytes) -> bytes:
    soup = BeautifulSoup(content, "lxml")
    for script in soup.find_all("script"):
        script.decompose()
    for comment in soup.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()
    return soup.encode("utf-8")


def download(source: Source, session: requests.Session, dest_dir, force: bool) -> str:
    dest = dest_dir / source.file_name
    if dest.exists() and not force:
        return "skipped (already exists)"
    resp = session.get(source.download_url or source.url, timeout=30)
    resp.raise_for_status()
    if len(resp.content) < MIN_BYTES:
        raise ValueError(f"suspiciously small response ({len(resp.content)} bytes)")
    dest.write_bytes(clean_html(resp.content) if source.doc_type == "html" else resp.content)
    return f"downloaded ({len(resp.content) / 1024:.0f} KB)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="re-download existing files")
    args = parser.parse_args()

    setup_logging()
    settings = get_settings()
    raw_dir = settings.raw_data_dir
    manifest_path = raw_dir.parent / "manifest.json"

    failures = 0
    with requests.Session() as session:
        session.headers.update({"User-Agent": USER_AGENT})
        for source in SOURCES:
            if source.manual:
                present = (raw_dir / source.file_name).exists()
                logger.info("%-48s %s", source.file_name,
                            "present (manual file)" if present else "MISSING - download it by hand")
                failures += 0 if present else 1
                continue
            try:
                result = download(source, session, raw_dir, args.force)
                logger.info("%-48s %s", source.file_name, result)
            except (requests.RequestException, ValueError) as exc:
                failures += 1
                logger.error("%-48s FAILED: %s", source.file_name, exc)
            time.sleep(REQUEST_DELAY_SECONDS)

    manifest_path.write_text(json.dumps([asdict(s) for s in SOURCES], indent=2), encoding="utf-8")
    logger.info("Manifest written: %s (%d sources)", manifest_path, len(SOURCES))
    if failures:
        logger.warning("%d source(s) need attention", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())