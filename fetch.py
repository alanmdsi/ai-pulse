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
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TH = timezone(timedelta(hours=7))

SOURCES = {
    "hackernews": "https://hacker-news.firebaseio.com/v0/topstories.json",
    "huggingface": "https://huggingface.co/api/models?sort=trendingScore&direction=-1&limit=8",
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


def fetch_hf(limit=8):
    items = []
    try:
        models = json.loads(http_get(SOURCES["huggingface"]))[:limit]
        for m in models:
            model_id = m.get("modelId", "")
            pipeline = m.get("pipeline_tag") or ""
            tags = [t for t in (m.get("tags") or []) if not t.startswith(("license:", "arxiv:", "region:"))][:5]
            downloads = m.get("downloads", 0) or 0
            parts = []
            if pipeline:
                parts.append(f"Task: {pipeline}")
            if tags:
                parts.append(f"Tags: {', '.join(tags)}")
            if downloads:
                parts.append(f"Downloads: {downloads:,}")
            items.append(
                {
                    "title": model_id,
                    "description": " | ".join(parts),
                    "source": "Hugging Face",
                    "url": f"https://huggingface.co/{model_id}",
                    "download_url": f"https://huggingface.co/{model_id}/tree/main",
                    "score": downloads or m.get("likes", 0),
                }
            )
    except Exception as e:
        print("HF error:", e, file=sys.stderr)
    return items


def fetch_github(per_category=3):
    items = []
    queries = {
        "CLI/Coding": "ai cli coding stars:>50",
        "AI Agent": "ai agent stars:>50",
        "Game/App": "ai game app stars:>50",
    }
    for cat, q in queries.items():
        try:
            params = urllib.parse.urlencode(
                {"q": q, "sort": "updated", "order": "desc", "per_page": per_category}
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
                        "download_url": f"{repo.get('html_url', '')}/releases" if repo.get("html_url") else "",
                        "score": repo.get("stargazers_count", 0),
                        "category": cat,
                    }
                )
        except Exception as e:
            print(f"GitHub error ({cat}):", e, file=sys.stderr)
    return items


def fetch_openrouter(limit=4):
    items = []
    try:
        data = json.loads(http_get("https://openrouter.ai/api/v1/models"))
        models = []
        for m in data.get("data", []):
            mid = m.get("id", "")
            pricing = m.get("pricing") or {}
            try:
                p = float(pricing.get("prompt", -1))
                c = float(pricing.get("completion", -1))
            except (TypeError, ValueError):
                continue
            ctx = m.get("context_length") or 0
            if p < 0 or c < 0 or ctx <= 0:
                continue
            models.append((p + c, -ctx, m, p, c))
        models.sort(key=lambda x: (x[0], x[1]))
        for _, _, m, p, c in models[:limit]:
            mid = m.get("id", "")
            name = m.get("name") or mid
            ctx = m.get("context_length") or 0
            price_str = "FREE" if (p == 0 and c == 0) else f"${p * 1e6:.2f}/1M"
            desc = (m.get("description") or "").strip().replace("\n", " ")
            items.append(
                {
                    "title": f"{name} ({price_str})",
                    "description": f"Context {ctx:,} tokens, prompt ${p * 1e6:.2f}/1M, completion ${c * 1e6:.2f}/1M — {desc[:180]}",
                    "source": "OpenRouter",
                    "url": f"https://openrouter.ai/models/{mid}",
                    "score": ctx,
                    "category": "Token Saver & Monetize",
                }
            )
    except Exception as e:
        print("OpenRouter error:", e, file=sys.stderr)
    return items


def fetch_monetize(limit=4):
    items = []
    try:
        url = "https://hn.algolia.com/api/v1/search_by_date?query=Show%20HN%20AI%20revenue%20OR%20MRR%20OR%20SaaS&tags=story&numericFilters=points>15&hitsPerPage=6"
        data = json.loads(http_get(url))
        for hit in data.get("hits", [])[:limit]:
            oid = hit.get("objectID", "")
            items.append(
                {
                    "title": hit.get("title", ""),
                    "source": "HN Indie",
                    "url": hit.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                    "score": hit.get("points", 0),
                    "category": "Token Saver & Monetize",
                }
            )
    except Exception as e:
        print("Monetize HN error:", e, file=sys.stderr)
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


