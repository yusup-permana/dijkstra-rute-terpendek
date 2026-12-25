"""Implementasi Breadth-First Search (BFS) tanpa bobot sebagai pembanding Dijkstra.

Modul ini mencari jalur dengan jumlah persimpangan/segmen (edge) paling sedikit
menggunakan antrean FIFO (`collections.deque`), lalu menghitung jarak aktualnya
agar dapat dibandingkan secara adil dengan Algoritma Dijkstra.
"""

from collections import deque
import time

from algorithms.dijkstra import _get_min_weight


def bfs(graph, start, end, weight="length"):
    """Mencari rute dengan jumlah lompatan (edge) tersedikit menggunakan BFS.

    BFS mengeksplorasi graf secara melebar (level demi level) tanpa
    memperhitungkan bobot jarak. Setelah jalur ditemukan, panjang jarak
    sebenarnya tetap dihitung menggunakan `_get_min_weight` sebagai dasar
    perbandingan dengan Algoritma Dijkstra.

    Kompleksitas:
        - Waktu: O(V + E), dengan V adalah jumlah simpul (node) dan E adalah
          jumlah sisi (edge) pada graf.
        - Ruang: O(V), untuk menyimpan antrean deque, himpunan node yang sudah
          ditemukan, dan tabel predecessor.

    Parameter:
        graph: Objek graf NetworkX (Graph, DiGraph, MultiGraph, atau MultiDiGraph).
        start: Node awal pencarian.
        end: Node tujuan pencarian.
        weight (str): Nama atribut bobot untuk menghitung jarak asli jalur
            yang ditemukan (default: "length").

    Return:
        dict: Hasil pencarian rute dengan format yang sama seperti `dijkstra`:
            - "algorithm" (str): Nama algoritma ("BFS (Tanpa Bobot)").
            - "path" (list): Daftar node dari start ke end (kosong jika tidak terhubung).
            - "distance_m" (float): Total jarak asli jalur dalam meter (inf jika tidak terhubung).
            - "hops" (int): Jumlah segmen/edge pada path.
            - "nodes_visited" (int): Jumlah node yang dikunjungi/diekspansi dari antrean.
            - "time_ms" (float): Waktu eksekusi dalam milidetik.

    Raises:
        ValueError: Jika node start atau end tidak ditemukan pada graf.
    """
    if start not in graph:
        raise ValueError(f"Node asal '{start}' tidak ditemukan pada graf.")
    if end not in graph:
        raise ValueError(f"Node tujuan '{end}' tidak ditemukan pada graf.")

    start_time = time.perf_counter()

    # Antrean FIFO untuk penelusuran melebar (level-order)
    queue = deque([start])
    # Menyimpan node yang sudah pernah ditemukan agar tidak masuk antrean dua kali
    discovered = {start}
    # Menyimpan node sebelumnya untuk rekonstruksi jalur
    predecessors = {}

    nodes_visited = 0
    found = False

    while queue:
        current_node = queue.popleft()
        nodes_visited += 1

        # Hentikan pencarian segera saat node tujuan dicapai
        if current_node == end:
            found = True
            break

        # Kunjungi semua tetangga tanpa memperhitungkan bobot edge
        for neighbor in graph.neighbors(current_node):
            if neighbor not in discovered:
                discovered.add(neighbor)
                predecessors[neighbor] = current_node
                queue.append(neighbor)

    # Rekonstruksi jalur dan hitung total jarak aktualnya
    if found:
        path = []
        node = end
        while node is not None:
            path.append(node)
            node = predecessors.get(node)
        path.reverse()

        distance_m = float(
            sum(
                _get_min_weight(graph, path[i], path[i + 1], weight=weight)
                for i in range(len(path) - 1)
            )
        )
        hops = len(path) - 1
    else:
        path = []
        distance_m = float("inf")
        hops = 0

    time_ms = (time.perf_counter() - start_time) * 1000.0

    return {
        "algorithm": "BFS (Tanpa Bobot)",
        "path": path,
        "distance_m": distance_m,
        "hops": hops,
        "nodes_visited": nodes_visited,
        "time_ms": time_ms,
    }
