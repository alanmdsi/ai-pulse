#!/usr/bin/env python3
"""AI Pulse fetcher — pulls AI trends from free APIs, summarizes in Thai via Gemini, saves data.json."""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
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
    ai_pattern = re.compile(
        r"\b(ai|llm|llms|gpt|claude|gemini|agent|agents|cli|coding|code|programming|developer|terminal|mcp|openai|anthropic|deepseek|llama|mistral|copilot|cursor|rag|model|neural)\b",
        re.IGNORECASE,
    )
    try:
        ids = json.loads(http_get(SOURCES["hackernews"]))[:50]
        for i in ids:
            if len(items) >= limit:
                break
            try:
                story = json.loads(
                    http_get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json")
                )
            except Exception:
                continue
            if not story or story.get("type") != "story":
                continue
            title = story.get("title", "")
            if not ai_pattern.search(title):
                continue
            items.append(
                {
                    "title": title,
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


def fetch_github(per_category=3):
    items = []
    since = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%d")
    queries = {
        "CLI/Coding": f'(ai cli OR "coding agent") pushed:>{since}',
        "AI Agent": f'("ai agent" OR workflow OR orchestra) pushed:>{since}',
        "Game/App": f'("web game" OR "ai app") pushed:>{since}',
    }
    for cat, q in queries.items():
        try:
            params = urllib.parse.urlencode(
                {"q": q, "sort": "stars", "order": "desc", "per_page": per_category}
            )
            url = f"https://api.github.com/search/repositories?{params}"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "ai-pulse-fetch/1.0",
                    "Accept": "application/vnd.github+json",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            for repo in data.get("items", []):
                items.append(
                    {
                        "title": repo.get("full_name", ""),
                        "description": repo.get("description") or "",
                        "source": "GitHub",
                        "url": repo.get("html_url", ""),
                        "score": repo.get("stargazers_count", 0),
                        "category": cat,
                    }
                )
        except Exception as e:
            print(f"GitHub error ({cat}):", e, file=sys.stderr)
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


def gemini_summarize(title, source, description=""):
    if not GEMINI_KEY:
        return description[:140] if description else f"{title} ({source})"
    context = f"{title}"
    if description:
        context += f" — {description}"
    prompt = (
        "สรุปโปรเจกต์/ข่าวนี้เป็นภาษาไทยสั้นๆ 1-2 ประโยค โดยอธิบายให้ชัดเจนว่า "
        "'เอาไว้ทำอะไร และช่วยลดเวลาหรือสร้างโอกาสทำเงินได้อย่างไร' "
        "(ห้ามใช้คำขึ้นต้นหรือข้อความ template ซ้ำๆ เช่น 'เทรนด์ล่าสุด'):\n"
        + context
        + f" (แหล่งที่มา: {source})"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 220, "temperature": 0.5},
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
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
        return description[:140] if description else f"{title} ({source})"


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
        cat = item.pop("category", None) or categorize(item["title"])
        desc = item.pop("description", "")
        item["summary_th"] = gemini_summarize(item["title"], item["source"], desc)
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
