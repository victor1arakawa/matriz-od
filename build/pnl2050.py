"""Leitura da base PNL 2050 (EPL): cargas em .rds (R) e pessoas em CSVs por modal, 6 horizontes (2025–2050).

Entradas em data/raw/2050/ (não versionadas):
  dicionario_bases_dados.xlsx, matrizes_empilhadas.zip (.rds de cargas), Insumos-Matrizes pessoas.7z
O .rds exige R (Rscript) só na etapa de atualização de dados; o resultado fica em build/cache/.
"""
import gzip, hashlib, io, json, shutil, subprocess, zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build" / "cache"
HORIZONTES = [2025, 2030, 2035, 2040, 2045, 2050]
MODAIS = {"automovel": "rodoviaria_particular", "onibus": "rodoviaria_coletiva", "hidro": "hidroviaria",
          "ferreo": "ferroviaria", "aereo": "aeroviaria"}
EXT_FIX = {558: 5580}   # o dicionário traz 558 para a Guiana Francesa; o padrão das demais é 5571..5589


def sha(p, chunk=1 << 22):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def find_rscript():
    exe = shutil.which("Rscript")
    if exe:
        return exe
    for p in sorted(Path("C:/Program Files/R").glob("R-*/bin/Rscript.exe"), reverse=True):
        return str(p)
    raise SystemExit("Rscript (R) não encontrado: necessário para ler matrizes_empilhadas.rds. Instale o R ou use os CSVs já em build/cache/cargas_2050/.")


def extract_7z(src, dst, log):
    dst.mkdir(parents=True, exist_ok=True)
    if any(dst.glob("*.zip")):
        return
    log("  extraindo", src.name)
    for exe in (shutil.which("7z"), "C:/Program Files/7-Zip/7z.exe"):
        if exe and Path(exe).exists():
            subprocess.run([exe, "x", "-y", f"-o{dst}", str(src)], check=True, stdout=subprocess.DEVNULL)
            return
    try:
        import py7zr
    except ImportError:
        raise SystemExit("Para ler o .7z instale o 7-Zip ou rode: pip install py7zr")
    with py7zr.SevenZipFile(src) as z:
        z.extractall(dst)


def territorio(raw, coords, intl, ufs_idx, ufs, warnings):
    import openpyxl
    wb = openpyxl.load_workbook(raw / "dicionario_bases_dados.xlsx", read_only=True)
    mun = [(int(r[0]), str(r[1]), str(r[2])) for r in list(wb["Códigos IBGE"].iter_rows(values_only=True))[1:] if r[0]]
    ext = [(EXT_FIX.get(int(r[0]), int(r[0])), str(r[1])) for r in list(wb["Códigos zonas externas"].iter_rows(values_only=True))[1:] if r[0]]
    mun.sort()
    pes, car, rows = [], [], []
    nan = float("nan")
    for ib, nm, _uf in mun:
        uf_i = ufs_idx.get(ib // 100000, -1)
        if ib in coords.index:
            la, lo = float(coords.at[ib, "latitude"]), float(coords.at[ib, "longitude"])
        else:
            la = lo = nan
            warnings.append(f"município {ib} {nm} sem coordenada")
        name = f"{nm} - {ufs[uf_i][1]}" if uf_i >= 0 else nm
        pes.append(dict(id=ib, name=name, la=la, lo=lo, uf=uf_i, n=1))
        car.append(dict(id=ib, name=name, la=la, lo=lo, uf=uf_i, ibge=ib))
        rows.append((ib, nm, la, lo))
    for code, nm in sorted(ext):
        la, lo = intl.get(nm, (nan, nan))
        if nm not in intl:
            warnings.append(f"zona externa sem coordenada: {nm}")
        car.append(dict(id=code, name=nm, la=la, lo=lo, uf=-1, ibge=0))
    mundf = pd.DataFrame(rows, columns=["co_mun_ibge", "nm_mun", "la", "lo"])
    mundf["utp"] = mundf.co_mun_ibge   # nível município: cada município é a sua própria unidade
    return pes, car, mundf


def cargas_csvs(raw, log, warnings):
    out = CACHE / "cargas_2050"
    zp = raw / "matrizes_empilhadas.zip"
    h = sha(zp)
    stamp = out / "origem.json"
    ok = stamp.exists() and json.loads(stamp.read_text())["sha256"] == h and all((out / f"cargas_{y}.csv.gz").exists() for y in HORIZONTES)
    if not ok:
        out.mkdir(parents=True, exist_ok=True)
        rds = CACHE / "matrizes_empilhadas.rds"
        log("  extraindo .rds (728 MB)…")
        with zipfile.ZipFile(zp) as z, z.open("matrizes_empilhadas.rds") as fi, open(rds, "wb") as fo:
            shutil.copyfileobj(fi, fo, 1 << 22)
        log("  convertendo com R (alguns minutos)…")
        subprocess.run([find_rscript(), str(ROOT / "build" / "rds_cargas.R"), str(rds), str(ROOT / "build" / "macro_grupo.json"), str(out)], check=True,
                       stdout=subprocess.DEVNULL)
        rds.unlink(missing_ok=True)
        stamp.write_text(json.dumps({"sha256": h}))
    return out, json.loads((out / "resumo.json").read_text())


def load_cargas(csv, units):
    idx = {u["id"]: i for i, u in enumerate(units)}
    df = pd.read_csv(csv, dtype={"origem": "int64", "destino": "int64"})
    o = df.origem.map(idx); d = df.destino.map(idx)
    bad = o.isna() | d.isna()
    cols = ["cgc", "cgnc", "gl", "gsa", "gsm", "ogsm"]
    keep = ~bad
    vals = [df[c].to_numpy(np.int64)[keep.to_numpy()] for c in cols]
    return o[keep].to_numpy(np.int64), d[keep].to_numpy(np.int64), vals, int(bad.sum()), len(df)


def load_pessoas(zdir, ano, units, modais=MODAIS):
    idx = {u["id"]: i for i, u in enumerate(units)}
    O, D, V = [], [], [[] for _ in modais]
    n_rows = bad = dup = 0
    for k, (cat, nome) in enumerate(modais.items()):
        zf = next(zdir.glob(f"*{nome.replace('_', '-')}-{ano}.zip"), None) or next(zdir.glob("matrizes-od-aero-ferro-hidro-2025-2050.zip"))
        with zipfile.ZipFile(zf) as z:
            member = next(n for n in z.namelist() if n.endswith(f"{nome}_{ano}.csv"))
            df = pd.read_csv(z.open(member), dtype={"mun_origem": "int64", "mun_destino": "int64"})
        n_rows += len(df)
        dup += int(df.duplicated(['mun_origem', 'mun_destino']).sum())
        o = df.mun_origem.map(idx); d = df.mun_destino.map(idx)
        ok = (~(o.isna() | d.isna())).to_numpy()
        bad += int((~ok).sum())
        v = np.rint(df.viagens.to_numpy()[ok]).astype(np.int64)
        O.append(o.to_numpy()[ok].astype(np.int64)); D.append(d.to_numpy()[ok].astype(np.int64))
        for j in range(len(modais)):
            V[j].append(v if j == k else np.zeros(len(v), np.int64))
    o = np.concatenate(O); d = np.concatenate(D); vals = [np.concatenate(x) for x in V]
    nz = np.any([v > 0 for v in vals], axis=0)
    return o[nz], d[nz], [v[nz] for v in vals], bad, n_rows, dup
