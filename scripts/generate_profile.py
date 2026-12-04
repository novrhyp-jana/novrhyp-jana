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
    .s3 {{ animation-delay: 0.41s; }} .s4 {{ animation-delay: 0.54s; }}
  </style>
  <defs>
    <linearGradient id="metalRed" x1="0" y1="0" x2="{width}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2B0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#2B0000"/>
    </linearGradient>
    <linearGradient id="silverGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#9CA3AF"/>
    </linearGradient>
    <linearGradient id="laserGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="{BLOOD_BRIGHT}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="portraitClip">
      <rect x="20" y="54" width="350" height="420" rx="8"/>
    </clipPath>
    <filter id="redGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.6" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" rx="14" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.3"/>
  <rect class="topLine" x="0" y="0" width="{width}" height="3" rx="1.5" fill="url(#metalRed)"/>

  <circle cx="24" cy="26" r="5.5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="42" cy="26" r="5.5" fill="#52525B"/>
  <circle cx="60" cy="26" r="5.5" fill="#27272A"/>
  <text x="{width // 2}" y="30" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="13.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>neofetch --whoami <tspan class="cursor" fill="{BLOOD_BRIGHT}">█</tspan>
  </text>

  <rect x="20" y="54" width="350" height="420" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.2"/>
  <g clip-path="url(#portraitClip)">
    {portrait_el}
    <g class="scanline">
      <rect x="20" y="0" width="350" height="22" fill="url(#laserGrad)"/>
      <line x1="20" y1="11" x2="370" y2="11" stroke="{BLOOD_BRIGHT}" stroke-width="1.4" stroke-opacity="0.9"/>
    </g>
  </g>
  <path d="M30 74 V64 H40 M360 74 V64 H350 M30 454 V464 H40 M360 454 V464 H350" stroke="{BLOOD_BRIGHT}" stroke-width="1.5" stroke-opacity="0.8" fill="none"/>
  <text x="195" y="458" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="11.5" font-weight="bold">
    <tspan class="liveDot" fill="{BLOOD_BRIGHT}">●</tspan> ONLINE  |  ROOT@KALI
  </text>

  <rect x="390" y="54" width="430" height="218" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.2"/>
  <text x="414" y="96" fill="url(#silverGrad)" font-family="monospace" font-size="28" font-weight="bold" letter-spacing="1.5">JANARTHANAN</text>
  <text x="414" y="120" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="12.5" font-weight="bold">AI SYSTEMS  •  CYBERSECURITY  •  FULL-STACK</text>
  <line x1="414" y1="136" x2="796" y2="136" stroke="{BORDER}" stroke-width="1"/>

  <text x="414" y="162" fill="{GUNMETAL}" font-family="monospace" font-size="12.5"><tspan fill="{BLOOD_BRIGHT}" font-weight="bold">OS      </tspan> Kali Linux / Windows 11</text>
  <text x="414" y="186" fill="{GUNMETAL}" font-family="monospace" font-size="12.5"><tspan fill="{BLOOD_BRIGHT}" font-weight="bold">BASE    </tspan> Chennai, India (IST)</text>
  <text x="414" y="210" fill="{GUNMETAL}" font-family="monospace" font-size="12.5"><tspan fill="{BLOOD_BRIGHT}" font-weight="bold">FOCUS   </tspan> Local LLMs, Forensics &amp; Apps</text>
  <text x="414" y="234" fill="{GUNMETAL}" font-family="monospace" font-size="12.5"><tspan fill="{BLOOD_BRIGHT}" font-weight="bold">ARSENAL </tspan> Python, Java, PyTorch, Flutter</text>
  <text x="414" y="258" fill="{GUNMETAL}" font-family="monospace" font-size="12.5"><tspan fill="{BLOOD_BRIGHT}" font-weight="bold">STATUS  </tspan> <tspan fill="{SILVER}">Building quietly, shipping fast</tspan></text>

  <rect x="390" y="288" width="430" height="186" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.2"/>
  <line x1="605" y1="304" x2="605" y2="458" stroke="{BORDER}" stroke-width="1"/>
  <line x1="406" y1="381" x2="804" y2="381" stroke="{BORDER}" stroke-width="1"/>

  <g class="stat s1">
    <text x="414" y="318" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">CURRENT STREAK</text>
    <text x="414" y="360" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="34" font-weight="bold" filter="url(#redGlow)">{metrics['current_streak']}</text>
    <text x="488" y="360" fill="{MUTED}" font-family="monospace" font-size="13">days</text>
  </g>

  <g class="stat s2">
    <text x="624" y="318" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">LONGEST STREAK</text>
    <text x="624" y="360" fill="url(#silverGrad)" font-family="monospace" font-size="34" font-weight="bold">{metrics['longest_streak']}</text>
    <text x="698" y="360" fill="{MUTED}" font-family="monospace" font-size="13">days</text>
  </g>

  <g class="stat s3">
    <text x="414" y="408" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">ACTIVE DAYS / AVG</text>
    <text x="414" y="450" fill="url(#silverGrad)" font-family="monospace" font-size="30" font-weight="bold">{metrics['active_days']}</text>
    <text x="488" y="450" fill="{MUTED}" font-family="monospace" font-size="12.5">({metrics['avg_active']}/day)</text>
  </g>

  <g class="stat s4">
    <text x="624" y="408" fill="{GUNMETAL}" font-family="monospace" font-size="11.5">BEST DAY  |  REPOS</text>
    <text x="624" y="450" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="30" font-weight="bold">{metrics['best_count']}</text>
    <text x="684" y="450" fill="{MUTED}" font-family="monospace" font-size="12">({best_short}) · {repos}r · {stars}★</text>
  </g>
