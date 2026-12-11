##!/usr/bin/env python3
"""AI Pulse fetcher — fast, lightweight AI CLI, free tools, MCP, token savers & trends."""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "data.json")


def load_dotenv(path=None):
    """Load KEY=VALUE pairs from .env into os.environ without overriding existing vars."""
    path = path or os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip("\"'").strip()
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


def clean_key(value):
    """Return a usable ASCII key; strip quotes/whitespace and reject empty/placeholder values."""
    value = (value or "").strip().strip("\"'").strip()
    if not value or not value.isascii():
        return ""
    low = value.lower()
    placeholders = (
        "your_", "your-", "changeme", "change-me", "placeholder",
        "example", "test", "xxxx", "api_key_here", "none", "null", "<", ">",
    )
    if any(p in low for p in placeholders):
        return ""
    return value


load_dotenv()

OPENROUTER_KEY = clean_key(os.environ.get("OPENROUTER_API_KEY"))
GITHUB_TOKEN = clean_key(os.environ.get("GITHUB_TOKEN"))
TH = timezone(timedelta(hours=7))

CAT_CLI = "Free AI CLI & Agents"
CAT_MCP = "MCP, Skills & Workflows"
CAT_TOKEN = "Token Saver & Free APIs"
CAT_TREND = "Trends, Releases & Niches"

BLACKLIST_RE = re.compile(
    r"\b(gguf|quantized|exl2|awq|gptq|brain model|wifi|unbricking|vehicles in games|minecraft|wallpaper|nsfw|uncensored)\b",
    re.IGNORECASE,
)

NON_TEXT_MODEL_RE = re.compile(
    r"(lyria|whisper|tts|audio|music|speech|image|vision|embed|toolcall|tool-call|tool_call|guard|moderation|rerank|sdxl|stable-diffusion|flux)",
    re.IGNORECASE,
)

TH_FIXES = (
    ("ตัวแทน AI", "AI Agent"),
    ("ตัวแทน", "Agent"),
    ("ตัวตายAgent", "Subagent"),
    ("เอ็มไอที", "MIT"),
    ("การเข้ารหัส", "เขียนโค้ด"),
    ("พร้อมจ่าย", "Prompt"),
)