TH_FIXES = (
    ("กอดหน้า", "Hugging Face"),
    ("หม้อแปลงประโยค", "Sentence-Transformers"),
    ("Transformersไฟฟ้า", "Transformers"),
    ("หม้อแปลง", "Transformers"),
    ("ตัวแทน AI", "AI Agent"),
    ("ตัวแทน", "Agent"),
    ("การเข้ารหัส", "เขียนโค้ด"),
    ("เซฟเทนเซอร์", "safetensors"),
    ("ตัวป้องกัน", "safetensors"),
    ("ข่าวแฮ็กเกอร์", "Hacker News"),
    ("พร้อมจ่าย", "Prompt"),
    ("พร้อมรับเงิน", "Prompt"),
    ("รูปภาพข้อความเป็นข้อความ", "Image-Text-to-Text"),
)


def google_translate_th(text):
    if not text:
        return ""
    try:
        q = urllib.parse.quote(text[:500])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=th&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "ai-pulse-fetch/1.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read().decode("utf-8"))
        translated = "".join(seg[0] for seg in res[0] if seg and seg[0]).strip()
        for bad, good in TH_FIXES:
            translated = translated.replace(bad, good)
        return translated or text
    except Exception as e:
        print(f"Translate fallback error: {e}", file=sys.stderr)
        return text


def fallback_summary(item):
    source = item.get("source", "")
    desc = item.get("description", "")
    if source in ("Hacker News", "HN Indie") and not desc:
        return f"{item['title']} ({source})"
    if source == "OpenRouter" and " — " in desc:
        meta, body = desc.split(" — ", 1)
        return f"{meta} | {google_translate_th(body)}"
    if source == "Hugging Face" and desc:
        return desc
    raw_text = desc[:180] if desc else f"{item['title']} ({source})"
    return google_translate_th(raw_text)


def discover_gemini_model(api_key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    req = urllib.request.Request(url, headers={"User-Agent": "ai-pulse-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    excluded = ("-pro", "-lite", "embedding", "vision", "tts", "image")
    candidates = []
    for m in data.get("models", []):
        name = m.get("name", "").removeprefix("models/")
        low = name.lower()
        if (
            "generateContent" in m.get("supportedGenerationMethods", [])
            and "flash" in low
            and not any(ex in low for ex in excluded)
        ):
            candidates.append(name)
    for pref in ("gemini-2.5-flash", "gemini-flash-latest"):
        if pref in candidates:
            return pref
    if candidates:
        return candidates[0]
    raise RuntimeError("No flash model supporting generateContent found")


def gemini_summarize_batch(items):
    if not items:
        return []
    if not GEMINI_KEY:
        print("Gemini error: GEMINI_API_KEY is not set", file=sys.stderr)
        return [fallback_summary(it) for it in items]

    entries = []
    for idx, it in enumerate(items):
        desc = it.get("description", "")
        line = f"{idx}. {it['title']} (Source: {it['source']})"
        if desc:
            line += f" — {desc[:300]}"
        entries.append(line)

    prompt = (
        f"Summarize each of the {len(items)} items below into 1-2 crisp, natural Thai sentences. "
        "Explain what the tool/model does and its practical, coding, or money-making value. "
        "Strictly keep proper nouns and technical terms in English "
        "(Hugging Face, Transformers, CLI, Agent, LLM, Token, Repo, Workflow, OpenAI, Claude, Gemini). "
        "Output ONLY a numbered list matching the exact input numbers (0. ... 1. ... etc.), one item per line.\n\n"
        + "\n".join(entries)
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    data = json.dumps(payload).encode("utf-8")
    try:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
            "?key=" + GEMINI_KEY
        )
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read().decode("utf-8"))
        text = res["candidates"][0]["content"]["parts"][0]["text"].strip()
        parsed = {}
        for line in text.splitlines():
            m = re.match(r"^\s*(\d+)[\.\)]\s*(.+)$", line.strip())
            if m:
                parsed[int(m.group(1))] = m.group(2).strip()
        if not parsed:
            raise ValueError(f"Parsed 0/{len(items)} lines. Raw: {text[:300]}")
        return [parsed.get(i) or fallback_summary(items[i]) for i in range(len(items))]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"Gemini API HTTP error {e.code}: {body}", file=sys.stderr)
    except Exception as e:
        print(f"Gemini error: {e}", file=sys.stderr)
    return [fallback_summary(it) for it in items]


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
    raw += fetch_openrouter()
    raw += fetch_monetize()

    summaries = gemini_summarize_batch(raw)
    cats = {"CLI/Coding": [], "AI Agent": [], "Game/App": [], "Token Saver & Monetize": []}
    for item, summary in zip(raw, summaries):
        cat = item.pop("category", None) or categorize(item["title"])
        item.pop("description", None)
        item["summary_th"] = summary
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
