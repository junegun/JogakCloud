"""Generate the bilingual, offline Redis comparison charts for the README."""
from html import escape
from pathlib import Path
import csv
import re
from statistics import median

if __package__:
    from . import compare
else:
    import compare

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs"
BLUE, INK, MUTED = "#295de2", "#11294c", "#506784"
SLATE, JADE, VIOLET = "#677f9e", "#087e78", "#7158bc"


def data():
    """Keep the independent power phases and the EC2 summary out of the matched runs."""
    matched = compare.compare()
    labels = {"direct": "Z Flip5 · JogakCloud USB", "proot": "Z Flip5 · Termux PRoot",
              "docker": "Z Flip5 · QEMU + Docker", "compose": "Z Flip5 · QEMU + Compose",
              "repeat": "Z Flip5 · Direct client control", "server": "Z Flip5 · PRoot server only",
              "mac": "Mac M4 · Docker Desktop", "mac_compose": "Mac M4 · Docker Compose"}
    values = {name: {op: item["rps"] for op, item in matched[label].items()}
              for name, label in labels.items()}
    # The existing validator checks the phase, operation and round ordering.
    list(compare.power_table())
    with (HERE / "usb-power.csv").open(encoding="utf-8", newline="") as f:
        power = list(csv.DictReader(f))
    for phase in ("battery", "wired"):
        values[phase] = {op: median(float(r["requests_per_second"]) for r in power
                                     if r["phase"] == phase and r["operation"] == op)
                         for op in compare.OPERATIONS}
    ec2, = [s for s in (HERE / "RESULTS.md").read_text(encoding="utf-8").splitlines()
            if s.startswith("| AWS EC2 t4g.medium · Redis 6.0.16 |")]
    values["ec2"] = dict(zip(compare.OPERATIONS, (int(n.strip().replace(",", ""))
                                                  for n in ec2.split("|")[2:-1]), strict=True))
    return values