def clean_md(text):
    """Flatten markdown release notes: drop headings, images, links and emphasis."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"[`*_>]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def http_get(url, headers=None, timeout=10):
    hdrs = {"User-Agent": "ai-pulse-fetch/3.0"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gh_headers():
    h = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        h["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return h


def infer_badges(item):
    text = f"{item.get('title', '')} {item.get('description', '')} {item.get('source', '')}".lower()
    badges = []
    if any(k in text for k in ["free", "$0.00", "open-source", "open source", "mit", "apache-2.0", "byok", "ollama", "local"]):
        badges.append("FREE/OSS")
    if any(k in text for k in ["cli", "terminal", "tui", "command-line", "command line", "shell"]):
        badges.append("CLI")
    if any(k in text for k in ["mcp", "model context protocol", "skill", "workflow", "subagent"]):
        badges.append("MCP/AGENT")
    if any(k in text for k in ["router", "proxy", "token", "context", "compress", "cache", "quota"]):
        badges.append("TOKEN SAVER")
    if "release" in text or re.search(r"\bv\d+\.\d+", text):
        badges.append("RELEASE")
    return badges[:3]


def fetch_github_tools():
    items = []
    seen = set()
    since_date = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d")
    searches = [
        (CAT_CLI, f"(cli OR terminal OR tui) (coding OR agent OR llm) pushed:>={since_date} stars:>80", 5),
        (CAT_MCP, f"\"mcp server\" pushed:>={since_date} stars:>20", 2),
        (CAT_MCP, f"\"model context protocol\" pushed:>={since_date} stars:>10", 1),
        (CAT_TOKEN, f"(llm router OR api proxy OR token saver OR free api) pushed:>={since_date} stars:>50", 3),
    ]
    for cat, q, limit in searches:
        try:
            params = urllib.parse.urlencode(
                {"q": q, "sort": "stars", "order": "desc", "per_page": limit + 3}
            )
            url = f"https://api.github.com/search/repositories?{params}"
            data = json.loads(http_get(url, headers=gh_headers(), timeout=10).decode("utf-8"))
            count = 0
            for repo in data.get("items", []):
                full_name = repo.get("full_name", "")
                desc = (repo.get("description") or "").strip()
                if not full_name or full_name in seen or BLACKLIST_RE.search(f"{full_name} {desc}"):
                    continue
                seen.add(full_name)
                lic = (repo.get("license") or {}).get("spdx_id") or ""
                lic_str = f" [{lic}]" if lic and lic != "NOASSERTION" else ""
                items.append(
                    {
                        "title": full_name,
                        "description": f"{desc}{lic_str}".strip(),
                        "source": "GitHub",
                        "url": repo.get("html_url", ""),
                        "download_url": f"{repo.get('html_url', '')}/releases",
                        "score": f"★ {repo.get('stargazers_count', 0):,}",
                        "category": cat,
                    }
                )
                count += 1
                if count >= limit:
                    break
        except Exception as e:
            print(f"GitHub error ({cat}): {e}", file=sys.stderr)
    return items


def fetch_core_cli_releases():
    repos = [
        "anomalyco/opencode",
        "openai/codex",
        "QwenLM/qwen-code",
        "block/goose",
        "cline/cline",
        "aider-ai/aider",
    ]
    items = []
    for repo in repos:
        try:
            url = f"https://api.github.com/repos/{repo}/releases/latest"
            rel = json.loads(http_get(url, headers=gh_headers(), timeout=8).decode("utf-8"))
            tag = rel.get("tag_name") or ""
            body = clean_md(rel.get("body") or "")
            if not tag:
                continue
            items.append(
                {
                    "title": f"{repo.split('/')[-1]} {tag}",
                    "description": f"Release {tag}: {body[:220]}",
                    "source": "CLI Release",
                    "url": rel.get("html_url") or f"https://github.com/{repo}/releases",
                    "download_url": rel.get("html_url") or f"https://github.com/{repo}/releases",
                    "score": tag,
                    "category": CAT_TREND,
                }
            )
            if len(items) >= 4:
                break
        except Exception:
            continue
    return items


def fetch_openrouter_free_models(limit=5):
    free_models = []
    cards = []
    try:
        data = json.loads(http_get("https://openrouter.ai/api/v1/models", timeout=10).decode("utf-8"))
        ranked = []
        for m in data.get("data", []):
            mid = m.get("id", "")
            pricing = m.get("pricing") or {}
            try:
                p = float(pricing.get("prompt", -1))
                c = float(pricing.get("completion", -1))
            except (TypeError, ValueError):
                continue
            ctx = m.get("context_length") or 0
            if p == 0 and c == 0 and ctx > 0 and mid and not NON_TEXT_MODEL_RE.search(mid):
                ranked.append((-ctx, mid, m))
        ranked.sort(key=lambda x: x[0])
        free_models = [mid for _, mid, _ in ranked[:4]]

        for _, mid, m in ranked[:limit]:
            name = (m.get("name") or mid).replace(" (free)", "")
            ctx = m.get("context_length") or 0
            desc = re.sub(r"\s+", " ", (m.get("description") or "").strip())
            cards.append(
                {
                    "title": f"{name} [FREE]",
                    "description": f"Context {ctx:,} tokens ($0.00/1M) — {desc[:160]}",
                    "source": "OpenRouter",
                    "url": f"https://openrouter.ai/models/{mid}",
                    "score": f"{ctx // 1024}K ctx",
                    "category": CAT_TOKEN,
                }
            )
    except Exception as e:
        print("OpenRouter error:", e, file=sys.stderr)
    if not free_models:
        free_models = ["openrouter/free"]
    return free_models, cards


def fetch_hn_dev_trends(limit=5):
    items = []
    seen = set()
    params = urllib.parse.urlencode(
        {
            "query": "Show HN CLI OR terminal OR MCP OR coding agent OR token",
            "tags": "story",
            "numericFilters": "points>12",
            "hitsPerPage": 12,
        }
    )
    try:
        data = json.loads(http_get(f"https://hn.algolia.com/api/v1/search_by_date?{params}", timeout=10).decode("utf-8"))
        for hit in data.get("hits", []):
            title = hit.get("title", "")
            oid = hit.get("objectID", "")
            if not title or oid in seen or BLACKLIST_RE.search(title):
                continue
            seen.add(oid)
            items.append(
                {
                    "title": title,
                    "description": f"HN ({hit.get('points', 0)} pts, {hit.get('num_comments', 0)} comments)",
                    "source": "Hacker News",
                    "url": hit.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                    "score": f"▲ {hit.get('points', 0)}",
                    "category": CAT_TREND,
                }
            )
            if len(items) >= limit:
                break
    except Exception as e:
        print("HN error:", e, file=sys.stderr)
    return items


def translate_th_light(text):
    if not text:
        return ""
    try:
        q = urllib.parse.quote(text[:350])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=th&dt=t&q={q}"
        res = json.loads(http_get(url, timeout=5).decode("utf-8"))
        out = "".join(seg[0] for seg in res[0] if seg and seg[0]).strip()
        for bad, good in TH_FIXES:
            out = out.replace(bad, good)
        return out or text
    except Exception:
        return text


def fast_fallback(item):
    desc = (item.get("description") or "").strip()
    if not desc:
        return item.get("title", "")
    # แปลเฉพาะส่วนคำอธิบายสั้นๆ แบบไม่ค้างนาน
    if re.search(r"[A-Za-z]{4,}", desc):
        return translate_th_light(desc[:220])
    return desc[:220]


def openrouter_free_summarize(items, free_models):
    if not items:
        return []
    if not OPENROUTER_KEY or not free_models:
        return [fast_fallback(it) for it in items]

    lines = []
    for idx, it in enumerate(items):
        d = it.get("description", "")
        lines.append(f"{idx}. [{it.get('category','')}] {it['title']} — {d[:200]}")

    prompt = (
        f"Summarize each of the {len(items)} items in 1 short, sharp Thai sentence focusing on painpoint solved "
        "and free/open-source/token-saving value. Keep English terms: CLI, TUI, MCP, Agent, LLM, Token, BYOK, Local, Repo. "
        "Output ONLY numbered lines (0. ... 1. ...).\n\n" + "\n".join(lines)
    )

    for model_id in free_models:
        try:
            payload = {
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 1200,
            }
            req = urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {OPENROUTER_KEY}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode("utf-8"))
            content = (res["choices"][0]["message"]["content"] or "").strip()
            parsed = {}
            for line in content.splitlines():
                m = re.match(r"^\s*(\d+)[\.\)]\s*(.+)$", line.strip())
                if m:
                    parsed[int(m.group(1))] = m.group(2).strip()
            if len(parsed) >= max(1, len(items) // 2):
                return [parsed.get(i) or fast_fallback(items[i]) for i in range(len(items))]
        except Exception as e:
            print(f"OpenRouter summary skip ({model_id}): {e}", file=sys.stderr)
            continue

    return [fast_fallback(it) for it in items]


def main():
    raw = []
    free_models, or_cards = fetch_openrouter_free_models(limit=5)
    raw += fetch_github_tools()
    raw += or_cards
    raw += fetch_core_cli_releases()
    raw += fetch_hn_dev_trends()

    summaries = openrouter_free_summarize(raw, free_models)
    cats = {CAT_CLI: [], CAT_MCP: [], CAT_TOKEN: [], CAT_TREND: []}

    for item, summary in zip(raw, summaries):
        cat = item.pop("category", CAT_CLI)
        item["badges"] = infer_badges(item)
        item.pop("description", None)
        item["summary_th"] = summary
        cats[cat].append(item)

    out = {
        "generated_at": datetime.now(TH).isoformat(),
        "categories": cats,
    }
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"Wrote {DATA_PATH} ({sum(len(v) for v in cats.values())} items)")


if __name__ == "__main__":
    main()
