#!/usr/bin/env python3
"""Valida dist/matriz_od_pnl2050.html contra a base PNL 2050 (CSVs de pessoas e totais do .rds de cargas).

    python build/validate_pnl2050.py

Pessoas: cada par × modal, nos 6 horizontes, idêntico ao CSV (arredondado a 1 viagem). Cargas: total por horizonte
confere com o somado direto do .rds pelo R (tolerância = arredondamento de 0,1 t por par), pares ordenados, território
com coordenadas, HTML sem dependência externa. Sai com código 1 se algo falhar.
"""
import base64, gzip, json, re, sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import build as B  # noqa: E402
import pnl2050 as P  # noqa: E402
from validate import blob, decode, check, FAILS, OKS  # noqa: E402

ROOT = B.ROOT


def main():
    cfgf = sys.argv[1] if len(sys.argv) > 1 else "build/config_pnl2050.json"   # ex.: build/config_pnl2050_pages.json
    cfg = json.loads((ROOT / cfgf).read_text(encoding="utf-8"))
    html = (ROOT / cfg["output"]).read_text(encoding="utf-8")
    meta = json.loads(re.search(r'<script id="meta" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\/", "</"))
    resumo = json.loads((B.CACHE / "cargas_2050" / "resumo.json").read_text())
    zdir = B.CACHE / "pessoas_2050"
    print(f"validando {cfg['output']} ({(ROOT / cfg['output']).stat().st_size / 1e6:.1f} MB)")
    ext = re.findall(r'<(?:script|link|img|iframe)[^>]+(?:src|href)=["\']https?://[^"\']+', html)
    check(not ext, "nenhum recurso externo")
    pids = np.array(meta["pessoas"]["units"]["id"]); cids = np.array(meta["cargas"]["units"]["id"])
    pu = meta["pessoas"]["units"]
    for ano in cfg.get("horizontes", P.HORIZONTES):
        sid = f"h{ano}"; info = next(c for c in meta["cenarios"] if c["id"] == sid)
        print(f"\n[{ano}]")
        o, d, v = decode(blob(html, f"blob-pessoas-{sid}"), info["pessoas"]["n"], info["pessoas"]["layout"])
        okall = True; tot_csv = 0
        rec = pd.DataFrame({"o": pids[o], "d": pids[d], **{f"m{k}": v[k] for k in range(5)}}).set_index(["o", "d"])
        for k, (cat, nome) in enumerate(P.MODAIS.items()):
            import zipfile
            zf = next(zdir.glob(f"*{nome.replace('_', '-')}-{ano}.zip"), None) or next(zdir.glob("matrizes-od-aero-ferro-hidro-2025-2050.zip"))
            with zipfile.ZipFile(zf) as z:
                src = pd.read_csv(z.open(next(n for n in z.namelist() if n.endswith(f"{nome}_{ano}.csv"))), dtype={"mun_origem": "int64", "mun_destino": "int64"})
            g = src.assign(v=np.rint(src.viagens)).groupby(["mun_origem", "mun_destino"]).v.sum()
            g = g[g > 0]
            r = rec[f"m{k}"]; r = r[r > 0]
            same = len(g) == len(r) and (g.sort_index().values == r.sort_index().values).all() and (g.sort_index().index == r.sort_index().index).all()
            okall &= bool(same); tot_csv += src.viagens.sum()
        check(okall, f"pessoas: todos os pares × modal idênticos ao CSV ({len(o):,} pares)")
        check(abs(sum(int(x.sum()) for x in v) - tot_csv) / tot_csv < 1e-4, f"pessoas: total {tot_csv / 1e9:.2f} bi viagens/ano (arredondamento < 0,01%)")
        o, d, v = decode(blob(html, f"blob-cargas-{sid}"), info["cargas"]["n"], info["cargas"]["layout"])
        tot_b = sum(int(x.sum()) for x in v) / 10; tot_r = resumo["total_t"][str(ano)]
        check(abs(tot_b - tot_r) / tot_r < 1e-4, f"cargas: total {tot_b / 1e9:.3f} bi t == {tot_r / 1e9:.3f} bi t somado direto do .rds (diferença {abs(tot_b - tot_r):,.0f} t)")
        for nm, oo, dd in (("pessoas", *decode(blob(html, f"blob-pessoas-{sid}"), info["pessoas"]["n"], info["pessoas"]["layout"])[:2]), ("cargas", o, d)):
            check(bool((np.diff(oo * 65536 + dd) > 0).all()), f"{nm}: pares ordenados por (origem,destino), sem repetição")
    print("\n[território]")
    for ds in ("pessoas", "cargas"):
        U = meta[ds]["units"]
        sem = [U["name"][i] for i in range(len(U["id"])) if U["la"][i] is None]
        check(not sem, f"{ds}: todas as {len(U['id']):,} unidades têm coordenada" + (f" — faltam {sem[:5]}" if sem else ""))
    check(len(cids) == 5589 and len(pids) == 5570, "5.570 municípios (pessoas) e 5.570 + 19 zonas externas (cargas)")
    print(f"\n{len(OKS)} verificações ok · {len(FAILS)} falhas")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
