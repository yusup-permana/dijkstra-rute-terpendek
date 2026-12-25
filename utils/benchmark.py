"""Skrip Benchmark & Evaluasi Performa Algoritma Dijkstra vs BFS.

Digunakan sebagai bahan evaluasi eksperimental UAS Desain & Analisis Algoritma:
1. Menjalankan 20 skenario pengujian acak reproducible (`random.seed(42)`) pada graf
   jaringan jalan nyata OpenStreetMap di folder `data/`.
2. Menguji skalabilitas kompleksitas waktu pada beberapa ukuran subgraph (300, 600,
   900, 1.200, hingga ukuran penuh graf), dirata-rata dari 5 pasangan titik per ukuran.
3. Menyimpan hasil tabel CSV dan 3 grafik resolusi tinggi (150 DPI) berbahasa Indonesia
   ke folder `outputs/`.
"""

from collections import deque
import csv
from pathlib import Path
import random
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import osmnx as ox

# Pastikan root proyek selalu masuk ke sys.path saat dijalankan langsung dari mana saja
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from algorithms.bfs import bfs
from algorithms.dijkstra import dijkstra


RANDOM_SEED = 42
NUM_SCENARIOS = 20
SCALABILITY_SIZES = [300, 600, 900, 1200]
SCALABILITY_PAIRS_PER_SIZE = 5
SCALABILITY_TIMING_REPEATS = 3

DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"


