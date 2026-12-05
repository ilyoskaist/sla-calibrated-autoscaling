"""Build per-minute arrival-count series from the raw public traces.

Output: data/series/<name>.csv with columns minute,count
"""
import glob
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "series")
os.makedirs(OUT, exist_ok=True)


def save(name, counts):
    counts = np.asarray(counts, dtype=np.int64)
    pd.DataFrame({"minute": np.arange(len(counts)), "count": counts}).to_csv(
        os.path.join(OUT, name + ".csv"), index=False)
    print(f"{name}: {len(counts)} min ({len(counts)/1440:.1f} d), "
          f"mean={counts.mean():.1f}, max={counts.max()}, zeros={(counts == 0).sum()}")


def azure_functions():
    tot, http = [], []
    cols = [str(i) for i in range(1, 1441)]
    for d in range(1, 15):
        f = os.path.join(DATA, "azure_functions", f"invocations_per_function_md.anon.d{d:02d}.csv")
        df = pd.read_csv(f)
        tot.append(df[cols].sum(axis=0).to_numpy())
        http.append(df.loc[df["Trigger"] == "http", cols].sum(axis=0).to_numpy())
    save("azure_functions_all", np.concatenate(tot))
    save("azure_functions_http", np.concatenate(http))


def azure_llm():
    for n in ("conv", "code"):
        f = os.path.join(DATA, "azure_llm", n + ".csv")
        parts = []
        for ch in pd.read_csv(f, usecols=["TIMESTAMP"], chunksize=2_000_000):
            t = pd.to_datetime(ch["TIMESTAMP"], format="ISO8601", utc=True)
            parts.append(t.dt.floor("min").value_counts())
        s = pd.concat(parts).groupby(level=0).sum().sort_index()
        idx = pd.date_range(s.index.min(), s.index.max(), freq="min")
        save("azure_llm_" + n, s.reindex(idx, fill_value=0).to_numpy())


def google2011():
    parts = []
    for f in sorted(glob.glob(os.path.join(DATA, "google2011", "part-*.csv.gz"))):
        df = pd.read_csv(f, header=None, usecols=[0, 2, 3], names=["t", "job", "ev"])
        parts.append(df)
    df = pd.concat(parts)
    sub = df[(df["ev"] == 0) & (df["t"] > 0)]
    # trace time starts at 600 s; microseconds
    minute = ((sub["t"] - 600_000_000) // 60_000_000).astype(int)
    n = int(minute.max()) + 1
    save("google2011_jobs", np.bincount(minute, minlength=n))
    # job run durations (SCHEDULE -> FINISH) for the service-time distribution
    sch = df[df["ev"] == 1].groupby("job")["t"].min()
    fin = df[df["ev"] == 4].groupby("job")["t"].max()
    dur = ((fin - sch).dropna() / 1e6)
    dur = dur[dur > 0]
    dur.to_csv(os.path.join(OUT, "google2011_job_durations_s.csv"), index=False, header=["dur_s"])
    print("google durations: n=%d median=%.0fs mean=%.0fs cv=%.2f" % (
        len(dur), dur.median(), dur.mean(), dur.std() / dur.mean()))


if __name__ == "__main__":
    azure_functions()
    azure_llm()
    google2011()