def show(values, lang, op, hosts, mobile):
    """Pure SVG, with actual zero-based lengths. A narrow layout stacks bars below labels."""
    def tr(en, ko):
        return ko if lang == "ko" else en

    metric = "PING" if op == "PING_MBULK" else op
    w = 392 if mobile else 864
    pad = 18 if mobile else 28
    right = w - pad
    left = pad if mobile else 284 if hosts else 232
    length = w - 2 * pad if mobile else right - left - 106
    ceiling = (125000 if op == "PING_MBULK" else 120000) if hosts else 32000
    if hosts:
        title = tr(f"Redis {metric} across devices", f"기기별 Redis {metric} 처리량")
        parts = [
            (tr("Reference measurements", "기기별 참고값"),
             tr("Persistence off", "영속 저장 끔"), [
                ("mac_compose", "Mac M4 · Docker Compose", SLATE),
                ("mac", "Mac M4 · Docker Desktop", SLATE),
                ("ec2", "AWS EC2 · t4g.medium", VIOLET),
                ("direct", tr("Z Flip5 · First set", "Z 플립5 · 첫 측정"), BLUE),
                ("repeat", tr("Z Flip5 · Repeat", "Z 플립5 · 재측정"), BLUE),
            ])]
    else:
        title = tr(f"Redis {metric} on Galaxy Z Flip5", f"Z 플립5의 Redis {metric} 처리량")
        parts = [
            (tr("Runtime comparison", "실행 방식 비교"), tr("Persistence off", "영속 저장 끔"), [
                ("direct", "JogakCloud USB", BLUE),
                ("proot", "Termux PRoot", SLATE),
                ("compose", "QEMU + Compose", SLATE),
                ("docker", "QEMU + Docker", SLATE),
            ]),
            (tr("Same Android client", "동일한 클라이언트로 재시험"), tr("Persistence off", "영속 저장 끔"), [
                ("repeat", tr("JogakCloud · Repeat", "JogakCloud 재측정"), BLUE),
                ("server", tr("PRoot · Server only", "서버만 PRoot"), SLATE),
            ]),
            (tr("App · Power source", "폰 앱 · USB 연결과 분리"), tr("Persistence on", "영속 저장 켬"), [
                ("wired", tr("USB connected", "USB 연결"), JADE),
                ("battery", tr("On battery", "배터리 · USB 분리"), JADE),
            ])]
    desc = ". ".join(f"{heading}, {note}. " + ", ".join(
        f"{label} {values[key][op]:,.0f}" for key, label, _ in rows) for heading, note, rows in parts)
    parts_svg = []
    add = parts_svg.append

    def rect(x, y, width, height, radius, color):
        add(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{color}"/>')

    def text(x, y, value, size, color=INK, weight=500, anchor="start"):
        add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}">{escape(value)}</text>')

    head = 80 if mobile else 94
    add(f'<path fill="url(#sky)" d="M0 0H{w}V{head}H0Z"/>')
    # The small cloud uses JogakCloud's existing dashboard mark.
    scale = 1.05 if mobile else 1.55
    x = right - (42 if mobile else 68)
    add(f'<g transform="translate({x} {23 if mobile else 22}) scale({scale})">')
    add('<path fill="#9bc7ff" d="M1 13h5V8h6V3h15v5h5v5h6v11h-5v4H6v-4H1z"/>')
    add('<path fill="#ecf6ff" d="M1 13h5V8h6V3h15v4H14v5H8v5H1z"/>')
    add('<path fill="#18397a" d="M12 14h3v5h-3zm12 0h3v5h-3zm-7 6h5v2h-5z"/></g>')
    if not mobile:
        for i, j, size in [(101,58,6),(81,33,9),(93,41,4),(121,33,4),(70,64,4),(4,24,5)]:
            rect(right-i,j,size,size,1,"#83b5fb")
    text(pad, 34 if mobile else 42, title, 21 if mobile else 28, "#ffffff", 720)
    unit = tr("Requests/sec  ·  Median of 6 runs", "초당 요청 수  ·  6회 중앙값")
    scope = tr("Local TCP", "기기 내부 TCP") if hosts else "Redis 8.0.4"
    text(pad, 58 if mobile else 70, unit + "  ·  " + scope, 13 if mobile else 16, "#d0e3ff")
    y = head
    for group, (heading, note, rows) in enumerate(parts):
        if group:
            rect(pad, y, right-pad, 1, 0, "#d9e3f1")
        y += 28 if mobile else 35
        text(pad, y, heading, 16 if mobile else 19, INK, 700)
        text(right, y, note, 13 if mobile else 15, MUTED, 550, "end")
        y += 28 if mobile else 36
        for key, label, color in rows:
            value = values[key][op]
            if not 0 < value <= ceiling:
                raise ValueError(f"Check chart range for {key} / {op}")
            pixels = round(length * value / ceiling, 3)
            track_y = y + 8 if mobile else y - 14
            thick = 9 if mobile else 16
            rect(left,track_y,length,thick,4,"#edf2f9")
            rect(left,track_y,pixels,thick,min(4,pixels/2),color)
            text(pad, y, label, 15 if mobile else 17, INK, 600 if color==BLUE else 500)
            text(right,y,f"{value:,.0f}",17 if mobile else 20,
                 INK if color==SLATE else color,700,"end")
            y += 42 if mobile else 36
        y -= 2 if mobile else 11
    if hosts:
        lines = [tr("EC2 used Redis 6.0.16 on one of two vCPUs", "EC2는 2 vCPU 중 하나에서 Redis 6.0.16 실행"),
                 tr("Mac and phone used Redis 8.0.4.", "Mac과 폰은 Redis 8.0.4 사용")]
    else:
        lines = [tr("QEMU used software emulation", "QEMU는 소프트웨어 에뮬레이션 사용"),
                 tr("The client and Redis ran on the phone.", "Redis와 부하 생성기 모두 폰에서 실행")]
    rect(0,y,w,64 if mobile else 46,0,"#eff5ff")
    if mobile:
        for j, line in enumerate(lines):
            text(pad,y+24+19*j,line + ("." if lang=="en" and j == 0 else ""),13,MUTED)
    else:
        text(pad,y+29,"   ·   ".join(lines),15,MUTED)
    h = y+(64 if mobile else 46)
    body = "\n".join(parts_svg)
    theme = {"#ffffff": "#121e31", "#edf2f9":"#26364d", "#d9e3f1":"#33465f", "#eff5ff":"#1b2c45",
             INK:"#edf3ff", MUTED:"#b7c8df", BLUE:"#7daaff", SLATE:"#91a9cb",
             JADE:"#49d8c2", VIOLET:"#c6aaff"}
    dark = "".join('[fill="'+light+'"]{fill:'+color+'}' for light, color in theme.items())
    dark = dark.replace('[fill="#ffffff"]','rect[fill="#ffffff"]')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" lang="{lang}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="title desc">
<title id="title">{escape(title)} · {escape(unit)}</title>
<desc id="desc">{escape(desc)}</desc>
<style>@media (prefers-color-scheme:dark){{{dark}}}</style>
<defs>
<linearGradient id="sky"><stop stop-color="#10284f"/><stop offset="1" stop-color="#234fa9"/></linearGradient>
<clipPath id="frame"><rect width="{w}" height="{h}" rx="15"/></clipPath>
</defs>
<g clip-path="url(#frame)" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Arial,Apple SD Gothic Neo,Malgun Gothic,sans-serif" style="font-variant-numeric:tabular-nums">
<rect width="{w}" height="{h}" fill="#ffffff"/>
{body}
</g>
<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="15" fill="none" stroke="#7185a7" stroke-opacity=".25"/>
</svg>
"""


def charts():
    values = data()
    for lang in ("en","ko"):
        for op in compare.OPERATIONS:
            for hosts in (False, True):
                for mobile in (False, True):
                    prefix = "hosts" if hosts else "phone"
                    name = f"redis-{prefix}-{op.split('_')[0].lower()}-{lang}"
                    yield name + ("-small" if mobile else "") + ".svg", show(values,lang,op,hosts,mobile)


if __name__ == "__main__":
    for name, svg in charts():
        (OUT / name).write_text(svg, encoding="utf-8")
