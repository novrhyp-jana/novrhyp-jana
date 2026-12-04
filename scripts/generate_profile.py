import os
import datetime
import requests
from PIL import Image

USERNAME = os.getenv("GITHUB_USERNAME", "novrhyp-jana")
TOKEN = os.getenv("GITHUB_TOKEN", "")
PORTRAIT_PATH = "assets/portrait.png"

# Metallic Blood Red & Pitch Black Palette
BG_DARK = "#09090B"
CARD_BG = "#0F0F13"
BORDER = "#27272A"
SILVER = "#E4E4E7"
GUNMETAL = "#71717A"
BLOOD_BRIGHT = "#FF1E38"
BLOOD_MID = "#B91C1C"
BLOOD_DARK = "#450A0A"
HEAT_COLORS = ["#16161C", "#450A0A", "#7F1D1D", "#B91C1C", "#EF4444"]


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

    # Longest streak
    longest = 0
    temp = 0
    for d in days:
        if d["contributionCount"] > 0:
            temp += 1
            longest = max(longest, temp)
        else:
            temp = 0

    # Current streak (grace for today if 0 so far)
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        current += 1
        idx -= 1

    avg_active = round(total / active_days, 1) if active_days > 0 else 0.0

    # Monthly totals (last 12 months)
    monthly = {}
    for d in days:
        ym = d["date"][:7]
        monthly[ym] = monthly.get(ym, 0) + d["contributionCount"]
    sorted_months = sorted(monthly.items())[-12:]

    return {
        "total": total,
        "active_days": active_days,
        "total_days": len(days),
        "best_count": best_day["contributionCount"],
        "best_date": best_day["date"],
        "longest_streak": longest,
        "current_streak": current,
        "avg_active": avg_active,
        "monthly": sorted_months,
    }


def generate_halftone_svg_elements(image_path, x_offset=22, y_offset=58, cols=44, rows=48, spacing=6.4):
    if not os.path.exists(image_path):
        return f'<text x="{x_offset + 70}" y="{y_offset + 140}" fill="{GUNMETAL}" font-family="monospace" font-size="13">[ portrait.png not found ]</text>'

    img = Image.open(image_path).convert("RGBA")
    # Composite transparent cutout onto pitch black
    bg = Image.new("RGBA", img.size, (9, 9, 11, 255))
    img = Image.alpha_composite(bg, img).convert("RGB")

    # Center-crop to match grid aspect ratio
    target_ratio = cols / rows
    w, h = img.size
    current_ratio = w / h
    if current_ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = 0  # Keep top of head intact
        img = img.crop((0, top, w, min(h, top + new_h)))

    img = img.resize((cols, rows), Image.Resampling.LANCZOS)
    pixels = img.load()

    dots = []
    for r in range(rows):
        for c in range(cols):
            red, green, blue = pixels[c, r]
            lum = (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
            redness = (red - max(green, blue)) / 255.0

            if lum < 0.08 and redness < 0.12:
                continue

            # Boost dot radius for visibility
            radius = round(min(2.7, max(0.75, (lum * 2.4) + (max(0, redness) * 1.4))), 2)
            cx = round(x_offset + c * spacing, 1)
            cy = round(y_offset + r * spacing, 1)

            # Color mapping: keep natural crimson rim light bright red, rest metallic silver/steel
            if redness > 0.18:
                color = BLOOD_BRIGHT if red > 140 else BLOOD_MID
                opacity = round(min(1.0, 0.55 + redness * 1.2), 2)
            elif lum > 0.65:
                color = "#F4F4F5"
                opacity = 0.92
            elif lum > 0.35:
                color = "#A1A1AA"
                opacity = 0.78
            else:
                color = "#52525B"
                opacity = 0.55

            dots.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}" fill-opacity="{opacity}"/>')
    return "\n    ".join(dots)


