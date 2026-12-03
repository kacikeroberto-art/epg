#!/usr/bin/env python3
"""
epg-mega.py - EPG de los canales de Mega desde mega.cl/programacion.

La pagina trae dos paneles (Mega y Mega 2) con 7 dias cada uno; cada programa
es un <article> con el titulo y la hora local de Chile.

  python epg-mega.py --out epg-mega.xml

Ids generados:
  mega.mega    -> Mega
  mega.megados -> Mega 2
"""
import argparse
import gzip
import html
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

URL = "https://www.mega.cl/programacion/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0"
PANELES = {"mega": ("mega.mega", "Mega"), "megados": ("mega.megados", "Mega 2")}

ARTICULO = re.compile(
    r'<article[^>]*class="item[^"]*"[^>]*>.*?<div class="title">(.*?)</div>\s*'
    r'<div class="date">(\d{1,2}):(\d{2})</div>', re.S)


def bajar(url):
    datos = subprocess.run(["curl", "-s", "-L", "-m", "90", "-A", UA, url],
                           capture_output=True).stdout.decode("utf-8", "replace")
    if not datos:
        import urllib.request
        datos = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}),
                                       timeout=60).read().decode("utf-8", "replace")
    return datos


def desfase(fecha):
    try:
        from zoneinfo import ZoneInfo
        return int(fecha.replace(tzinfo=ZoneInfo("America/Santiago")).utcoffset().total_seconds() // 3600)
    except Exception:
        return -3 if fecha.month in (9, 10, 11, 12, 1, 2, 3, 4) else -4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="epg-mega.xml")
    args = ap.parse_args()

    pagina = bajar(URL)
    if "contenido-programacion" not in pagina:
        raise SystemExit("mega.cl no devolvió la parrilla esperada")

    hoy = datetime.now()
    lunes = hoy - timedelta(days=hoy.weekday())
    desf = desfase(hoy)

    tv = ET.Element("tv", {"generator-info-name": "mega.cl"})
    total = 0

    for panel, (cid, nombre) in PANELES.items():
        inicio = pagina.find(f'id="tab-{panel}"')
        if inicio < 0:
            print(f"  {nombre:8} no está en la página")
            continue
        bloque = pagina[inicio:inicio + 200000]

        programas = []
        for n in range(1, 8):                      # lunes .. domingo
            trozo = re.search(rf'id="day-{panel}-{n}"(.*?)(?=id="day-{panel}-{n + 1}"|\Z)',
                              bloque, re.S)
            if not trozo:
                continue
            fecha = lunes + timedelta(days=n - 1)
            for m in ARTICULO.finditer(trozo.group(1)):
                titulo = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
                if not titulo:
                    continue
                hora, minuto = int(m.group(2)), int(m.group(3))
                local = fecha.replace(hour=hora, minute=minuto, second=0, microsecond=0)
                if hora < 6:                        # madrugada = día siguiente
                    local += timedelta(days=1)
                programas.append((local, titulo))

        programas.sort(key=lambda x: x[0])
        if not programas:
            print(f"  {nombre:8} sin programas")
            continue

        ch = ET.SubElement(tv, "channel", {"id": cid})
        ET.SubElement(ch, "display-name").text = nombre

        for i, (local, titulo) in enumerate(programas):
            fin = programas[i + 1][0] if i + 1 < len(programas) else local + timedelta(hours=1)
            start = (local - timedelta(hours=desf)).strftime("%Y%m%d%H%M%S +0000")
            stop = (fin - timedelta(hours=desf)).strftime("%Y%m%d%H%M%S +0000")
            pr = ET.SubElement(tv, "programme", {"start": start, "stop": stop, "channel": cid})
            ET.SubElement(pr, "title", {"lang": "es"}).text = titulo

        total += len(programas)
        print(f"  {nombre:8} {len(programas):4} programas  ({cid})")

    ET.ElementTree(tv).write(args.out, encoding="utf-8", xml_declaration=True)
    with open(args.out, "rb") as fi, gzip.open(args.out + ".gz", "wb", compresslevel=9) as fo:
        fo.write(fi.read())

    if total == 0:
        raise SystemExit("No se obtuvo programación de Mega")
    print(f"\ntotal: {total} programas | {args.out}: {Path(args.out).stat().st_size/1024:.0f} KB")


if __name__ == "__main__":
    main()
