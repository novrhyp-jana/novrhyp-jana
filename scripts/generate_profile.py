import os
import io
import base64
import datetime
import requests
from PIL import Image, ImageEnhance

USERNAME = os.getenv("GITHUB_USERNAME", "novrhyp-jana")
TOKEN = os.getenv("GITHUB_TOKEN", "")
PORTRAIT_PATH = "assets/portrait.png"

# Metallic Blood Red & Pitch Black Palette
BG_DARK = "#08080A"
CARD_BG = "#0E0E12"
BORDER = "#27272E"
SILVER = "#F4F4F5"
MUTED = "#A1A1AA"
GUNMETAL = "#71717A"
BLOOD_BRIGHT = "#FF1E38"
HEAT_COLORS = ["#16161C", "#450A0A", "#7F1D1D", "#C81E2E", "#FF1E38"]


def fetch_github_stats(username, token):
    query = """
    query($username: String!) {
      user(login: $username) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                weekday
              }
            }
          }
        }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
          totalCount
          nodes {
            stargazerCount
          }
        }
        followers {
          totalCount
        }
      }
    }
    """
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.post(
        "https://api.github.com/graphql",
        json={"query": query, "variables": {"username": username}},
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "errors" in data:
        raise RuntimeError(f"GraphQL Error: {data['errors']}")
    return data["data"]["user"]


def compute_metrics(weeks):
    days = [d for w in weeks for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])

    total = sum(d["contributionCount"] for d in days)
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    best_day = max(days, key=lambda d: d["contributionCount"]) if days else {"contributionCount": 0, "date": "N/A"}

    longest = 0
    temp = 0
    for d in days:
        if d["contributionCount"] > 0:
            temp += 1
            longest = max(longest, temp)
        else:
            temp = 0

    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        idx -= 1

    avg_active = round(total / active_days, 1) if active_days > 0 else 0.0

    monthly = {}
    for d in days:
        ym = d["date"][:7]
        monthly[ym] = monthly.get(ym, 0) + d["contributionCount"]
    sorted_months = sorted(monthly.items())[-12:]

    return {
        "total": total,
        "active_days": active_days,
        "best_count": best_day["contributionCount"],
        "best_date": best_day["date"],
        "longest_streak": longest,
        "current_streak": current,
        "avg_active": avg_active,
        "monthly": sorted_months,
    }


def process_cyber_portrait(image_path, target_w=350, target_h=420):
    if not os.path.exists(image_path):
        return None

    raw = Image.open(image_path).convert("RGBA")
    w, h = raw.size

    target_ratio = target_w / target_h
    crop_h = int(h * 0.84)
    crop_w = int(crop_h * target_ratio)
    if crop_w > w:
        crop_w = w
        crop_h = int(crop_w / target_ratio)
    left = max(0, (w - crop_w) // 2)
    cropped = raw.crop((left, 0, left + crop_w, min(h, crop_h)))

    bg = Image.new("RGBA", cropped.size, (12, 10, 14, 255))
    img = Image.alpha_composite(bg, cropped).convert("RGB")
    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)

    img = ImageEnhance.Contrast(img).enhance(1.22)
    img = ImageEnhance.Sharpness(img).enhance(1.35)
    img = ImageEnhance.Color(img).enhance(1.15)

    px = img.load()
    for y in range(target_h):
        fade = 1.0
        if y > target_h - 75:
            fade = max(0.0, (target_h - y) / 75.0)
        scan = 0.88 if (y % 4 == 0) else 1.0
        mult = fade * scan
        for x in range(target_w):
            r, g, b = px[x, y]
            if r > g + 22:
                r = min(255, int(r * 1.16))
                g = int(g * 0.84)
                b = int(b * 0.86)
            else:
                r = int(r * 0.96)
                g = int(g * 0.95)
                b = int(b * 0.98)
            px[x, y] = (
                int(14 + (r - 14) * mult) if fade < 1.0 else int(r * scan),
                int(14 + (g - 14) * mult) if fade < 1.0 else int(g * scan),
                int(18 + (b - 18) * mult) if fade < 1.0 else int(b * scan),
            )

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def build_whoami_svg(metrics, stars, repos):
    width, height = 840, 500
    portrait_b64 = process_cyber_portrait(PORTRAIT_PATH, 350, 420)
    if portrait_b64:
        portrait_el = f'<image href="data:image/jpeg;base64,{portrait_b64}" x="20" y="54" width="350" height="420" preserveAspectRatio="xMidYMid slice"/>'
    else:
        portrait_el = f'<text x="195" y="260" text-anchor="middle" fill="{GUNMETAL}" font-family="monospace" font-size="14">[ portrait.png not found ]</text>'

    best_short = metrics["best_date"][5:] if len(metrics["best_date"]) >= 10 else metrics["best_date"]

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes scanMove {{
      0% {{ transform: translateY(54px); opacity: 0; }}
      10% {{ opacity: 0.9; }}
      90% {{ opacity: 0.9; }}
      100% {{ transform: translateY(465px); opacity: 0; }}
    }}
    @keyframes statIn {{
      from {{ opacity: 0; transform: translateY(8px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes linePulse {{ 0%, 100% {{ opacity: 0.95; }} 50% {{ opacity: 0.4; }} }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .liveDot {{ animation: blink 1.4s ease-in-out infinite; }}
    .topLine {{ animation: linePulse 3s ease-in-out infinite; }}
    .scanline {{ animation: scanMove 4s cubic-bezier(0.4, 0, 0.2, 1) infinite; }}
    .stat {{ opacity: 0; animation: statIn 0.55s ease-out forwards; }}
    .s1 {{ animation-delay: 0.15s; }} .s2 {{ animation-delay: 0.28s; }}
    .s3 {{ animation-delay: 0.41s;
