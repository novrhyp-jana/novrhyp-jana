import os
import datetime
import requests
from PIL import Image, ImageFilter, ImageEnhance

USERNAME = os.getenv("GITHUB_USERNAME", "novrhyp-jana")
TOKEN = os.getenv("GITHUB_TOKEN", "")
PORTRAIT_PATH = "assets/portrait.png"

# Metallic Blood Red & Pitch Black Palette
BG_DARK = "#08080A"
CARD_BG = "#0E0E12"
BORDER = "#26262C"
SILVER = "#E4E4E7"
GUNMETAL = "#71717A"
BLOOD_BRIGHT = "#FF1E38"
BLOOD_MID = "#B91C1C"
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
        "total_days": len(days),
        "best_count": best_day["contributionCount"],
        "best_date": best_day["date"],
        "longest_streak": longest,
        "current_streak": current,
        "avg_active": avg_active,
        "monthly": sorted_months,
    }


def generate_halftone_svg_elements(image_path, x_offset=24, y_offset=54, cols=64, rows=68, spacing=4.35):
    if not os.path.exists(image_path):
        return f'<text x="{x_offset + 55}" y="{y_offset + 150}" fill="{GUNMETAL}" font-family="monospace" font-size="13">[ portrait.png not found ]</text>'

    raw = Image.open(image_path).convert("RGBA")
    w, h = raw.size

    # Tighter crop focused on head, sunglasses, and upper shoulders (reduces white shirt dominance)
    crop_h = int(h * 0.78)
    crop_w = int(crop_h * (cols / rows))
    if crop_w > w:
        crop_w = w
        crop_h = int(crop_w * (rows / cols))
    left = max(0, (w - crop_w) // 2)
    cropped = raw.crop((left, 0, left + crop_w, min(h, crop_h)))

    # Keep alpha mask so background stays pure pitch black
    alpha_small = cropped.split()[3].resize((cols, rows), Image.Resampling.LANCZOS)
    alpha_px = alpha_small.load()

    # Composite onto pitch black
    bg = Image.new("RGBA", cropped.size, (8, 8, 10, 255))
    rgb = Image.alpha_composite(bg, cropped).convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(1.25)

    # Edge map for hair curls, sunglasses rim, beard, and lapels
    gray = rgb.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.GaussianBlur(radius=0.6))
    edges_small = edges.resize((cols, rows), Image.Resampling.LANCZOS)
    edge_px = edges_small.load()

    rgb_small = rgb.resize((cols, rows), Image.Resampling.LANCZOS)
    pixels = rgb_small.load()

    # Group dots into 8 horizontal bands for smooth top-to-bottom materialize animation
    bands = [[] for _ in range(8)]

    for r in range(rows):
        band_idx = min(7, int((r / rows) * 8))
        for c in range(cols):
            if alpha_px[c, r] < 45:
                continue

            red, green, blue = pixels[c, r]
            lum = (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0
            redness = max(0.0, (red - max(green, blue)) / 255.0)
            edge = edge_px[c, r] / 255.0

            # Gamma lift pulls face/hair/suit out of shadows while compressing blown-out white shirt
            lifted = (lum ** 0.52) * 0.85
            detail = min(1.0, lifted + edge * 0.48 + redness * 0.65)

            if detail < 0.14:
                continue

            radius = round(min(2.05, max(0.65, detail * 1.95)), 2)
            cx = round(x_offset + c * spacing, 1)
            cy = round(y_offset + r * spacing, 1)

            # Metallic Blood Red & Brushed Silver Color Grading
            if redness > 0.14:
                color = BLOOD_BRIGHT if (red > 125 or edge > 0.25) else BLOOD_MID
                opacity = round(min(1.0, 0.68 + redness * 1.1), 2)
            elif edge > 0.30 and lum < 0.72:
                # Highlight hair curls, sunglasses frame, and suit lapels in bright silver/red steel
                color = "#F4F4F5" if lum > 0.22 else "#FF4D62"
                opacity = 0.90
            elif lum > 0.78:
                # Tone down white shirt slightly so it complements instead of overpowering the face
                color = "#D4D4D8"
                opacity = 0.78
                radius = round(min(radius, 1.55), 2)
            elif detail > 0.42:
                color = "#A1A1AA"
                opacity = 0.76
            else:
                color = "#52525B"
                opacity = 0.58

            bands[band_idx].append(
                f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}" fill-opacity="{opacity}"/>'
            )

    svg_groups = []
    for i, dots in enumerate(bands):
        if dots:
            svg_groups.append(f'<g class="band b{i}">' + "".join(dots) + "</g>")
    return "\n    ".join(svg_groups)


