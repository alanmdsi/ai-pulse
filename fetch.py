#!/usr/bin/env python3
"""AI Pulse fetcher — pulls AI trends from free APIs, summarizes in Thai via Gemini, saves data.json."""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
TH = timezone(timedelta(hours=7))

SOURCES = {
    "hackernews": "https://hacker-news.firebaseio.com/v0/topstories.json",
    "huggingface": "https://huggingface.co/api/models?sort=downloads&direction=-1&limit=12",
    "github_trending": "https://github-trending-api.now.sh/repositories",
}


def http_get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-pulse-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_hn(limit=6):
    items = []
    try:
        ids = json.loads(http_get(SOURCES["hackernews"]))[:limit]
        for i in ids:
            try:
                story = json.loads(
                    http_get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json")
                )
            except Exception:
                continue
            if not story or story.get("type") != "story":
                continue
            items.append(
                {
                    "title": story.get("title", ""),
                    "source": "Hacker News",
                    "url": story.get("url") or f"https://news.ycombinator.com/item?id={i}",
                    "score": story.get("score", 0),
                }
            )
    except Exception as e:
        print("HN error:", e, file=sys.stderr)
    return items


def fetch_hf(limit=6):
    items = []
    try:
        models = json.loads(http_get(SOURCES["huggingface"]))[:limit]
        for m in models:
            items.append(
                {
                    "title": m.get("modelId", ""),
                    "source": "Hugging Face",
                    "url": f"https://huggingface.co/{m.get('modelId','')}",
                    "score": m.get("downloads", 0) or m.get("likes", 0),
                }
            )
    except Exception as e:
        print("HF error:", e, file=sys.stderr)
    return items


def fetch_github(limit=6):
    items = []
    try:
        repos = json.loads(http_get(SOURCES["github_trending"]))[:limit]
        for r in repos:
            items.append(
                {
                    "title": r.get("name", ""),
                    "source": "GitHub Trending",
                    "url": r.get("url", ""),
                    "score": r.get("stars", 0),
                }
            )
    except Exception as e:
        print("GitHub error:", e, file=sys.stderr)
    return items


MOCK = {
    "CLI/Coding": [
        {
            "title": " ripgrep — ค้นหาข้อความเร็วระดับเครื่อง",
            "source": "GitHub Trending",
            "url": "https://github.com/BurntSushi/ripgrep",
            "score": 45000,
            "summary_th": "เครื่องมือค้นหาข้อความในไดเรกทอรีที่เร็วมาก เหมาะสำหรับนักพัฒนาที่ต้องการหาโค้ดหรือล็อกอย่างรวดเร็ว",
        }
    ],
    "AI Agent": [
        {
            "title": " AutoGPT — เอเจนต์ AI อัตโนมัติ",
            "source": "GitHub Trending",
            "url": "https://github.com/Significant-Gravitas/AutoGPT",
            "score": 160000,
            "summary_th": "เอเจนต์ AI ที่วางแผนและดำเนินงานหลายขั้นตอนได้ด้วยตนเอง เหมาะสำหรับงานวิจัยและเขียนโค้ดอัตโนมัติ",
        }
    ],
    "Game/App": [
        {
            "title": " Stable Diffusion WebUI — วาดภาพด้วย AI",
            "source": "Hugging Face",
            "url": "https://huggingface.co/spaces",
            "score": 90000,
            "summary_th": "เว็บอินเทอร์เฟซสำหรับสร้างภาพจากข้อความ usando โมเดล Stable Diffusion เล่นได้บนมือถือและเดสก์ท็อป",
        }
    ],
}


def gemini_summarize(title, source):
    if not GEMINI_KEY:
        return f"เทรนด์ {source} ล่าสุด: {title} — น่าจับตามองสำหรับนักพัฒนาและผู้สนใจ AI"
    prompt = (
        "สรุปข้อความต่อไปนี้เป็นภาษาไทย ไม่เกิน 2 บรรทัด กระชับ เป็นมิตร: "
        + title
        + " (แหล่งที่มา: " + source + ")"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 120, "temperature": 0.4},
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"
        "?key=" + GEMINI_KEY
    )
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8"))
        return res["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        print("Gemini error:", e, file=sys.stderr)
        return f"เทรนด์ {source} ล่าสุด: {title} — น่าจับตามองสำหรับนักพัฒนาและผู้สนใจ AI"


def categorize(title):
    t = title.lower()
    if any(k in t for k in ["agent", "autogpt", "auto", "workflow", "autonomous"]):
        return "AI Agent"
    if any(k in t for k in ["game", "app", "diffusion", "image", "video", "space"]):
        return "Game/App"
    return "CLI/Coding"


def main():
    raw = []
    raw += fetch_hn()
    raw += fetch_hf()
    raw += fetch_github()

    cats = {"CLI/Coding": [], "AI Agent": [], "Game/App": []}
    for item in raw:
        cat = categorize(item["title"])
        item["summary_th"] = gemini_summarize(item["title"], item["source"])
        cats[cat].append(item)

    # Fallback to mock if nothing fetched
    if not any(cats.values()):
        print("No live data — using mock data.", file=sys.stderr)
        cats = {
            k: [dict(v) for v in vs]
            for k, vs in MOCK.items()
        }

    out = {
        "generated_at": datetime.now(TH).isoformat(),
        "categories": cats,
    }
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("Wrote", DATA_PATH)


if __name__ == "__main__":
    main()