</svg>"""


def build_contributions_svg(weeks, metrics, total_contributions):
    width, height = 840, 425
    cell = 11.4
    gap = 3.0
    start_x = 50
    start_y = 76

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
                    f'<text x="{x:.1f}" y="{start_y - 10}" fill="{GUNMETAL}" font-family="monospace" font-size="11">{m_name}</text>'
                )

    day_labels = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    day_svg = [
        f'<text x="18" y="{start_y + idx * (cell + gap) + 9:.1f}" fill="{GUNMETAL}" font-family="monospace" font-size="11">{lbl}</text>'
        for idx, lbl in day_labels
    ]

    legend_x = width - 170
    legend_svg = [f'<text x="{legend_x - 36}" y="200" fill="{GUNMETAL}" font-family="monospace" font-size="11">Less</text>']
    for i, col in enumerate(HEAT_COLORS):
        legend_svg.append(
            f'<rect x="{legend_x + i * 16}" y="190" width="11" height="11" rx="2" fill="{col}"/>'
        )
    legend_svg.append(f'<text x="{legend_x + 86}" y="200" fill="{GUNMETAL}" font-family="monospace" font-size="11">More</text>')

    bars_svg = []
    chart_x, chart_y, chart_w, chart_h = 42, 260, 756, 118
    chart_bottom = chart_y + chart_h
    monthly = metrics["monthly"]
    max_m = max((v for _, v in monthly), default=1) or 1
    bar_w = 36
    bar_gap = (chart_w - len(monthly) * bar_w) / max(1, len(monthly) - 1) if len(monthly) > 1 else 14

    for i, (ym, val) in enumerate(monthly):
        bx = chart_x + i * (bar_w + bar_gap)
        bh = max(5, int((val / max_m) * chart_h))
        m_lbl = datetime.datetime.strptime(ym, "%Y-%m").strftime("%b")
        is_peak = val == max_m and val > 0
        fill = "url(#barRedPeak)" if is_peak else "url(#barRed)"
        glow = ' filter="url(#redGlow)"' if is_peak else ""
        delay = round(0.12 + i * 0.05, 2)
        val_txt = f'<text x="{bx + bar_w / 2:.1f}" y="{chart_bottom - bh - 6}" text-anchor="middle" fill="{SILVER if is_peak else GUNMETAL}" font-family="monospace" font-size="10">{val}</text>' if val > 0 else ""
        bars_svg.append(
            f'<g transform="translate({bx:.1f}, {chart_bottom})">'
            f'<rect class="bar" style="animation-delay: {delay}s" x="0" y="{-bh}" width="{bar_w}" height="{bh}" rx="4" fill="{fill}"{glow}/>'
            f'</g>'
            f'{val_txt}'
            f'<text x="{bx + bar_w / 2:.1f}" y="{chart_bottom + 20}" text-anchor="middle" fill="{MUTED}" font-family="monospace" font-size="11">{m_lbl}</text>'
        )

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes fadeIn {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
    @keyframes pulseRed {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.55; }} }}
    @keyframes growBar {{ from {{ transform: scaleY(0); }} to {{ transform: scaleY(1); }} }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .liveDot {{ animation: blink 1.4s ease-in-out infinite; }}
    .cell {{ opacity: 0; animation: fadeIn 0.45s ease forwards; }}
    .w0 {{ animation-delay: 0.05s; }} .w1 {{ animation-delay: 0.12s; }}
    .w2 {{ animation-delay: 0.19s; }} .w3 {{ animation-delay: 0.26s; }}
    .w4 {{ animation-delay: 0.33s; }} .w5 {{ animation-delay: 0.40s; }}
    .w6 {{ animation-delay: 0.47s; }} .w7 {{ animation-delay: 0.54s; }}
    .hot {{ animation: fadeIn 0.45s ease forwards, pulseRed 2.4s ease-in-out 1s infinite; }}
    .bar {{ transform: scaleY(0); animation: growBar 0.7s cubic-bezier(0.22, 1, 0.36, 1) forwards; }}
  </style>
  <defs>
    <linearGradient id="metalRed2" x1="0" y1="0" x2="{width}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2B0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#2B0000"/>
    </linearGradient>
    <linearGradient id="barRed" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#DC2626"/>
      <stop offset="100%" stop-color="#450A0A"/>
    </linearGradient>
    <linearGradient id="barRedPeak" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FF3B52"/>
      <stop offset="100%" stop-color="#991B1B"/>
    </linearGradient>
    <filter id="redGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>

  <rect width="{width}" height="{height}" rx="14" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.3"/>
  <rect x="0" y="0" width="{width}" height="3" rx="1.5" fill="url(#metalRed2)"/>

  <circle cx="24" cy="26" r="5.5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="42" cy="26" r="5.5" fill="#52525B"/>
  <circle cx="60" cy="26" r="5.5" fill="#27272A"/>
  <text x="{width // 2}" y="30" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="13.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>./contributions.sh --telemetry <tspan class="cursor" fill="{BLOOD_BRIGHT}">█</tspan>
  </text>

  {"".join(month_labels)}
  {"".join(day_svg)}
  {"".join(cells_svg)}

  <text x="50" y="200" fill="{SILVER}" font-family="monospace" font-size="12.5">
    <tspan fill="{BLOOD_BRIGHT}" font-weight="bold">{total_contributions:,}</tspan> contributions in the last year
  </text>
  {"".join(legend_svg)}

  <line x1="24" y1="222" x2="816" y2="222" stroke="{BORDER}" stroke-width="1"/>

  <text x="42" y="246" fill="{MUTED}" font-family="monospace" font-size="12" font-weight="bold">MONTHLY COMMIT VELOCITY (12M)</text>
  <text x="798" y="246" text-anchor="end" fill="{BLOOD_BRIGHT}" font-family="monospace" font-size="11.5" font-weight="bold">
    <tspan class="liveDot">● </tspan>LIVE SYNC
  </text>
  {"".join(bars_svg)}
</svg>"""