def build_contributions_svg(weeks, total_contributions):
    width, height = 900, 215
    cell = 12
    gap = 3.2
    start_x = 46
    start_y = 64

    max_c = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=1) or 1

    cells_svg = []
    month_labels = []
    seen_months = set()

    for w_idx, week in enumerate(weeks[-52:]):
        x = start_x + w_idx * (cell + gap)
        wave_grp = min(7, w_idx // 7)
        for day in week["contributionDays"]:
            y = start_y + day["weekday"] * (cell + gap)
            cnt = day["contributionCount"]
            if cnt == 0:
                lvl = 0
            else:
                ratio = cnt / max_c
                lvl = 1 if ratio <= 0.25 else 2 if ratio <= 0.5 else 3 if ratio <= 0.75 else 4

            cls = f"cell w{wave_grp}" + (" hot" if lvl >= 3 else "")
            glow = ' filter="url(#redGlow)"' if lvl == 4 else ""
            cells_svg.append(
                f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{HEAT_COLORS[lvl]}"{glow}/>'
            )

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
  <style>
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes fadeIn {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
    @keyframes pulseRed {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.55; }} }}
    @keyframes linePulse {{ 0%, 100% {{ opacity: 0.85; }} 50% {{ opacity: 0.35; }} }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .topLine {{ animation: linePulse 3.2s ease-in-out infinite; }}
    .cell {{ opacity: 0; animation: fadeIn 0.45s ease forwards; }}
    .w0 {{ animation-delay: 0.05s; }} .w1 {{ animation-delay: 0.14s; }}
    .w2 {{ animation-delay: 0.23s; }} .w3 {{ animation-delay: 0.32s; }}
    .w4 {{ animation-delay: 0.41s; }} .w5 {{ animation-delay: 0.50s; }}
    .w6 {{ animation-delay: 0.59s; }} .w7 {{ animation-delay: 0.68s; }}
    .hot {{ animation: fadeIn 0.45s ease forwards, pulseRed 2.4s ease-in-out 1.2s infinite; }}
  </style>
  <defs>
    <linearGradient id="metalRed" x1="0" y1="0" x2="900" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2B0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#2B0000"/>
    </linearGradient>
    <filter id="redGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" rx="12" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.2"/>
  <rect class="topLine" x="0" y="0" width="{width}" height="2.5" rx="1" fill="url(#metalRed)"/>

  <!-- Terminal Header -->
  <circle cx="22" cy="22" r="5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="38" cy="22" r="5" fill="#52525B"/>
  <circle cx="54" cy="22" r="5" fill="#27272A"/>
  <text x="450" y="26" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="12.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>./contributions.sh <tspan class="cursor" fill="{BLOOD_BRIGHT}">█</tspan>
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
    width, height = 900, 415
    portrait_dots = generate_halftone_svg_elements(PORTRAIT_PATH)

    # Animated Monthly Bar Chart (anchored cleanly to baseline)
    bars_svg = []
    chart_x, chart_y, chart_w, chart_h = 358, 252, 505, 92
    chart_bottom = chart_y + chart_h
    monthly = metrics["monthly"]
    max_m = max((v for _, v in monthly), default=1) or 1
    bar_w = 24
    bar_gap = (chart_w - len(monthly) * bar_w) / max(1, len(monthly) - 1) if len(monthly) > 1 else 10

    for i, (ym, val) in enumerate(monthly):
        bx = chart_x + i * (bar_w + bar_gap)
        bh = max(4, int((val / max_m) * chart_h))
        m_lbl = datetime.datetime.strptime(ym, "%Y-%m").strftime("%b")
        is_peak = val == max_m and val > 0
        fill = "url(#barRedPeak)" if is_peak else "url(#barRed)"
        glow = ' filter="url(#redGlow)"' if is_peak else ""
        delay = round(0.15 + i * 0.06, 2)
        bars_svg.append(
            f'<g transform="translate({bx:.1f}, {chart_bottom})">'
            f'<rect class="bar" style="animation-delay: {delay}s" x="0" y="{-bh}" width="{bar_w}" height="{bh}" rx="3" fill="{fill}"{glow}/>'
            f'</g>'
            f'<text x="{bx + bar_w / 2:.1f}" y="{chart_bottom + 16}" text-anchor="middle" fill="{GUNMETAL}" font-family="monospace" font-size="9.5">{m_lbl}</text>'
        )

    best_short = metrics["best_date"][5:] if len(metrics["best_date"]) >= 10 else metrics["best_date"]

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes scanMove {{
      0% {{ transform: translateY(48px); opacity: 0; }}
      10% {{ opacity: 0.9; }}
      90% {{ opacity: 0.9; }}
      100% {{ transform: translateY(350px); opacity: 0; }}
    }}
    @keyframes bandIn {{
      from {{ opacity: 0; transform: translateY(-3px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes growBar {{
      from {{ transform: scaleY(0); }}
      to {{ transform: scaleY(1); }}
    }}
    @keyframes statIn {{
      from {{ opacity: 0; transform: translateY(6px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes radarPulse {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.35; transform: scale(0.8); }}
    }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .scanline {{ animation: scanMove 3.8s cubic-bezier(0.4, 0, 0.2, 1) infinite; }}
    .band {{ opacity: 0; animation: bandIn 0.45s ease-out forwards; }}
    .b0 {{ animation-delay: 0.05s; }} .b1 {{ animation-delay: 0.13s; }}
    .b2 {{ animation-delay: 0.21s; }} .b3 {{ animation-delay: 0.29s; }}
    .b4 {{ animation-delay: 0.37s; }} .b5 {{ animation-delay: 0.45s; }}
    .b6 {{ animation-delay: 0.53s; }} .b7 {{ animation-delay: 0.61s; }}
    .bar {{ transform: scaleY(0); animation: growBar 0.7s cubic-bezier(0.22, 1, 0.36, 1) forwards; }}
    .stat {{ opacity: 0; animation: statIn 0.5s ease-out forwards; }}
    .s1 {{ animation-delay: 0.2s; }} .s2 {{ animation-delay: 0.35s; }}
    .s3 {{ animation-delay: 0.5s; }} .s4 {{ animation-delay: 0.65s; }}
    .liveDot {{ animation: blink 1.4s ease-in-out infinite; }}
  </style>
  <defs>
    <linearGradient id="metalRed2" x1="0" y1="0" x2="900" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2B0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#2B0000"/>
    </linearGradient>
    <linearGradient id="silverText" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#A1A1AA"/>
    </linearGradient>
    <linearGradient id="barRed" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#DC2626"/>
      <stop offset="100%" stop-color="#450A0A"/>
    </linearGradient>
    <linearGradient id="barRedPeak" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FF3B52"/>
      <stop offset="100%" stop-color="#991B1B"/>
    </linearGradient>
    <linearGradient id="laserGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="portraitClip">
      <rect x="17" y="45" width="308" height="318" rx="6"/>
    </clipPath>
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
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>whoami <tspan class="cursor" fill="{BLOOD_BRIGHT}">█</tspan>
  </text>

  <!-- Left Panel: Animated Halftone Portrait -->
  <rect x="16" y="44" width="310" height="354" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  <g clip-path="url(#portraitClip)">
    {portrait_dots}
    <!-- Sweeping Crimson Laser Scanline -->
    <g class="scanline">
      <rect x="17" y="0" width="308" height="18" fill="url(#laserGrad)"/>
      <line x1="17" y1="9" x2="325" y2="9" stroke="{BLOOD_BRIGHT}" stroke-width="1.2" stroke-opacity="0.9"/>
    </g>
  </g>

  <!-- Corner Brackets for Tactical HUD Feel -->
  <path d="M24 62 V52 H34 M318 62 V52 H308 M24 348 V358 H34 M318 348 V358 H308" stroke="{BLOOD_BRIGHT}" stroke-width="1.2" stroke-opacity="0.65" fill="none"/>

  <line x1="30" y1="368" x2="312" y2="368" stroke="{BORDER}" stroke-width="1"/>
  <text x="171" y="387" text-anchor="middle" fill="{GUNMETAL}" font-family="monospace" font-size="10.5">
    <tspan class="liveDot" fill="{BLOOD_BRIGHT}">●</tspan> JANARTHANAN  |  AI • CYBERSEC • SYSTEMS
  </text>

  <!-- Right Panel: Stats Grid -->
  <rect x="342" y="44" width="542" height="162" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  <line x1="613" y1="58" x2="613" y2="192" stroke="{BORDER}" stroke-width="1"/>
  <line x1="358" y1="125" x2="868" y2="125" stroke="{BORDER}" stroke-width="1"/>

  <!-- Stat 1 -->
  <g class="stat s1">
    <text x="366" y="74" fill="{GUNMETAL}" font-family="monospace" font-size="11">CURRENT STREAK</text>
    <text x="366" y="108" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="28" font-weight="bold" filter="url(#redGlow)">{metrics['current_streak']}</text>
    <text x="430" y="108" fill="{GUNMETAL}" font-family="monospace" font-size="12">days</text>
  </g>

  <!-- Stat 2 -->
  <g class="stat s2">
    <text x="632" y="74" fill="{GUNMETAL}" font-family="monospace" font-size="11">LONGEST STREAK</text>
    <text x="632" y="108" fill="url(#silverText)" font-family="monospace" font-size="28" font-weight="bold">{metrics['longest_streak']}</text>
    <text x="696" y="108" fill="{GUNMETAL}" font-family="monospace" font-size="12">days</text>
  </g>

  <!-- Stat 3 -->
  <g class="stat s3">
    <text x="366" y="150" fill="{GUNMETAL}" font-family="monospace" font-size="11">ACTIVE DAYS / AVG</text>
    <text x="366" y="182" fill="url(#silverText)" font-family="monospace" font-size="24" font-weight="bold">{metrics['active_days']}</text>
    <text x="430" y="182" fill="{GUNMETAL}" font-family="monospace" font-size="12">({metrics['avg_active']}/day)</text>
  </g>

  <!-- Stat 4 -->
  <g class="stat s4">
    <text x="632" y="150" fill="{GUNMETAL}" font-family="monospace" font-size="11">BEST DAY  |  REPOS</text>
    <text x="632" y="182" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="24" font-weight="bold">{metrics['best_count']}</text>
    <text x="688" y="182" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">({best_short}) · {repos} repos · {stars}★</text>
  </g>

  <!-- Right Bottom Panel: Monthly Activity Bar Chart -->
  <rect x="342" y="218" width="542" height="180" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1"/>
  <text x="358" y="238" fill="{GUNMETAL}" font-family="monospace" font-size="11">MONTHLY COMMIT VELOCITY (12M)</text>
  <text x="868" y="238" text-anchor="end" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="10.5">
    <tspan class="liveDot">● </tspan>LIVE SYNC
  </text>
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

    print(f"Generated animated SVGs for {USERNAME}: {total} contributions, {metrics['current_streak']}d streak.")


if __name__ == "__main__":
    main()