def build_contributions_svg(weeks, total_contributions):
    width, height = 900, 215
    cell = 12
    gap = 3.2
    start_x = 46
    start_y = 64

    # Find max for dynamic scaling
    max_c = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=1) or 1

    cells_svg = []
    month_labels = []
    seen_months = set()

    for w_idx, week in enumerate(weeks[-52:]):
        x = start_x + w_idx * (cell + gap)
        for day in week["contributionDays"]:
            y = start_y + day["weekday"] * (cell + gap)
            cnt = day["contributionCount"]
            if cnt == 0:
                lvl = 0
            else:
                ratio = cnt / max_c
                lvl = 1 if ratio <= 0.25 else 2 if ratio <= 0.5 else 3 if ratio <= 0.75 else 4

            glow = ' filter="url(#redGlow)"' if lvl == 4 else ""
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{HEAT_COLORS[lvl]}"{glow}/>'
            )

            # Month label on first week of month
            ym = day["date"][:7]
            if day["weekday"] == 0 and ym not in seen_months:
                seen_months.add(ym)
                m_name = datetime.datetime.strptime(ym, "%Y-%m").strftime("%b")
                month_labels.append(
                    f'<text x="{x:.1f}" y="{start_y - 10}" fill="{GUNMETAL}" font-family="monospace" font-size="10">{m_name}</text>'
                )

    day_labels = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    day_svg = [
        f'<text x="16" y="{start_y + idx * (cell + gap) + 9:.1f}" fill="{GUNMETAL}" font-family="monospace" font-size="10">{lbl}</text>'
        for idx, lbl in day_labels
    ]

    legend_x = width - 175
    legend_svg = [f'<text x="{legend_x - 32}" y="193" fill="{GUNMETAL}" font-family="monospace" font-size="10">Less</text>']
    for i, col in enumerate(HEAT_COLORS):
        legend_svg.append(
            f'<rect x="{legend_x + i * 16}" y="183" width="11" height="11" rx="2" fill="{col}"/>'
        )
    legend_svg.append(f'<text x="{legend_x + 86}" y="193" fill="{GUNMETAL}" font-family="monospace" font-size="10">More</text>')

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="metalRed" x1="0" y1="0" x2="900" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#3F0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#3F0000"/>
    </linearGradient>
    <filter id="redGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" rx="12" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.2"/>
  <rect x="0" y="0" width="{width}" height="2.5" rx="1" fill="url(#metalRed)"/>

  <!-- Terminal Header -->
  <circle cx="22" cy="22" r="5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="38" cy="22" r="5" fill="#52525B"/>
  <circle cx="54" cy="22" r="5" fill="#27272A"/>
  <text x="450" y="26" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="12.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>./contributions.sh
  </text>

  {"".join(month_labels)}
  {"".join(day_svg)}
  {"".join(cells_svg)}

  <text x="46" y="193" fill="{SILVER}" font-family="monospace" font-size="11.5">
    <tspan fill="{BLOOD_BRIGHT}" font-weight="bold">{total_contributions:,}</tspan> contributions in the last year
  </text>
  {"".join(legend_svg)}