def select_benchmark_graph_path(data_dir=DATA_DIR):
    """Memilih file graf `.graphml` terbaik di `data/` (prioritas `bbox_motor_regional_*.graphml`)."""
    if not data_dir.exists():
        raise FileNotFoundError(
            f"Folder data tidak ditemukan: {data_dir}. Muat peta terlebih dahulu di aplikasi."
        )

    motor_regional = sorted(
        data_dir.glob("bbox_motor_regional_*.graphml"),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if motor_regional:
        return motor_regional[0]

    any_regional = sorted(
        (
            p
            for p in data_dir.glob("*regional*.graphml")
            if not p.stem.lower().startswith("patch_")
        ),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if any_regional:
        return any_regional[0]

    any_graph = sorted(
        (
            p
            for p in data_dir.glob("*.graphml")
            if not p.stem.lower().startswith("patch_")
        ),
        key=lambda p: p.stat().st_size,
        reverse=True,
    )
    if any_graph:
        return any_graph[0]

    raise FileNotFoundError(
        f"Tidak ada file graf .graphml ditemukan di {data_dir}."
    )


def _extract_largest_scc(graph):
    """Mengambil komponen terhubung kuat terbesar agar seluruh pasangan node memiliki jalur."""
    largest = ox.truncate.largest_component(graph, strongly=True)
    if largest.number_of_nodes() < 2:
        largest = ox.truncate.largest_component(graph, strongly=False)
    return largest


def run_random_pair_benchmark(graph, num_scenarios=NUM_SCENARIOS, seed=RANDOM_SEED):
    """Menjalankan pengujian Dijkstra vs BFS pada `num_scenarios` pasangan node acak valid."""
    rng = random.Random(seed)
    nodes = sorted(graph.nodes())
    if len(nodes) < 2:
        raise ValueError("Graf harus memiliki minimal 2 node untuk benchmark.")

    records = []
    tried_pairs = set()
    max_attempts = num_scenarios * 25
    attempts = 0

    while len(records) < num_scenarios and attempts < max_attempts:
        attempts += 1
        start_node, end_node = rng.sample(nodes, 2)
        if (start_node, end_node) in tried_pairs:
            continue
        tried_pairs.add((start_node, end_node))

        dijk_res = dijkstra(graph, start_node, end_node, weight="length")
        bfs_res = bfs(graph, start_node, end_node, weight="length")

        # Lewati pasangan yang tidak terhubung
        if not dijk_res["path"] or not bfs_res["path"]:
            continue

        jarak_dijk = float(dijk_res["distance_m"])
        jarak_bfs = float(bfs_res["distance_m"])
        selisih_m = jarak_bfs - jarak_dijk
        if abs(selisih_m) < 1e-6:
            selisih_m = 0.0
        selisih_pct = (selisih_m / jarak_bfs * 100.0) if jarak_bfs > 0 else 0.0
        if abs(selisih_pct) < 1e-6:
            selisih_pct = 0.0

        records.append(
            {
                "no": len(records) + 1,
                "start_node": start_node,
                "end_node": end_node,
                "jarak_dijkstra_m": round(jarak_dijk, 2),
                "jarak_bfs_m": round(jarak_bfs, 2),
                "selisih_jarak_m": round(selisih_m, 2),
                "selisih_persen": round(selisih_pct, 2),
                "hops_dijkstra": int(dijk_res["hops"]),
                "hops_bfs": int(bfs_res["hops"]),
                "nodes_dijkstra": int(dijk_res["nodes_visited"]),
                "nodes_bfs": int(bfs_res["nodes_visited"]),
                "waktu_dijkstra_ms": round(float(dijk_res["time_ms"]), 4),
                "waktu_bfs_ms": round(float(bfs_res["time_ms"]), 4),
            }
        )

    if len(records) < num_scenarios:
        raise RuntimeError(
            f"Hanya ditemukan {len(records)} pasangan terhubung dari target {num_scenarios}."
        )

    return records


def _build_connected_subgraph(graph, target_nodes):
    """Membangun subgraph terhubung berukuran ~`target_nodes` memakai ekspansi BFS dari node pusat."""
    total_nodes = graph.number_of_nodes()
    if target_nodes >= total_nodes:
        return graph

    # Pilih node awal berderajat tinggi di dekat tengah geografis graf
    lats = [float(data["y"]) for _, data in graph.nodes(data=True)]
    lons = [float(data["x"]) for _, data in graph.nodes(data=True)]
    mid_lat = sum(lats) / len(lats)
    mid_lon = sum(lons) / len(lons)

    center_node = min(
        graph.nodes(),
        key=lambda n: (float(graph.nodes[n]["y"]) - mid_lat) ** 2
        + (float(graph.nodes[n]["x"]) - mid_lon) ** 2,
    )

    # Kumpulkan node dengan ekspansi BFS tidak berarah agar wilayah tetap kompak dan terhubung
    undirected = graph.to_undirected(as_view=True)
    selected = []
    visited = {center_node}
    queue = deque([center_node])

    while queue and len(selected) < target_nodes:
        curr = queue.popleft()
        selected.append(curr)
        for nb in sorted(undirected.neighbors(curr)):
            if nb not in visited:
                visited.add(nb)
                queue.append(nb)

    sub = graph.subgraph(selected).copy()
    sub_scc = _extract_largest_scc(sub)
    if sub_scc.number_of_nodes() >= max(10, int(target_nodes * 0.5)):
        return sub_scc
    return sub


def run_scalability_benchmark(
    graph,
    target_sizes=SCALABILITY_SIZES,
    pairs_per_size=SCALABILITY_PAIRS_PER_SIZE,
    repeats=SCALABILITY_TIMING_REPEATS,
    seed=RANDOM_SEED,
):
    """Mengukur pertumbuhan rata-rata waktu eksekusi (ms) terhadap ukuran jumlah node (V)."""
    total_nodes = graph.number_of_nodes()
    sizes = [s for s in target_sizes if s < total_nodes]
    sizes.append(total_nodes)

    results = []
    for idx, target_size in enumerate(sizes):
        sub = _build_connected_subgraph(graph, target_size)
        sub_nodes = sorted(sub.nodes())
        rng = random.Random(seed + 100 + idx)

        # Pilih pasangan titik yang tersebar merata (dari kuartil barat ke timur subgraph)
        # agar jarak rata-rata sebanding dengan ukuran graf & kurva skalabilitas konsisten
        nodes_by_lon = sorted(sub_nodes, key=lambda n: float(sub.nodes[n]["x"]))
        q = max(1, len(nodes_by_lon) // 4)
        west_pool = nodes_by_lon[:q]
        east_pool = nodes_by_lon[-q:]

        valid_pairs = []
        tried = set()
        attempts = 0
        while len(valid_pairs) < pairs_per_size and attempts < pairs_per_size * 40:
            attempts += 1
            u = rng.choice(west_pool)
            v = rng.choice(east_pool)
            if u == v or (u, v) in tried:
                continue
            tried.add((u, v))
            if nx.has_path(sub, u, v):
                valid_pairs.append((u, v))

        dijk_times = []
        bfs_times = []
        for u, v in valid_pairs:
            # Jalankan beberapa kali per pasangan untuk mengurangi fluktuasi timer OS
            for _ in range(repeats):
                dijk_times.append(float(dijkstra(sub, u, v, weight="length")["time_ms"]))
                bfs_times.append(float(bfs(sub, u, v, weight="length")["time_ms"]))

        results.append(
            {
                "target_nodes": target_size,
                "nodes": sub.number_of_nodes(),
                "edges": sub.number_of_edges(),
                "pairs_tested": len(valid_pairs),
                "avg_dijkstra_ms": round(float(np.mean(dijk_times)), 4) if dijk_times else 0.0,
                "avg_bfs_ms": round(float(np.mean(bfs_times)), 4) if bfs_times else 0.0,
            }
        )

    return results


def save_benchmark_csv(records, csv_path):
    """Menyimpan 20 skenario hasil pengujian ke file CSV."""
    fieldnames = [
        "no",
        "start_node",
        "end_node",
        "jarak_dijkstra_m",
        "jarak_bfs_m",
        "selisih_jarak_m",
        "selisih_persen",
        "hops_dijkstra",
        "hops_bfs",
        "nodes_dijkstra",
        "nodes_bfs",
        "waktu_dijkstra_ms",
        "waktu_bfs_ms",
    ]
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def _apply_chart_style():
    """Mengatur gaya tipografi dan grid bersih agar grafik siap tempel ke laporan UAS."""
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "legend.fontsize": 9.5,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
        }
    )


def plot_distance_comparison(records, graph_nodes, graph_edges, output_path):
    """Grafik 1: Perbandingan Jarak Rute Dijkstra vs BFS pada 20 skenario (dalam km)."""
    _apply_chart_style()
    scenarios = [r["no"] for r in records]
    dijk_km = [r["jarak_dijkstra_m"] / 1000.0 for r in records]
    bfs_km = [r["jarak_bfs_m"] / 1000.0 for r in records]

    x = np.arange(len(scenarios))
    width = 0.38

    fig, ax = plt.subplots(figsize=(12.5, 5.6), dpi=150)
    ax.bar(
        x - width / 2,
        dijk_km,
        width,
        label="Dijkstra (Berbobot Jarak)",
        color="#1A73E8",
        edgecolor="#FFFFFF",
        linewidth=0.5,
        zorder=3,
    )
    ax.bar(
        x + width / 2,
        bfs_km,
        width,
        label="BFS (Tanpa Bobot)",
        color="#F97316",
        edgecolor="#FFFFFF",
        linewidth=0.5,
        zorder=3,
    )

    avg_saved_pct = float(np.mean([r["selisih_persen"] for r in records]))
    ax.set_title(
        "Perbandingan Jarak Total Rute: Algoritma Dijkstra vs BFS (20 Skenario Acak)",
        pad=24,
        color="#202124",
    )
    ax.text(
        0.5,
        1.02,
        f"Graf OpenStreetMap ({graph_nodes:,} Node, {graph_edges:,} Edge) • "
        f"Rata-rata Dijkstra {avg_saved_pct:.2f}% lebih pendek dari BFS",
        transform=ax.transAxes,
        ha="center",
        va="bottom",
        fontsize=9.2,
        color="#5F6368",
    )
    ax.set_xlabel("Nomor Skenario Pengujian", labelpad=8, color="#202124")
    ax.set_ylabel("Jarak Total Rute (km)", labelpad=8, color="#202124")
    ax.set_xticks(x)
    ax.set_xticklabels([str(s) for s in scenarios])
    ax.grid(axis="y", linestyle="--", alpha=0.5, color="#CBD5E1", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=True, facecolor="#F8F9FA", edgecolor="#E0E3E7", loc="upper right")

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_time_complexity(scalability_results, output_path):
    """Grafik 2: Pertumbuhan Waktu Eksekusi (ms) terhadap Ukuran Graf (Jumlah Node V)."""
    _apply_chart_style()
    v_counts = [r["nodes"] for r in scalability_results]
    dijk_ms = [r["avg_dijkstra_ms"] for r in scalability_results]
    bfs_ms = [r["avg_bfs_ms"] for r in scalability_results]

    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=150)
    ax.plot(
        v_counts,
        dijk_ms,
        marker="o",
        linewidth=2.4,
        markersize=7,
        color="#1A73E8",
        label="Dijkstra Min-Heap — O((V + E) log V)",
        zorder=4,
    )
    ax.plot(
        v_counts,
        bfs_ms,
        marker="s",
        linewidth=2.4,
        markersize=7,
        linestyle="--",
        color="#F97316",
        label="BFS Tanpa Bobot — O(V + E)",
        zorder=4,
    )

    max_y = max(max(dijk_ms, default=1.0), max(bfs_ms, default=1.0))
    y_offset = max_y * 0.045
    for v, dt, bt in zip(v_counts, dijk_ms, bfs_ms):
        ax.annotate(
            f"{dt:.2f} ms",
            (v, dt),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color="#1557B0",
        )
        ax.annotate(
            f"{bt:.2f} ms",
            (v, bt),
            textcoords="offset points",
            xytext=(0, -14),
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color="#C2410C",
        )

    ax.set_title(
        "Analisis Skalabilitas Kompleksitas Waktu: Dijkstra vs BFS",
        pad=24,
        color="#202124",
    )
    ax.text(
        0.5,
        1.02,
        f"Rata-rata waktu eksekusi dari {SCALABILITY_PAIRS_PER_SIZE} pasangan titik "
        f"per ukuran subgraph ({SCALABILITY_TIMING_REPEATS}x pengulangan)",
        transform=ax.transAxes,
        ha="center",
        va="bottom",
        fontsize=9.2,
        color="#5F6368",
    )
    ax.set_xlabel("Ukuran Graf — Jumlah Node (V)", labelpad=8, color="#202124")
    ax.set_ylabel("Rata-rata Waktu Eksekusi (ms)", labelpad=8, color="#202124")
    ax.set_xticks(v_counts)
    ax.set_xticklabels([f"{v:,}" for v in v_counts])
    ax.set_ylim(-max_y * 0.08, max_y + y_offset * 4.2)
    ax.grid(True, linestyle="--", alpha=0.5, color="#CBD5E1", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=True, facecolor="#F8F9FA", edgecolor="#E0E3E7", loc="upper left")

    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_nodes_visited(records, output_path):
    """Grafik 3: Perbandingan Jumlah Node Dikunjungi (Per Skenario & Rata-rata) Dijkstra vs BFS."""
    _apply_chart_style()
    scenarios = [r["no"] for r in records]
    dijk_nodes = [r["nodes_dijkstra"] for r in records]
    bfs_nodes = [r["nodes_bfs"] for r in records]
    avg_dijk = float(np.mean(dijk_nodes))
    avg_bfs = float(np.mean(bfs_nodes))

    fig, (ax1, ax2) = plt.subplots(
        1,
        2,
        figsize=(12.8, 5.2),
        dpi=150,
        gridspec_kw={"width_ratios": [2.7, 1.0]},
    )

    # Panel kiri: Perbandingan per skenario 1..20
    x = np.arange(len(scenarios))
    width = 0.38
    ax1.bar(
        x - width / 2,
        dijk_nodes,
        width,
        label="Dijkstra (Berbobot)",
        color="#1A73E8",
        zorder=3,
    )
    ax1.bar(
        x + width / 2,
        bfs_nodes,
        width,
        label="BFS (Tanpa Bobot)",
        color="#F97316",
        zorder=3,
    )
    ax1.set_title("Jumlah Node Dikunjungi per Skenario (1–20)", pad=10, color="#202124")
    ax1.set_xlabel("Nomor Skenario", labelpad=6, color="#202124")
    ax1.set_ylabel("Jumlah Node Dikunjungi", labelpad=6, color="#202124")
    ax1.set_xticks(x)
    ax1.set_xticklabels([str(s) for s in scenarios])
    ax1.grid(axis="y", linestyle="--", alpha=0.5, color="#CBD5E1", zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(frameon=True, facecolor="#F8F9FA", edgecolor="#E0E3E7", loc="upper right")

    # Panel kanan: Rata-rata keseluruhan
    labels = ["Dijkstra", "BFS"]
    avgs = [avg_dijk, avg_bfs]
    bars = ax2.bar(labels, avgs, width=0.52, color=["#1A73E8", "#F97316"], zorder=3)
    for bar, val in zip(bars, avgs):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + max(avgs) * 0.03,
            f"{val:,.1f}\nnode",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
            color="#202124",
        )
    ax2.set_title("Rata-rata Node Dikunjungi", pad=10, color="#202124")
    ax2.set_ylabel("Rata-rata Node", labelpad=6, color="#202124")
    ax2.set_ylim(0, max(avgs) * 1.22)
    ax2.grid(axis="y", linestyle="--", alpha=0.5, color="#CBD5E1", zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "Perbandingan Eksplorasi Graf (Jumlah Node Dikunjungi): Dijkstra vs BFS",
        fontsize=13.5,
        fontweight="bold",
        color="#202124",
        y=1.02,
    )
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def print_summary(graph_path, graph, records, scalability_results):
    """Menampilkan ringkasan statistik benchmark yang rapi ke terminal."""
    total = len(records)
    dijk_shorter = sum(1 for r in records if r["selisih_jarak_m"] > 0.01)
    same_dist = sum(1 for r in records if abs(r["selisih_jarak_m"]) <= 0.01)

    avg_dijk_m = float(np.mean([r["jarak_dijkstra_m"] for r in records]))
    avg_bfs_m = float(np.mean([r["jarak_bfs_m"] for r in records]))
    avg_saved_m = float(np.mean([r["selisih_jarak_m"] for r in records]))
    avg_saved_pct = float(np.mean([r["selisih_persen"] for r in records]))
    max_saved_m = max(r["selisih_jarak_m"] for r in records)
    max_saved_pct = max(r["selisih_persen"] for r in records)

    avg_dijk_ms = float(np.mean([r["waktu_dijkstra_ms"] for r in records]))
    avg_bfs_ms = float(np.mean([r["waktu_bfs_ms"] for r in records]))
    avg_dijk_nodes = float(np.mean([r["nodes_dijkstra"] for r in records]))
    avg_bfs_nodes = float(np.mean([r["nodes_bfs"] for r in records]))

    print("=" * 72)
    print("RINGKASAN BENCHMARK ALGORITMA DIJKSTRA VS BFS (UAS DAA)")
    print("=" * 72)
    print(f"Graf Uji          : {graph_path.name}")
    print(f"Ukuran Graf       : {graph.number_of_nodes():,} Node (V), {graph.number_of_edges():,} Edge (E)")
    print(f"Jumlah Skenario   : {total} pasangan node acak valid (seed={RANDOM_SEED})")
    print("-" * 72)
    print(f"Dijkstra lebih pendek : {dijk_shorter}/{total} skenario ({dijk_shorter/total*100:.1f}%)")
    print(f"Jarak sama            : {same_dist}/{total} skenario")
    print(f"Rata-rata jarak       : Dijkstra = {avg_dijk_m/1000:.2f} km ({avg_dijk_m:,.1f} m) | "
          f"BFS = {avg_bfs_m/1000:.2f} km ({avg_bfs_m:,.1f} m)")
    print(f"Rata-rata hemat jarak : {avg_saved_m:,.1f} m ({avg_saved_pct:.2f}% lebih pendek)")
    print(f"Penghematan maksimum  : {max_saved_m:,.1f} m ({max_saved_pct:.2f}%)")
    print(f"Rata-rata node kunj.  : Dijkstra = {avg_dijk_nodes:,.1f} node | BFS = {avg_bfs_nodes:,.1f} node")
    print(f"Rata-rata waktu eks.  : Dijkstra = {avg_dijk_ms:.3f} ms | BFS = {avg_bfs_ms:.3f} ms")
    print("-" * 72)
    print("SKALABILITAS KOMPLEKSITAS WAKTU (rata-rata 5 pasangan per ukuran):")
    print(f"{'Node (V)':>10} | {'Edge (E)':>10} | {'Dijkstra (ms)':>14} | {'BFS (ms)':>10}")
    print("-" * 54)
    for row in scalability_results:
        print(
            f"{row['nodes']:>10,} | {row['edges']:>10,} | "
            f"{row['avg_dijkstra_ms']:>14.3f} | {row['avg_bfs_ms']:>10.3f}"
        )
    print("=" * 72)