def build_projects_svg():
    width, height = 840, 340
    projects = [
        {
            "name": "IVM // IMAGE FORENSICS",
            "status": "ACTIVE",
            "desc": "Local AI image authenticity &amp; metadata forensics engine.",
            "sub": "ExifTool + Error Level Analysis + Qwen3-VL via Ollama",
            "tags": ["PYTHON", "QWEN-VL", "FORENSICS"],
        },
        {
            "name": "GEODISCOVER",
            "status": "SHIPPED",
            "desc": "Geospatial urban green-space &amp; nature-spotting app.",
            "sub": "GeoImpathon 1.0 Hackathon Team Lead Submission",
            "tags": ["JAVA", "MAPLIBRE", "POSTGRESQL"],
        },
        {
            "name": "MICROFUZZER",
            "status": "SHIPPED",
            "desc": "Standalone syntax-fixing &amp; fuzzing desktop engine.",
            "sub": "Spring Boot + H2 compiled into native Windows binary",
            "tags": ["JAVA", "SPRING BOOT", "SECURITY"],
        },
        {
            "name": "NEPTUNE &amp; PLUTO",
            "status": "R&amp;D",
            "desc": "Local multi-model AI pipelines running on consumer GPUs.",
            "sub": "Experimenting with Gemma, Llama &amp; Qwen architectures",
            "tags": ["PYTORCH", "LLMS", "LOCAL AI"],
        },
    ]

    cards = []
    coords = [(24, 62), (430, 62), (24, 196), (430, 196)]
    for idx, (proj, (cx, cy)) in enumerate(zip(projects, coords)):
        tag_svg = []
        tx = cx + 18
        for t in proj["tags"]:
            tw = len(t) * 7.2 + 16
            tag_svg.append(
                f'<rect x="{tx}" y="{cy + 88}" width="{tw:.0f}" height="22" rx="4" fill="#18181D" stroke="#3F151A" stroke-width="1"/>'
                f'<text x="{tx + tw / 2:.1f}" y="{cy + 103}" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="10">{t}</text>'
            )
            tx += tw + 8

        status_col = BLOOD_BRIGHT if proj["status"] in ("ACTIVE", "R&amp;D") else "#A1A1AA"
        cards.append(
            f'<g class="card c{idx}">'
            f'<rect x="{cx}" y="{cy}" width="386" height="122" rx="8" fill="{CARD_BG}" stroke="{BORDER}" stroke-width="1.2"/>'
            f'<rect x="{cx}" y="{cy}" width="3.5" height="122" rx="1.5" fill="{BLOOD_BRIGHT}"/>'
            f'<text x="{cx + 18}" y="{cy + 28}" fill="{SILVER}" font-family="monospace" font-size="14" font-weight="bold">{proj["name"]}</text>'
            f'<text x="{cx + 370}" y="{cy + 28}" text-anchor="end" fill="{status_col}" font-family="monospace" font-size="10.5" font-weight="bold">● {proj["status"]}</text>'
            f'<text x="{cx + 18}" y="{cy + 52}" fill="{MUTED}" font-family="monospace" font-size="11.5">{proj["desc"]}</text>'
            f'<text x="{cx + 18}" y="{cy + 70}" fill="{GUNMETAL}" font-family="monospace" font-size="10.5">{proj["sub"]}</text>'
            f'{"".join(tag_svg)}'
            f'</g>'
        )

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes cardIn {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    .cursor {{ animation: blink 1s step-end infinite; }}
    .card {{ opacity: 0; animation: cardIn 0.5s ease-out forwards; }}
    .c0 {{ animation-delay: 0.1s; }} .c1 {{ animation-delay: 0.22s; }}
    .c2 {{ animation-delay: 0.34s; }} .c3 {{ animation-delay: 0.46s; }}
  </style>
  <defs>
    <linearGradient id="metalRed3" x1="0" y1="0" x2="{width}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2B0000"/>
      <stop offset="50%" stop-color="{BLOOD_BRIGHT}"/>
      <stop offset="100%" stop-color="#2B0000"/>
    </linearGradient>
  </defs>

  <rect width="{width}" height="{height}" rx="14" fill="{BG_DARK}" stroke="{BORDER}" stroke-width="1.3"/>
  <rect x="0" y="0" width="{width}" height="3" rx="1.5" fill="url(#metalRed3)"/>

  <circle cx="24" cy="26" r="5.5" fill="{BLOOD_BRIGHT}"/>
  <circle cx="42" cy="26" r="5.5" fill="#52525B"/>
  <circle cx="60" cy="26" r="5.5" fill="#27272A"/>
  <text x="{width // 2}" y="30" text-anchor="middle" fill="{SILVER}" font-family="monospace" font-size="13.5" font-weight="bold">
    <tspan fill="{BLOOD_BRIGHT}">{USERNAME}@kali</tspan><tspan fill="{GUNMETAL}"> ~ $ </tspan>ls -la ./featured-builds <tspan class="cursor" fill="{BLOOD_BRIGHT}">█</tspan>
  </text>

  {"".join(cards)}
</svg>"""


def main():
    os.makedirs("assets", exist_ok=True)
    user = fetch_github_stats(USERNAME, TOKEN)
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    total = cal["totalContributions"]

    repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    metrics = compute_metrics(weeks)

    with open("assets/whoami.svg", "w", encoding="utf-8") as f:
        f.write(build_whoami_svg(metrics, stars, repos))

    with open("assets/contributions.svg", "w", encoding="utf-8") as f:
        f.write(build_contributions_svg(weeks, metrics, total))

    with open("assets/projects.svg", "w", encoding="utf-8") as f:
        f.write(build_projects_svg())

    print(f"Generated full-profile SVGs for {USERNAME}: {total} contributions.")


if __name__ == "__main__":
    main()