</svg>"""


def build_whoami_svg(metrics, stars, repos, followers):
    width, height = 900, 410
    portrait_dots = generate_halftone_svg_elements(PORTRAIT_PATH)

    # Monthly bar chart (right bottom panel)
    bars_svg = []
    chart_x, chart_y, chart_w, chart_h = 358, 250, 505, 92
    monthly = metrics["monthly"]
    max_m = max((v for _, v in monthly), default=1) or 1
    bar_w = 24
    bar_gap = (chart_w - len(monthly) * bar_w) / max(1, len(monthly) - 1) if len(monthly) > 1 else 10

    for i, (ym, val) in enumerate(monthly):
        bx = chart_x + i * (bar_w + bar_gap)
        bh = max(4, int((val / max_m) * chart_h))
        by = chart_y + chart_h - bh
        m_lbl = datetime.datetime.strptime(ym, "%Y-%m").strftime("%b")
        is_peak = val == max_m and val > 0
        fill = BLOOD_BRIGHT if is_peak else BLOOD_MID
        glow = ' filter="url(#redGlow)"' if is_peak else ""
        bars_svg.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh}" rx="3" fill="{fill}"{glow}/>'
            f'<text x="{bx + bar_w / 2:.1f}" y="{chart_y + chart_h + 16}" text-anchor="middle" fill="{GUNMETAL}" font-family="monospace" font-size="9.5">{m_lbl}</text>'
        )

    best_short = metrics["best_date"][5:] if len(metrics["best_date"]) >= 10 else metrics["best_date"]

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="metalRed2" x1="0" y1="0" x2="900" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#3F0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#3F0000"/>
    </linearGradient>
    <linearGradient id="silverText" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#A1A1AA"/>
    </linearGradient>
    <filter id="redGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" rx="12" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.2"/>
  <rect x="0" y="0" width="{width}" height="2.5" rx="1" fill="url(#metalRed2)"/>

  <!-- Terminal Header -->
  <circle cx="22" cy="22" r="5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="38" cy="22" r="5" fill="#52525B"/>
  <circle cx="54" cy="22" r="5" fill="#27272A"/>
  <text x="450" y="26" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="12.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>whoami
  </text>

  <!-- Left Panel: Halftone Portrait -->
  <rect x="16" y="44" width="310" height="350" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  {portrait_dots}
  <line x1="30" y1="364" x2="312" y2="364" stroke="{BORDER}" stroke-width="1"/>
  <text x="171" y="383" text-anchor="middle" fill="{GUNMETAL}" font-family="monospace" font-size="10.5">
    <tspan fill="{BLOOD_BRIGHT}">●</tspan> JANARTHANAN  |  AI • CYBERSEC • SYSTEMS
  </text>

  <!-- Right Panel: Stats Grid -->
  <rect x="342" y="44" width="542" height="162" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  <line x1="613" y1="58" x2="613" y2="192" stroke="{BORDER}" stroke-width="1"/>
  <line x1="358" y1="125" x2="868" y2="125" stroke="{BORDER}" stroke-width="1"/>

  <!-- Stat 1: Current Streak -->
  <text x="366" y="74" fill="{GUNMETAL}" font-family="monospace" font-size="11">CURRENT STREAK</text>
  <text x="366" y="108" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="28" font-weight="bold" filter="url(#redGlow)">{metrics['current_streak']}</text>
  <text x="430" y="108" fill="{GUNMETAL}" font-family="monospace" font-size="12">days</text>

  <!-- Stat 2: Longest Streak -->
  <text x="632" y="74" fill="{GUNMETAL}" font-family="monospace" font-size="11">LONGEST STREAK</text>
  <text x="632" y="108" fill="url(#silverText)" font-family="monospace" font-size="28" font-weight="bold">{metrics['longest_streak']}</text>
  <text x="696" y="108" fill="{GUNMETAL}" font-family="monospace" font-size="12">days</text>

  <!-- Stat 3: Active Days & Avg -->
  <text x="366" y="150" fill="{GUNMETAL}" font-family="monospace" font-size="11">ACTIVE DAYS / AVG</text>
  <text x="366" y="182" fill="url(#silverText)" font-family="monospace" font-size="24" font-weight="bold">{metrics['active_days']}</text>
  <text x="430" y="182" fill="{GUNMETAL}" font-family="monospace" font-size="12">({metrics['avg_active']}/day)</text>

  <!-- Stat 4: Best Day & Stars -->
  <text x="632" y="150" fill="{GUNMETAL}" font-family="monospace" font-size="11">BEST DAY  |  REPOS</text>
  <text x="632" y="182" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="24" font-weight="bold">{metrics['best_count']}</text>
  <text x="688" y="182" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">({best_short}) · {repos} repos · {stars}★</text>

  <!-- Right Bottom Panel: Monthly Activity Bar Chart -->
  <rect x="342" y="218" width="542" height="176" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  <text x="358" y="238" fill="{GUNMETAL}" font-family="monospace" font-size="11">MONTHLY COMMIT VELOCITY (12M)</text>
  <text x="868" y="238" text-anchor="end" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="10.5">LIVE SYNC</text>
  {"".join(bars_svg)}
</svg>"""


def main():
    os.makedirs("assets", exist_ok=True)
    user = fetch_github_stats(USERNAME, TOKEN)
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    total = cal["totalContributions"]

    repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    followers = user["followers"]["totalCount"]

    metrics = compute_metrics(weeks)

    with open("assets/contributions.svg", "w", encoding="utf-8") as f:
        f.write(build_contributions_svg(weeks, total))

    with open("assets/whoami.svg", "w", encoding="utf-8") as f:
        f.write(build_whoami_svg(metrics, stars, repos, followers))

    print(f"Generated SVGs for {USERNAME}: {total} contributions, {metrics['current_streak']}d streak.")


if __name__ == "__main__":
    main()