def main():
    """Menjalankan seluruh rangkaian benchmark dan menghasilkan CSV serta 3 grafik PNG."""
    graph_path = select_benchmark_graph_path(DATA_DIR)
    print(f"Memuat graf benchmark: {graph_path.name} ...")
    graph = ox.load_graphml(filepath=graph_path)
    graph = _extract_largest_scc(graph)

    print(f"Menjalankan {NUM_SCENARIOS} skenario acak (seed={RANDOM_SEED})...")
    records = run_random_pair_benchmark(graph, num_scenarios=NUM_SCENARIOS, seed=RANDOM_SEED)

    print("Menjalankan pengujian skalabilitas kompleksitas waktu...")
    scalability_results = run_scalability_benchmark(graph)

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUTS_DIR / "hasil_benchmark.csv"
    chart_dist = OUTPUTS_DIR / "grafik_perbandingan_jarak.png"
    chart_time = OUTPUTS_DIR / "grafik_kompleksitas_waktu.png"
    chart_nodes = OUTPUTS_DIR / "grafik_node_dikunjungi.png"

    save_benchmark_csv(records, csv_path)
    plot_distance_comparison(
        records, graph.number_of_nodes(), graph.number_of_edges(), chart_dist
    )
    plot_time_complexity(scalability_results, chart_time)
    plot_nodes_visited(records, chart_nodes)

    print_summary(graph_path, graph, records, scalability_results)
    print("File output berhasil disimpan:")
    for p in (csv_path, chart_dist, chart_time, chart_nodes):
        print(f"  - {p.relative_to(PROJECT_ROOT)} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
